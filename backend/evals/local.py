"""Opt-in Ollama planning for synthetic evaluation only."""

import json
import os
import re
from typing import Literal

import httpx
from app.workspace import planner
from pydantic import BaseModel, Json, NonNegativeInt


class Message(BaseModel):
    content: Json[planner.Answer]


class Completion(BaseModel):
    done: Literal[True]
    done_reason: Literal["stop"] | None = None
    message: Message
    prompt_eval_count: NonNegativeInt = 0
    eval_count: NonNegativeInt = 0


def suggest(info, instruction):
    model = os.getenv("FORMATA_LOCAL_MODEL", "")
    if (
        not re.fullmatch(r"[a-zA-Z0-9][\w./:-]{0,127}", model)
        or "cloud" in model.lower()
    ):
        raise ValueError("Expected a local model name")
    payload = {
        "model": model,
        "stream": False,
        "format": planner.Answer.model_json_schema(),
        "options": {"temperature": 0, "num_predict": 2000},
        "messages": [
            {"role": "system", "content": planner.PROMPT},
            {"role": "user", "content": json.dumps(planner.context(info, instruction))},
        ],
    }
    response = httpx.post(
        "http://127.0.0.1:11434/api/chat",
        json=payload,
        trust_env=False,
        follow_redirects=False,
        timeout=120,
    )
    data = Completion.model_validate_json(response.raise_for_status().content)
    answer = data.message.content
    plan = planner.compile_answer(answer, info)
    trace = {
        "mode": "local",
        "model": model,
        "prompt": planner.PROMPT_VERSION,
        "tokens": data.prompt_eval_count + data.eval_count,
    }
    return plan, answer.questions, trace
