"""The model can select evidence-backed candidates. It never receives CSV values."""

import json
import os
import re
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from .engine import Operation, Plan, validate
from .scope import check_scope, local_plan

PROMPT_VERSION = "planner_v1"
PROMPT = Path(__file__).with_name(PROMPT_VERSION + ".txt").read_text()


class Choice(BaseModel):
    issue_id: str
    action: Literal["default", "median", "mean", "mode", "dmy", "mdy", "skip"]


class Classification(BaseModel):
    column: int
    semantic_type: Literal[
        "identifier", "email", "date", "numeric", "category", "text", "unknown"
    ]


class Answer(BaseModel):
    choices: list[Choice]
    classifications: list[Classification]
    questions: list[str]


def context(info, instruction):
    columns = []
    for col in sorted(info["columns"], key=lambda c: -len(c["name"])):
        i = col["index"]
        instruction = re.sub(
            r"(?<!\w)" + re.escape(col["name"]) + r"(?!\w)",
            f"column_{i}",
            instruction,
            flags=re.IGNORECASE,
        )
        columns.append(
            {
                k: col[k]
                for k in (
                    "index",
                    "kind",
                    "unique",
                    "missing",
                    "numeric",
                    "dates",
                    "leading_zeros",
                )
            }
        )
    instruction = re.sub(r"\S+@\S+|\b\d[\d+(). -]{5,}\d\b", "[redacted]", instruction)
    return {
        "columns": columns,
        "issues": info["issues"],
        "rows": info["rows"],
        "protected": info["protected"],
        "instruction": instruction,
    }


def rules(info):
    ops = []
    for issue in info["issues"]:
        if (
            issue["column"] in info["protected"]
            and issue["action"] != "remove_exact_duplicates"
        ) or not issue["action"]:
            continue
        ops.append(
            Operation(
                type=issue["action"], column=issue["column"], option=issue["option"]
            )
        )
    return Plan(operations=ops, protected=info["protected"])


def compile_answer(answer, info):
    issues = {issue["id"]: issue for issue in info["issues"]}
    ops = []
    protected = set(info["protected"])
    for label in answer.classifications:
        if not 0 <= label.column < len(info["columns"]):
            raise ValueError("Unknown classification target")
        if label.semantic_type == "identifier":
            protected.add(label.column)
    for choice in answer.choices:
        if choice.issue_id not in issues:
            raise ValueError("Missing evidence")
        item = issues[choice.issue_id]
        action, option = item["action"], item["option"]
        if choice.action == "skip":
            continue
        if choice.action in ("median", "mean", "mode") and item["kind"] == "missing":
            action, option = "impute_missing", choice.action
        elif choice.action in ("dmy", "mdy") and item["kind"] in (
            "non_iso_date",
            "unresolved_date",
        ):
            action, option = "normalize_date", choice.action
        elif choice.action != "default":
            raise ValueError("Incompatible recommendation")
        ops.append(Operation(type=action, column=item["column"], option=option))
    plan = Plan(operations=ops, protected=sorted(protected))
    validate(plan, info)
    return plan


