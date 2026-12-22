import asyncio
import json
import math
import time

import httpx
from pydantic import ValidationError

from .store import connect

BASE = "https://openrouter.ai/api/v1"
ROUTE = "relace/prime"
MAX_PRICE = {"prompt": 0.10, "completion": 0.80, "request": 0}
# Bound input to 14 KB plus message framing, then hold more than the worst token charge.
HOLD = 0.003
MAX_OUTPUT = 512


class ModelError(Exception):
    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code = code
        self.detail = detail


class Gateway:
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.transport = transport
        self.path = settings.ledger
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with connect(self.path, write=True) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS calls(
                  id INTEGER PRIMARY KEY, started REAL, batch TEXT, provider TEXT,
                  model TEXT, stage TEXT, prompt_tokens INTEGER, completion_tokens INTEGER,
                  billed REAL, reserved REAL, status TEXT, elapsed REAL);
            """)

    def reserve(self, batch, stage):
        with connect(self.path, write=True) as db:
            used = db.execute("SELECT coalesce(sum(reserved),0) FROM calls").fetchone()[0]
            if used + HOLD > self.settings.budget:
                raise ModelError("BUDGET_EXHAUSTED")
            return db.execute("""INSERT INTO calls(started,batch,provider,model,stage,reserved,status)
                               VALUES(?,?,?,?,?,?,'PENDING')""",
                              (time.time(), batch, ROUTE, self.settings.model, stage, HOLD)).lastrowid

    def usage(self, batch=None):
        with connect(self.path) as db:
            return dict(db.execute("""SELECT count(*) calls,coalesce(sum(prompt_tokens),0) prompt_tokens,
              coalesce(sum(completion_tokens),0) completion_tokens,coalesce(sum(billed),0) billed,
              coalesce(sum(reserved),0) reserved,coalesce(sum(status<>'OK'),0) errors
              FROM calls WHERE (? IS NULL OR batch=?)""", (batch,batch)).fetchone())

    def finish(self, rid, status, elapsed, usage):
        cost = usage.get("cost")
        if not isinstance(cost, (int, float)) or not math.isfinite(cost) or cost < 0:
            cost = None
        with connect(self.path, write=True) as db:
            db.execute("""UPDATE calls SET status=?,elapsed=?,prompt_tokens=?,completion_tokens=?,
                       billed=?,reserved=? WHERE id=?""",
                       (status, elapsed, usage.get("prompt_tokens"), usage.get("completion_tokens"),
                        cost, HOLD if cost is None else cost, rid))

    @property
    def headers(self):
        return {"Authorization": "Bearer " + self.settings.api_key}

    def check_route(self):
        with httpx.Client(timeout=15, transport=self.transport) as client:
            r = client.get(f"{BASE}/models/{self.settings.model}/endpoints", headers=self.headers)
            r.raise_for_status()
            endpoints = r.json()["data"]["endpoints"]
        for ep in endpoints:
            if ep.get("tag") != ROUTE:
                continue
            params = ep.get("supported_parameters", [])
            price = ep["pricing"]
            if ({"structured_outputs", "response_format"} <= set(params)
                    and float(price["prompt"])*1e6 <= MAX_PRICE["prompt"]
                    and float(price["completion"])*1e6 <= MAX_PRICE["completion"]
                    and not float(price.get("request", 0))):
                return {"tag": ROUTE, "pricing": price, "model": self.settings.model}
        raise ModelError("MODEL_UNAVAILABLE", "Check route and price limits")

    async def request(self, payload):
        async with asyncio.timeout(20):
            async with httpx.AsyncClient(timeout=20, transport=self.transport) as client:
                return await client.post(f"{BASE}/chat/completions", json=payload, headers=self.headers)

    def complete(self, system, inputs, schema, batch="runtime"):
        if self.settings.provider != "openrouter":
            raise ModelError("MODEL_UNAVAILABLE")
        payload = {
            "model": self.settings.model,
            "temperature": 0,
            "max_tokens": MAX_OUTPUT,
            "reasoning": {"enabled": False},
            "provider": {"only": [ROUTE], "allow_fallbacks": False, "require_parameters": True,
                         "max_price": MAX_PRICE, "data_collection": "deny"},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": json.dumps(inputs, ensure_ascii=False)}],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": schema.__name__, "strict": True, "schema": schema.model_json_schema()}},
        }
        if len(json.dumps(payload, ensure_ascii=False).encode()) > 14000:
            raise ModelError("INPUT_TOO_LONG")
        rid = self.reserve(batch, schema.__name__)
        start = time.perf_counter()
        usage, status = {}, "MODEL_UNAVAILABLE"
        try:
            response = asyncio.run(self.request(payload))
            if response.status_code != 200:
                raise ModelError(status, f"HTTP {response.status_code}")
            data = response.json()
            usage = data.get("usage") or {}
            if not isinstance(usage, dict):
                usage = {}
            if data.get("error") or "cost" not in usage:
                raise ModelError(status, "Provider failed or usage missing")
            if not (isinstance(usage["cost"], (int, float)) and 0 <= usage["cost"] <= HOLD):
                raise ModelError("BUDGET_EXHAUSTED")
            choice = data["choices"][0]
            if choice.get("finish_reason") != "stop":
                raise ModelError("INVALID_PROPOSAL", "Incomplete response")
            result = schema.model_validate_json(choice["message"]["content"], strict=True)
            status = "OK"
            return result
        except ModelError as exc:
            status = exc.code
            raise
        except (ValidationError, ValueError, KeyError, IndexError, AttributeError, TypeError) as exc:
            status = "INVALID_PROPOSAL"
            raise ModelError(status, type(exc).__name__) from None
        except (TimeoutError, httpx.HTTPError) as exc:
            raise ModelError(status, type(exc).__name__) from None
        finally:
            self.finish(rid, status, time.perf_counter()-start, usage)
