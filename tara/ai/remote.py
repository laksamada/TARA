"""Routes that reach a model over a connection: OpenRouter, Tinfoil and a server in the owner's network."""
import asyncio
import json

import httpx

from .base import Chat, ModelError

OPENROUTER = "https://openrouter.ai/api/v1"
REPLY_BYTES = 2_000_000
FLASH = "deepseek/deepseek-v4.1-flash-1214"
FLASH_DATED = "deepseek/deepseek-v4.1-flash-20261214"    # The name OpenRouter lists for the same release.
MISSING_SDK = ("The Tinfoil route needs its verifying client. Run: python -m pip install -r requirements-code.txt")


def _json(content):
    try:
        raw = json.loads(content)
    except (ValueError, RecursionError):
        raise ModelError("invalid", "reply is not JSON") from None
    if not isinstance(raw, dict):
        raise ModelError("invalid", "reply is not an object")
    return raw


async def _within(seconds, work):
    # httpx limits each read. A slow trickle would outlive that, so the whole call has one deadline.
    async with asyncio.timeout(seconds):
        return await work


def _run(seconds, work):
    try:
        return asyncio.run(_within(seconds, work))
    except TimeoutError:
        raise ModelError("unavailable", "timeout") from None


class Http(Chat):
    """Sends the scanned bytes unchanged to one address."""
    url = ""
    key = ""
    hints = {}      # What a status means for the operator, when the number alone does not say it.

    def __init__(self, transport=None):
        self.transport = transport

    def send(self, body, limits):
        return _json(_run(limits.seconds, self._post(body, limits)))

    async def _post(self, body, limits):
        headers = {"Content-Type": "application/json"} | ({"Authorization": "Bearer " + self.key} if self.key else {})
        content = bytearray()
        try:
            # No redirects and no proxy from the environment: the address in the settings is the only recipient.
            async with httpx.AsyncClient(timeout=httpx.Timeout(limits.seconds, connect=10), follow_redirects=False,
                                         trust_env=False, transport=self.transport) as client:
                async with client.stream("POST", self.url + "/chat/completions", content=body, headers=headers) as reply:
                    if reply.status_code != 200:
                        raise ModelError("unavailable", self.hints.get(reply.status_code, f"HTTP {reply.status_code}"))
                    async for part in reply.aiter_bytes():
                        content += part
                        if len(content) > REPLY_BYTES:
                            raise ModelError("invalid", "reply too large")
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            raise ModelError("unavailable", type(error).__name__,
                             sent=not isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout))) from None
        return bytes(content)


def _policy(provider, prompt, completion):
    return {"only": [provider], "allow_fallbacks": False, "require_parameters": True, "data_collection": "deny",
            "zdr": True, "max_price": {"prompt": prompt, "completion": completion, "request": 0}}


class OpenRouter(Http):
    """Triage and code. An account set to "ZDR only" accepted this endpoint in December 2026."""
    name, processor = "openrouter", "Modal melalui OpenRouter"
    url, model, price = OPENROUTER, FLASH, (0.25, 1.00)
    answers, providers = frozenset({FLASH, FLASH_DATED}), frozenset({"Modal"})
    endpoint = "modal"
    effort = "medium"       # With "high" this endpoint sometimes thinks until the token limit and never answers.
    hints = {404: "HTTP 404, no allowed endpoint. Check openrouter.ai/settings/privacy"}

    def __init__(self, key, transport=None):
        super().__init__(transport)
        self.key = key

    def options(self, task, limits):
        how = {"temperature": 0, "reasoning": {"enabled": False}} if task == "triage" else {
            "reasoning": {"effort": self.effort, "exclude": True}}
        return {**how, "provider": _policy(self.endpoint, *self.price)}


class OpenRouterTee(OpenRouter):
    """Code only. OpenRouter refused this endpoint in December 2026 while the account was set to "ZDR only"."""
    name, processor = "openrouter-tee", "Enklave Tinfoil melalui OpenRouter"
    model, price = FLASH + ":tee", (0.60, 1.45)
    answers, providers = frozenset({FLASH + ":tee", FLASH_DATED + ":tee"}), frozenset({"Tinfoil"})
    endpoint, effort = "tinfoil", "high"


class Local(Http):
    name, processor, external = "local", "Komputer sendiri (model lokal)", False

    def __init__(self, url, model, transport=None):
        super().__init__(transport)
        self.url, self.model, self.answers = url.rstrip("/"), model, frozenset({model})

    def options(self, task, limits):
        # Triage must fit in 45 seconds, so thinking is off even when the server was started with it on.
        return {"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}} if task == "triage" else {}


class Tinfoil(Chat):
    """The SDK checks the enclave before it returns a client. There is no other way out of this class."""
    name, processor = "tinfoil", "Enklave Tinfoil"
    model, price = "deepseek-v4-1-flash-1214", (0.60, 1.45)
    answers = frozenset({model})

    def __init__(self, key):
        self.key = key

    def options(self, task, limits):
        return {"chat_template_kwargs": {"thinking": True, "reasoning_effort": "high"}}

    def send(self, body, limits):
        try:
            from tinfoil import create_async_client
        except ImportError:
            raise ModelError("unavailable", MISSING_SDK, sent=False) from None
        try:
            return _run(limits.seconds, self._ask(create_async_client, json.loads(body), limits))
        except ModelError:
            raise
        except Exception as error:      # attestation, network and API errors have unrelated base classes
            raise ModelError("unavailable", type(error).__name__) from None

    async def _ask(self, connect, body, limits):
        # The OpenAI client only accepts parameters it knows by name. This one travels in the body as is.
        extra = {"chat_template_kwargs": body.pop("chat_template_kwargs")}
        client = await connect(api_key=self.key, max_retries=0, timeout=limits.seconds)
        async with client:
            answer = await client.chat.completions.create(**body, extra_body=extra)
        raw = answer.model_dump()
        if not isinstance(raw, dict):
            raise ModelError("invalid", "reply is not an object")
        return raw
