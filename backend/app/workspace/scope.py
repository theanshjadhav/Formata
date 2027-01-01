"""Bounded local refinements and checks on hosted replacement plans."""

import re

from .engine import Plan, validate

REMOVE = "remove_exact_duplicates"
TRIM = "trim_whitespace"
KEEP = r"(?:keep|preserve) (?:all |exact )?duplicates"


def local_plan(info, instruction, current, candidates):
    """Match complete commands only. Unknown text must never expand to defaults."""
    text = " ".join(instruction.casefold().split()).removesuffix(".")
    protected = sorted(
        set(info["protected"]) | set(current.protected if current else [])
    )
    if re.fullmatch(KEEP, text):
        ops = [op for op in current.operations if op.type != REMOVE] if current else []
    else:
        match = re.fullmatch(
            r"(?:only |just )?trim (.+?)(?: only)?"
            rf"(?:(?:\. |, | and ){KEEP}(?: and (?:every other field|dates))?)?",
            text,
        )
        if not match:
            return None
        target = match[1]
        columns = {col["index"] for col in info["columns"]}
        if target != "whitespace":
            columns = {
                col["index"]
                for col in info["columns"]
                if target
                in {col["name"].casefold(), "the " + col["name"].casefold() + " column"}
            }
            if len(columns) != 1 or columns.intersection(protected):
                return None
        ops = [
            op
            for op in candidates.operations
            if op.type == TRIM and op.column in columns and op.column not in protected
        ]
    plan = Plan(operations=ops, protected=protected)
    validate(plan, info)
    return plan


def check_scope(plan, instruction, allowed):
    if not instruction:
        return
    if allowed is not None:
        if plan.operations != allowed.operations:
            raise ValueError("Outside requested scope")
    elif re.search(r"\b(?:only|just)\b|^\s*trim\b", instruction, re.I):
        raise ValueError("Unknown restriction")
    if any(op.type == REMOVE for op in plan.operations):
        # Require a standalone affirmative command. Negations and conflicts fail closed.
        if re.search(
            r"\b(?:keep|preserve|retain) (?:all |every )?(?:rows?|records?)\b|\b(?:never|not|no)\b|n't",
            instruction,
            re.I,
        ):
            raise ValueError("Conflicting removal instruction")
        clauses = re.split(r"[.;!]", instruction.casefold())
        requests = [s.strip() for s in clauses if "duplicat" in s]
        if len(requests) != 1 or not re.fullmatch(
            r"(?:please )?(?:remove|drop|delete) (?:exact )?duplicates", requests[0]
        ):
            raise ValueError("Row removal requires explicit permission")
