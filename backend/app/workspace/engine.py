"""Pure CSV analysis and deterministic transforms shared by API, workers and evals."""

import csv
import io
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal
from statistics import median, quantiles
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ENGINE = "1.0"
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?")
ID = re.compile(
    r"(^|[\W_])(id|identifier|zip|postal|phone|mobile|sku|code|account|ssn)([\W_]|$)",
    re.IGNORECASE,
)
OPTIONS = {
    "trim_whitespace": [""],
    "normalize_case": ["lower", "upper", "title"],
    "normalize_date": ["flag", "dmy", "mdy"],
    "convert_numeric": [""],
    "flag_missing": [""],
    "impute_missing": ["median", "mean", "mode", "value"],
    "remove_exact_duplicates": [""],
    "flag_outliers": [""],
    "flag_invalid": [""],
    "rename_column": [""],
    "map_categories": [""],
}
HIGH = {"remove_exact_duplicates", "impute_missing", "map_categories"}


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal[
        "trim_whitespace",
        "normalize_case",
        "normalize_date",
        "convert_numeric",
        "flag_missing",
        "impute_missing",
        "remove_exact_duplicates",
        "flag_outliers",
        "flag_invalid",
        "rename_column",
        "map_categories",
    ]
    column: int = Field(ge=0, strict=True)
    option: str = ""
    value: str = Field(default="", max_length=256)
    mapping: dict[str, str] = Field(default_factory=dict, max_length=200)


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operations: list[Operation] = Field(max_length=200)
    protected: list[int] = Field(default_factory=list)