def suggest(info, instruction="", hosted=False, current=None):
    provider = os.getenv("FORMATA_AI_PROVIDER", "openai").lower()
    groq = provider == "groq"
    key = os.getenv("GROQ_API_KEY" if groq else "OPENAI_API_KEY")
    model = (
        os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        if groq
        else os.getenv("FORMATA_MODEL", "gpt-4.1-mini")
    )
    trace = {
        "mode": "rules",
        "prompt": PROMPT_VERSION,
        "model": None,
        "tokens": 0,
        "attempts": 0,
        "invalid_responses": 0,
    }
    questions = []
    if any(issue["kind"] == "unresolved_date" for issue in info["issues"]):
        questions.append(
            "Review ambiguous dates. Choose day-first or month-first only if you know the convention."
        )
    fallback = (
        current
        if current
        else (
            Plan(operations=[], protected=info["protected"])
            if instruction
            else rules(info)
        )
    )
    allowed = (
        local_plan(info, instruction, current, rules(info)) if instruction else None
    )
    if not hosted or not key or provider not in {"openai", "groq"}:
        if allowed is not None:
            trace["mode"] = "scoped"
            return allowed, questions, trace
        if instruction or hosted:
            questions.append(
                "Instruction unavailable. Review the unchanged steps or edit manually."
            )
        return fallback, questions, trace
    from openai import OpenAI

    start = time.monotonic()
    safe_model = (
        re.fullmatch(
            r"[a-zA-Z0-9._/-]{1,96}"
            if groq
            else r"(?:gpt-|o[0-9])[A-Za-z0-9._-]{1,96}",
            model,
        )
        and key not in model
        and "gsk_" not in model
        and "sk-" not in model
    )
    trace.update(
        mode="fallback", provider=provider, model=model if safe_model else "[redacted]"
    )
    payload = context(info, instruction)
    if current:
        payload["current"] = [
            op.model_dump(exclude={"mapping", "value"}) for op in current.operations
        ]
        payload["protected"] = sorted(set(current.protected + info["protected"]))
    content = json.dumps(payload)
    if len(content) > 24000:
        return fallback, ["Profile too large for AI. Review rules manually."], trace
    try:
        options = {}
        if groq:
            options = {"api_key": key, "base_url": "https://api.groq.com/openai/v1"}
        client = OpenAI(timeout=15, max_retries=0, **options)
        prompt = PROMPT
        if groq:
            prompt += "\nReturn only a JSON object matching this schema: " + json.dumps(
                Answer.model_json_schema()
            )
        for attempt in range(2):
            trace["attempts"] += 1
            try:
                complete = (
                    client.chat.completions.create
                    if groq
                    else client.chat.completions.parse
                )
                result = complete(
                    model=model,
                    messages=[
                        {"role": "system", "content": prompt},
                        {"role": "user", "content": content},
                    ],
                    response_format={"type": "json_object"} if groq else Answer,
                    max_completion_tokens=2000,
                )
                answer = None
                if result.choices:
                    choice = result.choices[0]
                    if not groq:
                        answer = choice.message.parsed
                    elif choice.finish_reason == "stop":
                        answer = Answer.model_validate_json(
                            choice.message.content or "", strict=True
                        )
            except ValueError:
                trace["invalid_responses"] += 1
                trace["error"] = "invalid_response"
                break
            if result.usage:
                trace["tokens"] += result.usage.total_tokens
                if not groq:
                    trace["cost_usd"] = (
                        trace.get("cost_usd", 0)
                        + (
                            result.usage.prompt_tokens
                            * float(os.getenv("INPUT_PER_MILLION", "0.4"))
                            + result.usage.completion_tokens
                            * float(os.getenv("OUTPUT_PER_MILLION", "1.6"))
                        )
                        / 1e6
                    )
            if not answer:
                trace["invalid_responses"] += 1
                break
            try:
                plan = compile_answer(answer, info)
                if instruction and (
                    answer.questions or (current and not plan.operations)
                ):
                    return (
                        fallback,
                        answer.questions or ["No supported changes. Draft retained."],
                        trace,
                    )
                check_scope(plan, instruction, allowed)
                if current:
                    plan.protected = sorted(set(current.protected + plan.protected))
                    validate(plan, info)
                answer = None
                if result.choices:
                    choice = result.choices[0]
                    if not groq:
                        answer = choice.message.parsed
                    elif choice.finish_reason == "stop":
                        answer = Answer.model_validate_json(
                            choice.message.content or "", strict=True
                        )
            except ValueError:
                trace["invalid_responses"] += 1
                trace["rejected_plans"] = trace.get("rejected_plans", 0) + 1
                content += "\nPrevious plan failed validation. Check evidence, protected columns and duplicates."
                continue
            trace.update(
                mode="ai",
                classifications=[c.model_dump() for c in answer.classifications],
            )
            return plan, answer.questions + questions, trace
    except Exception:
        trace["error"] = "provider_error"
    finally:
        trace["elapsed_ms"] = round(1000 * (time.monotonic() - start))
    return (
        fallback,
        ["AI unavailable or invalid. Review manually. Instructions were not applied."],
        trace,
    )
