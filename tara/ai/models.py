"""The only way the server calls a model: stop switch, secret scan, budget, one attempt, settlement."""
import json
import logging
import time
from dataclasses import replace
from datetime import datetime, timezone

from tara.repo import policy

from .base import LIMITS, ModelError, tokens
from .remote import Local, OpenRouter, OpenRouterTee, Tinfoil
from .scripted import Scripted, kit_files

LOG = logging.getLogger("tara")
# httpx and the OpenAI client can log addresses and bodies. Neither belongs in the server log.
for _name in ("httpx", "httpcore", "openai"):
    logging.getLogger(_name).setLevel(logging.WARNING)
WINDOW, OVERLAP = 20_000, 8_000


def _texts(value, path="x.js"):
    """Every text with the file that it comes from. Text from elsewhere is read like source code."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        if isinstance(value.get("path"), str):
            path = value["path"]
        for key, item in value.items():
            yield path, key
            if isinstance(item, str) and 0 < len(item) <= 300 and not any(c.isspace() for c in item):
                yield path, f'{key}="{item}"'     # {"password": "x"} is as telling as password="x".
            yield from _texts(item, path)
    elif isinstance(value, list):
        for item in value:
            yield from _texts(item, path)


def leaks(body):
    """Whether the serialised request contains something shaped like a secret.

    The bytes are parsed back so that each text is checked as the model reads it. Inside JSON, escaped quotes
    and line breaks would hide an assignment from the patterns, or make ordinary code look like one.
    """
    request = json.loads(body)
    request["messages"] = [{**m, "content": json.loads(m["content"]) if m["role"] == "user" else m["content"]}
                           for m in request["messages"]]
    for path, text in _texts(request):
        # The core scan reads the first 20,000 characters of a line. Minified text can be longer.
        lines = [line[at:at + WINDOW] for line in text.split("\n")
                 for at in range(0, max(1, len(line) - OVERLAP), WINDOW - OVERLAP)]
        if policy.secrets(path, "\n".join(lines)):
            return True
    return False


class Models:
    def __init__(self, settings, db, clock=time.time):
        self.settings, self.db, self.clock = settings, db, clock
        self.down = False       # The test kit sets this to rehearse an outage of the scripted routes.

    def route(self, name):
        s = self.settings
        if name == "openrouter":
            return OpenRouter(s.openrouter_key)
        if name == "openrouter-tee":
            return OpenRouterTee(s.openrouter_key)
        if name == "tinfoil":
            return Tinfoil(s.tinfoil_key)
        if name == "local":
            return Local(s.local_model_url, s.local_model)
        if name == "scripted":
            return Scripted(kit_files() if s.kit else None)
        raise ModelError("off")

    def triage(self):
        """The configured triage route. Raises ModelError("off") when there is none."""
        return self.route(self.settings.triage_route)

    def code(self, access):
        """The route for a project's code access: 'off', 'local' or 'cloud'."""
        return self.route({"local": "local", "cloud": self.settings.cloud_route}.get(access, "off"))

    def run(self, route, *, project_id, task, system, data, schema, seconds=None):
        """Call once and return a Reply, or raise ModelError. seconds may shorten the task's own limit.

        project_id is None only for operator commands. Those count against the server budget alone.
        """
        if self.settings.stopped:
            raise ModelError("stopped")
        if self.down and route.name == "scripted":
            raise ModelError("unavailable", "switched off in the test kit")
        limits = LIMITS[task]
        if seconds is not None:
            limits = replace(limits, seconds=min(limits.seconds, seconds))
        body = route.prepare(task, system, data, schema, limits)
        if len(body) > limits.input_bytes:
            raise ModelError("too_long")
        if leaks(body):
            raise ModelError("secret")
        # A token is at least one byte, so the byte count can never underestimate the input.
        hold = (len(body) * route.price[0] + limits.output_tokens * route.price[1]) / 1e6
        call = self._reserve(route, project_id, task, hold)
        start, raw, reply, failure = self.clock(), {}, None, None
        try:
            raw = route.send(body, limits)
            reply = route.read(raw, schema)
        except ModelError as error:
            failure = error
        except Exception as error:
            failure = ModelError("unavailable", type(error).__name__)
        elapsed = max(0.0, self.clock() - start)
        prompt, completion, cost = tokens(raw)
        if cost is None and prompt is not None and completion is not None:
            cost = (prompt * route.price[0] + completion * route.price[1]) / 1e6
        if failure and not failure.sent:
            cost = 0.0
        with self.db.write() as db:
            # billed stays NULL when the cost is unknown. The full reservation then keeps counting.
            db.execute("""UPDATE calls SET status=?,billed=?,prompt_tokens=?,completion_tokens=?,elapsed=? WHERE id=?""",
                       (failure.code if failure else "ok", cost, prompt, completion, elapsed, call))
        if failure:
            LOG.warning("Model call %s through %s failed (%s: %s)", task, route.name, failure.code, failure.detail)
            failure.elapsed, failure.billed = elapsed, cost
            raise failure from None
        return replace(reply, elapsed=elapsed, billed=cost)

    def _reserve(self, route, project_id, task, hold):
        """Check both daily budgets and record the reservation in one transaction."""
        now = self.clock()
        day = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
        spent = "SELECT coalesce(sum(coalesce(billed,reserved)),0) FROM calls WHERE day=?"
        with self.db.write() as db:
            if hold > 0 and db.execute(spent, (day,)).fetchone()[0] + hold > self.settings.budget:
                raise ModelError("budget", "server")
            if project_id is not None:
                project = db.execute("SELECT budget FROM projects WHERE id=?", (project_id,)).fetchone()
                if project is None:
                    raise ModelError("unavailable", "project is gone")
                if hold > 0 and (db.execute(spent + " AND project_id=?", (day, project_id)).fetchone()[0] + hold
                                 > project["budget"]):
                    raise ModelError("budget", "project")
            return db.execute("""INSERT INTO calls(project_id,day,task,route,model,reserved,created)
                                 VALUES(?,?,?,?,?,?,?)""",
                              (project_id, day, task, route.name, route.model, hold, now)).lastrowid
