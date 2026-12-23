"""Shapes shared by every model route: limits, errors, the request body and the strict reading of an answer."""
import json
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from tara.core.db import pack


CUT = "answer cut off at the token limit"


class ModelError(Exception):
    """One of the fixed codes. detail is for operators and never holds a prompt, an answer or a secret.

    sent is False only when the request certainly never left this server, so it cannot have cost anything.
    """
    CODES = ("off", "stopped", "budget", "unavailable", "invalid", "secret", "too_long")

    def __init__(self, code, detail="", *, sent=True):
        if code not in self.CODES:
            raise ValueError("Unknown model error")
        super().__init__(code)
        self.code, self.detail, self.sent = code, detail, sent
        self.elapsed = self.billed = None       # Set once a call was made. billed stays None when the cost is unknown.


@dataclass(frozen=True)
class Limits:
    input_bytes: int        # the whole serialised request, not only the evidence
    output_tokens: int
    seconds: float


CODE = Limits(180 * 1024, 16_000, 240)
LIMITS = {"triage": Limits(24 * 1024, 700, 45), "select": CODE, "diagnosis": CODE}


@dataclass(frozen=True)
class Reply:
    value: BaseModel
    model: str
    processor: str
    route: str
    scripted: bool = False
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    billed: float | None = None     # None when the provider did not report a cost
    elapsed: float = 0.0


class Route(Protocol):
    name: str
    processor: str
    external: bool
    scripted: bool
    model: str
    price: tuple[float, float]      # highest accepted US$ per million input and output tokens

    def prepare(self, task: str, system: str, data: dict, schema: type[BaseModel], limits: Limits) -> bytes: ...
    def send(self, body: bytes, limits: Limits) -> dict: ...
    def complete(self, task: str, system: str, data: dict, schema: type[BaseModel], *, limits: Limits) -> Reply: ...


def strict_schema(schema):
    """Strict output needs every property listed as required and no unknown ones, at every level."""
    def tighten(node):
        if isinstance(node, list):
            return [tighten(item) for item in node]
        if not isinstance(node, dict):
            return node
        node = {key: ({name: tighten(value) for name, value in item.items()} if key in ("properties", "$defs")
                      else tighten(item)) for key, item in node.items() if key != "default"}
        if "properties" in node:
            node["required"] = list(node["properties"])
            node["additionalProperties"] = False
        return node
    return tighten(schema.model_json_schema())


def tokens(raw):
    """Usage as reported, without trusting its types."""
    usage = raw.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    count = lambda name: usage[name] if type(usage.get(name)) is int and 0 <= usage[name] < 10**9 else None
    cost = usage.get("cost")
    cost = float(cost) if type(cost) in (int, float) and 0 <= cost < 1000 else None     # NaN fails both comparisons
    return count("prompt_tokens"), count("completion_tokens"), cost


class Chat:
    """Behaviour common to all routes. Each one adds its own settings and transport."""
    name = processor = model = ""
    external, scripted = True, False
    price = (0.0, 0.0)
    answers = frozenset()       # accepted model names in the reply
    providers = frozenset()     # accepted provider names, when the reply states one

    def options(self, task, limits) -> dict[str, Any]:
        return {}

    def prepare(self, task, system, data, schema, limits):
        body = {"model": self.model, "messages": [{"role": "system", "content": system},
                                                  {"role": "user", "content": pack(data)}],
                "response_format": {"type": "json_schema", "json_schema": {
                    "name": schema.__name__, "strict": True, "schema": strict_schema(schema)}},
                "max_tokens": limits.output_tokens, "stream": False, **self.options(task, limits)}
        try:
            return json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
        except (TypeError, ValueError) as error:    # UnicodeEncodeError is a ValueError
            raise ModelError("invalid", type(error).__name__) from None

    def send(self, body, limits):
        raise NotImplementedError

    def read(self, raw, schema):
        """Accept one complete answer from the expected model that fits the schema exactly."""
        if raw.get("error"):
            raise ModelError("unavailable", "provider error")
        if raw.get("model") not in self.answers:
            raise ModelError("invalid", "unexpected model")
        if self.providers and raw.get("provider") is not None and raw["provider"] not in self.providers:
            raise ModelError("invalid", "unexpected provider")
        try:
            (choice,) = raw["choices"]
            if choice["finish_reason"] == "length":
                raise ModelError("invalid", CUT)
            if choice["finish_reason"] != "stop":
                raise ModelError("invalid", "incomplete answer")
            value = schema.model_validate_json(choice["message"]["content"], strict=True, extra="forbid")
        except ValidationError:
            # The validation message quotes the answer, so it is dropped here.
            raise ModelError("invalid", "answer does not fit the schema") from None
        except (KeyError, TypeError, ValueError, IndexError) as error:
            raise ModelError("invalid", type(error).__name__) from None
        prompt, completion, cost = tokens(raw)
        return Reply(value, raw["model"], self.processor, self.name, self.scripted, prompt, completion, cost)

    def complete(self, task, system, data, schema, *, limits):
        """One call without budget, stop switch or secret scan. The server always goes through Models.run."""
        return self.read(self.send(self.prepare(task, system, data, schema, limits), limits), schema)
