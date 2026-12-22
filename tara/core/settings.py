"""Server settings. Secrets never appear in repr or in a response."""
import ipaddress
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
TRIAGE_ROUTES = {"off", "scripted", "openrouter", "local"}
CLOUD_ROUTES = {"off", "scripted", "tinfoil", "openrouter-tee"}


def origin_of(value):
    """Return a normalised scheme://host[:port], or raise ValueError."""
    parts = urlsplit(value.strip())
    host = (parts.hostname or "").rstrip(".").lower()
    if (parts.scheme not in {"http", "https"} or not host or parts.username or parts.password
            or parts.path not in {"", "/"} or parts.query or parts.fragment or "*" in host
            or not host.replace(":", "").replace(".", "").replace("-", "").replace("_", "").isalnum()):
        raise ValueError("origin")
    host = "[" + host + "]" if ":" in host else host.encode("idna").decode()
    port = parts.port
    default = {"http": 80, "https": 443}[parts.scheme]
    return f"{parts.scheme}://{host}" + (f":{port}" if port and port != default else "")


def loopback(origin):
    host = urlsplit(origin).hostname or ""
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def private_url(url):
    """Local models must stay on this machine or a private address."""
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or parts.username or parts.password or not parts.hostname:
        return False
    if loopback(url):
        return True
    try:
        address = ipaddress.ip_address(parts.hostname)
    except ValueError:
        return False
    return address.is_private and not address.is_link_local and not address.is_unspecified


@dataclass(frozen=True)
class Settings:
    data: Path
    hub_origin: str = "http://localhost:8080"
    intake_origin: str = "http://127.0.0.1:8080"
    secret: str = field(default="", repr=False)
    open_signup: bool = False
    triage_route: str = "off"
    cloud_route: str = "off"
    local_model_url: str = "http://127.0.0.1:8081/v1"
    local_model: str = "qwen4-35b-a3b"
    openrouter_key: str = field(default="", repr=False)
    tinfoil_key: str = field(default="", repr=False)
    budget: float = 2.5
    local_repos: Path | None = None
    github_app_id: str = ""
    github_slug: str = ""
    github_client_id: str = ""
    github_client_secret: str = field(default="", repr=False)
    github_key_file: Path | None = None
    client_ip_header: str = ""
    kit: bool = False
    background: bool = True

    def __post_init__(self):
        for name in ("hub_origin", "intake_origin"):
            object.__setattr__(self, name, origin_of(getattr(self, name)))
        local = loopback(self.hub_origin) and loopback(self.intake_origin)
        if self.hub_origin == self.intake_origin and not local:
            raise ValueError("Serve the widget from a different origin than the staff site")
        if not local and not (self.hub_origin.startswith("https://") and self.intake_origin.startswith("https://")):
            raise ValueError("Public origins must use HTTPS")
        if self.kit and not local:
            raise ValueError("The test kit only runs on this computer")
        if self.triage_route not in TRIAGE_ROUTES or self.cloud_route not in CLOUD_ROUTES:
            raise ValueError("Unknown model route")
        if "scripted" in (self.triage_route, self.cloud_route) and not local:
            raise ValueError("Scripted answers are for local tests only")
        if self.triage_route == "openrouter" and not self.openrouter_key:
            raise ValueError("Set OPENROUTER_API_KEY on the server")
        if self.cloud_route == "openrouter-tee" and not self.openrouter_key:
            raise ValueError("Set OPENROUTER_API_KEY on the server")
        if self.cloud_route == "tinfoil" and not self.tinfoil_key:
            raise ValueError("Set TINFOIL_API_KEY on the server")
        if not private_url(self.local_model_url):
            raise ValueError("The local model must use a loopback or private address")
        if self.open_signup and self.local_repos:
            raise ValueError("Leave TARA_LOCAL_REPOS empty while sign-up is open. Every organisation could read those folders")
        if not 0 <= self.budget <= 100:
            raise ValueError("Choose a daily budget between US$0 and US$100")
        if self.secret and len(self.secret) < 32:
            raise ValueError("TARA_SECRET needs at least 32 characters")

    @property
    def secure(self):
        return self.hub_origin.startswith("https://")

    @property
    def database(self):
        return self.data / "hub.db"

    @property
    def stopped(self):
        return (self.data / "STOP").exists()

    @property
    def github_ready(self):
        return bool(self.github_app_id and self.github_slug and self.github_client_id
                    and self.github_client_secret and self.github_key_file)

    def signing_key(self):
        if self.secret:
            return self.secret.encode()
        path = self.data / "secret.key"
        self.data.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="ascii") as stream:
                stream.write(secrets.token_urlsafe(48))
        except FileExistsError:
            pass
        key = path.read_text(encoding="ascii").strip()
        if len(key) < 32:
            raise ValueError(f"{path} is incomplete. Delete it and start Tara again, or set TARA_SECRET")
        return key.encode()

    @classmethod
    def load(cls, env=None):
        if env is None:
            env = {**dotenv_values(ROOT / ".env"), **os.environ}
        get = lambda name, default="": (env.get(name) or default).strip()
        flag = lambda name: get(name).lower() == "true"
        path = lambda name: Path(get(name)).expanduser().resolve() if get(name) else None
        return cls(
            data=Path(get("TARA_DATA_DIR") or ROOT / "var" / "hub").expanduser().resolve(),
            hub_origin=get("TARA_HUB_ORIGIN", cls.hub_origin),
            intake_origin=get("TARA_INTAKE_ORIGIN", cls.intake_origin),
            secret=get("TARA_SECRET"), open_signup=flag("TARA_OPEN_SIGNUP"),
            triage_route=get("TARA_TRIAGE_ROUTE", "off"), cloud_route=get("TARA_CLOUD_ROUTE", "off"),
            local_model_url=get("TARA_LOCAL_MODEL_URL", cls.local_model_url),
            local_model=get("TARA_LOCAL_MODEL", cls.local_model),
            openrouter_key=get("OPENROUTER_API_KEY"), tinfoil_key=get("TINFOIL_API_KEY"),
            budget=float(get("TARA_BUDGET_USD", "2.5")), local_repos=path("TARA_LOCAL_REPOS"),
            github_app_id=get("GITHUB_APP_ID"), github_slug=get("GITHUB_APP_SLUG"),
            github_client_id=get("GITHUB_CLIENT_ID"), github_client_secret=get("GITHUB_CLIENT_SECRET"),
            github_key_file=path("GITHUB_PRIVATE_KEY_FILE"),
            client_ip_header=get("TARA_CLIENT_IP_HEADER"), kit=flag("TARA_KIT"))
