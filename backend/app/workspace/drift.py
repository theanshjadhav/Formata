"""Compare aggregate input profiles without exposing source values."""

from decimal import Decimal


def review_reason(reference, incoming):
    before, after = reference["columns"], incoming["columns"]
    if [c["name"] for c in before] != [c["name"] for c in after]:
        return "Schema changed"

    def shifted(previous, current):
        # Compare rates exactly at a ten percentage point threshold.
        n, m = reference["rows"], incoming["rows"]
        return 10 * abs(previous * m - current * n) >= n * m

    for old, new in zip(before, after):
        if old["kind"] != new["kind"]:
            return "Column type changed"
        for metric in ("missing", "numeric", "dates", "unique", "leading_zeros"):
            if shifted(old[metric], new[metric]):
                return f"Column {old['index'] + 1} changed its {metric} rate"
        if old["kind"] == "numeric":
            if (
                not Decimal(old["minimum"])
                <= Decimal(new["median"])
                <= Decimal(old["maximum"])
            ):
                return "Numeric median outside the original range"
    previous = {issue["id"]: issue["count"] for issue in reference["issues"]}
    current = {issue["id"]: issue["count"] for issue in incoming["issues"]}
    for key in sorted(previous.keys() | current.keys()):
        if shifted(previous.get(key, 0), current.get(key, 0)):
            return f"Issue rate changed for {key}"
    return None
