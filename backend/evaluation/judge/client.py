"""OpenAI-compatible JSON calls with a shared database spending limit."""

import json
import os
from decimal import Decimal
from hashlib import sha256
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field, ValidationError
from tortoise.expressions import F

from backend.storage.database import BACKEND
from backend.storage.models import JudgeBudget

RAGAS_VERSION = "0.4.3"


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


class Limits(BaseModel):
    timeout: float = Field(gt=0, le=300)
    input_rate: int = Field(ge=1, le=10000)
    output_rate: int = Field(ge=1, le=10000)
    max_tokens: int = Field(ge=128, le=8192)
    retries: int = Field(ge=0, le=2)
    failure_limit: int = Field(ge=1, le=100)
    budget: Decimal = Field(gt=0, le=50, decimal_places=6)


def settings(prompts: dict) -> dict:
    env = os.environ
    base = env.get("DEEPSEEK_BASE_URL", "")
    url = urlsplit(base)
    if not (
        url.scheme == "https"
        and url.hostname
        and not (url.username or url.password or url.query or url.fragment)
    ):
        raise ValueError("invalid_judge_url")
    if not env.get("DEEPSEEK_API_KEY") or not env.get("DEEPSEEK_MODEL"):
        raise ValueError("judge_not_configured")
    limits = Limits(
        timeout=env.get("DEEPSEEK_TIMEOUT"),
        max_tokens=env.get("JUDGE_MAX_TOKENS", "2048"),
        input_rate=env.get("JUDGE_INPUT_CNY_PER_MILLION", "10"),
        output_rate=env.get("JUDGE_OUTPUT_CNY_PER_MILLION", "30"),
        budget=env.get("JUDGE_BUDGET_CNY", "50"),
        retries=env.get("JUDGE_RETRIES", "1"),
        failure_limit=env.get("JUDGE_FAILURE_LIMIT", "3"),
    )
    return {
        **limits.model_dump(exclude={"budget"}),
        "budget_micro": int(limits.budget * 1_000_000),
        "endpoint_hash": digest(base),
        "model": env["DEEPSEEK_MODEL"],
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "prompts": prompts,
        "prompt_hash": digest(json.dumps(prompts, sort_keys=True)),
        "ragas_version": RAGAS_VERSION,
        "metric": "ragas.metrics.collections.Faithfulness",
        "lock_hash": sha256((BACKEND / "requirements.txt").read_bytes()).hexdigest(),
    }


class JudgeError(Exception):
    """The message is always a local code, never upstream content."""


class BatchJudge:
    def __init__(self, config: dict, client: httpx.AsyncClient):
        self.config = config
        self.client = client
        self.failures = 0
        self.tripped = False

    async def call(self, messages: list, record: dict) -> dict:
        cfg = self.config
        # Reserve a conservative UTF-8 byte bound plus chat framing and maximum output.
        # No refund on timeout, missing usage or crash. The conditional UPDATE is atomic.
        reserved = (len(json.dumps(messages, ensure_ascii=False).encode()) + 1024) * cfg["input_rate"]
        reserved += cfg["max_tokens"] * cfg["output_rate"]
        if self.tripped:
            raise JudgeError("circuit_open")
        taken = await JudgeBudget.filter(id=1, used_micro__lte=cfg["budget_micro"] - reserved).update(
            used_micro=F("used_micro") + reserved
        )
        if not taken:
            raise JudgeError("budget_exhausted")
        record["charged_micro"] = reserved
        body = {key: cfg[key] for key in ("model", "temperature", "max_tokens", "response_format")}
        try:
            response = await self.client.post("chat/completions", json={**body, "messages": messages})
        except httpx.TimeoutException:
            raise JudgeError("timeout") from None
        except httpx.RequestError:
            raise JudgeError("transport_error") from None
        if response.status_code != 200:
            raise JudgeError(f"http_{response.status_code}")
        payload = response.json()
        usage = payload.get("usage") or {}
        tokens = [usage.get(k) for k in ("prompt_tokens", "completion_tokens")]
        if all(type(t) is int and 0 <= t < 10_000_000 for t in tokens) and sum(tokens):
            cost = tokens[0] * cfg["input_rate"] + tokens[1] * cfg["output_rate"]
            await JudgeBudget.filter(id=1).update(used_micro=F("used_micro") + (cost - reserved))
            record.update(prompt_tokens=tokens[0], completion_tokens=tokens[1], charged_micro=cost)
            if cost > reserved:
                self.tripped = True
        record["returned_model"] = payload.get("model")
        choice = payload["choices"][0]
        if choice.get("finish_reason", "stop") != "stop":
            raise JudgeError("incomplete")
        return json.loads(choice["message"]["content"])


class Session:
    """All scoring calls for one answer share a retry allowance, including RAGAS."""

    def __init__(self, batch: BatchJudge):
        self.batch = batch
        self.remaining = batch.config["retries"]
        self.trace = []

    async def ask(self, step: str, prompt: str, data: str, parse):
        messages = [{"role": "system", "content": prompt}, {"role": "user", "content": data}]
        while True:
            record = {"step": step, "messages": messages}
            self.trace.append(record)
            try:
                output = await self.batch.call(messages, record)
                parsed = parse(output)
            except JudgeError as exc:
                code = str(exc)
            except (ValidationError, ValueError, KeyError, TypeError, IndexError, AttributeError):
                code = "invalid_output"
            else:
                record["output"] = output
                self.batch.failures = 0
                return parsed

            record["error"] = code
            if code in ("budget_exhausted", "circuit_open"):
                raise JudgeError(code)
            self.batch.failures += 1
            if self.batch.failures >= self.batch.config["failure_limit"] or code in (
                "http_401",
                "http_403",
            ):
                self.batch.tripped = True
            if (
                self.batch.tripped
                or not self.remaining
                or code not in ("timeout", "invalid_output", "incomplete")
            ):
                raise JudgeError(code)
            self.remaining -= 1