def parse(raw):
    if len(raw) > 25_000_000:
        raise ValueError("CSV exceeds 25 MB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ValueError("Save the CSV as UTF-8 and retry") from exc
    if "\x00" in text:
        raise ValueError("Unexpected binary data")
    header = text.partition("\n")[0]
    try:
        delimiter = csv.Sniffer().sniff(header, delimiters=",;\t|").delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    try:
        names = next(reader, [])
        if not 1 <= len(names) <= 100 or any(
            not n.strip() or len(n) > 256 for n in names
        ):
            raise ValueError("Expected 1–100 named columns")
        if len(set(names)) != len(names):
            raise ValueError("Duplicate headers require distinct names")
        rows = []
        for row in reader:
            if len(row) != len(names):
                raise ValueError(f"Wrong field count at source line {reader.line_num}")
            if len(rows) >= 100_000:
                raise ValueError("CSV exceeds 100,000 records")
            rows.append(row)
    except csv.Error as exc:
        raise ValueError(f"Malformed CSV at source line {reader.line_num}") from exc
    if not rows:
        raise ValueError("Expected at least one data record")
    return names, rows


def encode(names, rows):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(names)
    writer.writerows(rows)
    return out.getvalue().encode()


def date_value(value, policy="flag"):
    parts = re.fullmatch(r"(\d{1,4})[-/](\d{1,2})[-/](\d{1,4})", value)
    if not parts:
        return None
    a, b, c = map(int, parts.groups())
    if len(parts[1]) == 4:
        year, month, day = a, b, c
    elif len(parts[3]) == 4:
        if a <= 12 and b <= 12 and a != b and policy == "flag":
            return None
        day_first = a > 12 or (b <= 12 and policy == "dmy")
        year, month, day = c, b if day_first else a, a if day_first else b
    else:
        return None
    try:
        return datetime(year, month, day).date().isoformat()
    except ValueError:
        return None


def outliers(values):
    valid = [Decimal(v) for v in values if NUMBER.fullmatch(v)]
    if len(valid) < 4:
        return set()
    low, _, high = quantiles(valid, method="inclusive")
    margin = (high - low) * Decimal("1.5")
    return {
        v
        for v in values
        if NUMBER.fullmatch(v) and not low - margin <= Decimal(v) <= high + margin
    }


def profile(names, rows, reference=None):
    columns, issues, protected = [], [], []
    duplicates = len(rows) - len(set(map(tuple, rows)))
    size = len(rows)

    def issue(i, kind, count, action="", option=""):
        if count:
            issues.append(
                {
                    "id": f"{i}-{kind}",
                    "column": i,
                    "kind": kind,
                    "count": count,
                    "action": action,
                    "option": option,
                    "risk": "high" if action in HIGH else "review",
                }
            )

    issue(0, "exact_duplicates", duplicates, "remove_exact_duplicates")
    for i, name in enumerate(names):
        source = [r[i] for r in rows]
        values = [v.strip() for v in source if v.strip()]
        n = len(values)
        numeric = sum(bool(NUMBER.fullmatch(v)) for v in values)
        zeros = sum(bool(re.fullmatch(r"0\d+", v)) for v in values)
        date_count = sum(
            bool(re.fullmatch(r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}", v)) for v in values
        )
        kind = "text"
        if ID.search(name) or zeros or name.lower().endswith("_id"):
            kind = "identifier"
        elif "email" in name.lower() or (n and sum("@" in v for v in values) > n / 2):
            kind = "email"
        elif "date" in name.lower() or (n and date_count > n / 2):
            kind = "date"
        elif n and numeric >= n * 0.8:
            kind = "numeric"
        elif len(set(values)) < n / 2:
            kind = "category"
        if reference:
            kind = reference[i]["kind"]
        if kind == "identifier":
            protected.append(i)
        issue(i, "missing" if n else "all_empty", size - n, "flag_missing")
        if kind != "identifier":
            issue(
                i, "whitespace", sum(v != v.strip() for v in source), "trim_whitespace"
            )
        if kind == "email":
            issue(
                i,
                "invalid_email",
                sum(not EMAIL.fullmatch(v) for v in values),
                "flag_invalid",
            )
        elif kind == "date":
            converted = [date_value(v) for v in values]
            issue(i, "unresolved_date", converted.count(None), "flag_invalid")
            issue(
                i,
                "non_iso_date",
                sum(bool(d and d != v) for d, v in zip(converted, values)),
                "normalize_date",
                "flag",
            )
        elif kind == "numeric":
            unusual = outliers(values)
            issue(i, "outliers", sum(v in unusual for v in values), "flag_outliers")
            issue(i, "mixed_types", n - numeric, "flag_invalid")
        elif kind in ("category", "text"):
            variants = {}
            for v in values:
                variants.setdefault(v.casefold(), set()).add(v)
            issue(
                i,
                "case_variants",
                sum(len(variants[v.casefold()]) > 1 for v in values),
                "normalize_case",
                "lower",
            )
        col = {
            "index": i,
            "name": name,
            "kind": kind,
            "unique": len(set(values)),
            "missing": size - n,
            "leading_zeros": zeros,
            "numeric": numeric,
            "dates": date_count,
        }
        if numeric and kind == "numeric":
            numbers = [Decimal(v) for v in values if NUMBER.fullmatch(v)]
            col.update(
                minimum=str(min(numbers)),
                maximum=str(max(numbers)),
                median=str(median(numbers)),
            )
        columns.append(col)
    total = size * len(names)

    def rate(*kinds):
        bad = sum(item["count"] for item in issues if item["kind"] in kinds)
        return round(100 * max(0, 1 - bad / total), 2)

    dimensions = {
        "completeness": rate("missing", "all_empty"),
        "validity": rate("invalid_email", "unresolved_date"),
        "consistency": rate("whitespace", "non_iso_date", "case_variants"),
        "uniqueness": round(100 * (1 - duplicates / size), 2),
        "conformity": rate("mixed_types"),
    }
    score = round(
        sum(w * v for w, v in zip((0.25, 0.25, 0.2, 0.15, 0.15), dimensions.values())),
        2,
    )
    return {
        "columns": columns,
        "issues": issues,
        "protected": protected,
        "rows": size,
        "score": score,
        "dimensions": dimensions,
    }


def validate(plan, info):
    width = len(info["columns"])
    blocked = set(info["protected"] + plan.protected)
    if any(i < 0 or i >= width for i in blocked):
        raise ValueError("Unknown protected column")
    seen = set()
    for op in plan.operations:
        i, action = op.column, op.type
        if i >= width or op.option not in OPTIONS[action]:
            raise ValueError("Invalid column or option")
        if action == "remove_exact_duplicates":
            if i != 0:
                raise ValueError("Duplicate removal is dataset-wide")
        elif i in blocked:
            raise ValueError("Protected column cannot be transformed")
        if (action, i) in seen:
            raise ValueError("Repeated operation")
        seen.add((action, i))
        kind = info["columns"][i]["kind"]
        if action == "normalize_date" and kind != "date":
            raise ValueError("Expected a date column")
        if action in ("convert_numeric", "flag_outliers") and kind != "numeric":
            raise ValueError("Expected a numeric column")
        if action == "flag_invalid" and kind not in ("numeric", "email", "date"):
            raise ValueError("No validation rule for this type")
        if action == "map_categories" and (
            not op.mapping or kind not in ("category", "text")
        ):
            raise ValueError("Supply a text category mapping")
        if action == "rename_column" or op.option == "value":
            if not op.value.strip():
                raise ValueError("Supply a nonempty value")
    for i in range(width):
        if ("flag_missing", i) in seen and ("impute_missing", i) in seen:
            raise ValueError("Choose flagging or imputation for the same column")


def replacement(values, op):
    present = [v for v in values if v.strip()]
    if op.option == "value":
        return op.value
    if not present:
        raise ValueError("No observed values for imputation")
    if op.option == "mode":
        return Counter(present).most_common(1)[0][0]
    if any(not NUMBER.fullmatch(v) for v in present):
        raise ValueError("Mean and median require numeric values")
    numbers = list(map(Decimal, present))
    return str(
        median(numbers) if op.option == "median" else sum(numbers) / len(numbers)
    )


def execute(names, source, info, plan):
    validate(plan, info)
    headers = names.copy()
    rows = {i: row.copy() for i, row in enumerate(source, 1)}
    changes, counts = [], []
    for op in plan.operations:
        index = len(counts)
        start = len(changes)
        i, action = op.column, op.type
        if action == "remove_exact_duplicates":
            seen = set()
            for key in list(rows):
                original = tuple(source[key - 1])
                if original in seen:
                    del rows[key]
                    changes.append([index, key, "*", "Exact duplicate", "Removed"])
                seen.add(original)
        elif action == "rename_column":
            if op.value in headers:
                raise ValueError("Header already exists")
            changes.append([index, 0, headers[i], headers[i], op.value])
            headers[i] = op.value
        else:
            values = [row[i] for row in rows.values()]
            if action == "impute_missing":
                fill = replacement(values, op)
            if action == "flag_outliers":
                unusual = outliers([v.strip() for v in values])
            flag = action.startswith("flag_")
            label = headers[i] + "_" + action[5:] if flag else headers[i]
            if flag:
                if label in headers:
                    raise ValueError("Flag column already exists")
                headers.append(label)
            for key, row in rows.items():
                old = new = row[i]
                if action == "trim_whitespace":
                    new = old.strip()
                elif action == "normalize_case":
                    new = getattr(old, op.option)()
                elif action == "normalize_date":
                    new = date_value(old, op.option) or old
                elif action == "convert_numeric" and NUMBER.fullmatch(old):
                    new = format(Decimal(old), "f")
                elif action == "map_categories":
                    new = op.mapping.get(old, old)
                elif action == "impute_missing" and not old.strip():
                    new = fill
                elif flag:
                    value = old.strip()
                    kind = info["columns"][i]["kind"]
                    if action == "flag_missing":
                        marked = not value
                    elif action == "flag_outliers":
                        marked = value in unusual
                    else:
                        valid = {
                            "email": EMAIL.fullmatch,
                            "date": date_value,
                            "numeric": NUMBER.fullmatch,
                        }
                        marked = bool(value and not valid[kind](value))
                    new = "true" if marked else "false"
                    row.append(new)
                    if not marked:
                        continue
                if new != old or flag:
                    if not flag:
                        row[i] = new
                    changes.append([index, key, label, old, new])
                    if len(changes) > 500000:
                        raise ValueError(
                            "Too many changes for one preview. Split the plan."
                        )
        counts.append(len(changes) - start)
    after = profile(
        headers[: len(names)], [r[: len(names)] for r in rows.values()], info["columns"]
    )
    return (
        encode(headers, rows.values()),
        changes,
        {
            "before": info["score"],
            "after": after["score"],
            "dimensions": after["dimensions"],
            "remaining": after["issues"],
            "rows": len(rows),
            "removed": len(source) - len(rows),
            "counts": counts,
            "changes": len(changes),
        },
    )
