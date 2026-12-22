import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

MODEL_ID = "deepseek/deepseek-v4.1-flash-1214"
ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    tickets: Path
    application: Path
    ledger: Path
    provider: str = "mock"
    api_key: str = field(default="", repr=False)
    model: str = MODEL_ID
    budget: float = 2.5
    writes: bool = False
    verify_at: tuple[float, ...] = (0, 10, 30)
    step_delay: float = 0.45
    background: bool = True
    secure: bool = False
    web: Path = ROOT / "web" / "out"

    def __post_init__(self):
        if self.provider not in {"mock", "openrouter"}:
            raise ValueError("Unsupported model provider")
        if self.provider == "openrouter" and not self.api_key:
            raise ValueError("Set OPENROUTER_API_KEY on the server")
        if not 0 <= self.budget <= 2.5:
            raise ValueError("Use at most US$2.50 per environment")
        if len({p.resolve() for p in (self.application, self.tickets, self.ledger)}) != 3:
            raise ValueError("Use separate files for tickets, application state and cost accounting")

    @property
    def write_enabled(self):
        return self.writes and not (self.tickets.parent / "STOP_WRITES").exists()

    @classmethod
    def load(cls):
        env = {**dotenv_values(ROOT / ".env"), **os.environ}
        if env.get("APP_ENV", "simulation") != "simulation":
            raise ValueError("Only the simulation environment is supported")
        data = Path(env.get("DATA_DIR", ROOT / "var"))
        return cls(
            tickets=Path(env.get("TICKETS_DB_PATH", data / "tickets.db")),
            application=Path(env.get("APP_DB_PATH", data / "application.db")),
            ledger=Path(env.get("LEDGER_DB_PATH", data / "usage.db")),
            provider=env.get("MODEL_PROVIDER", "mock"),
            api_key=env.get("OPENROUTER_API_KEY", ""),
            model=env.get("MODEL_ID", MODEL_ID),
            budget=min(2.5, float(env.get("BUDGET_USD", "2.5"))),
            writes=env.get("WRITE_ENABLED", "false").lower() == "true",
            secure=bool(env.get("RAILWAY_ENVIRONMENT_ID")),
        )


def user(identifier, name, department, role="employee", team=""):
    return dict(id=identifier, name=name, department=department, role=role, team=team)


USERS = {p["id"]: p for p in [
    user("marketing_1", "Naya Putri", "Marketing"),
    user("marketing_2", "Bagas Adi", "Marketing"),
    user("sales_1", "Rizki Utama", "Sales"),
    user("operations_1", "Ratih Dewi", "Operasional"),
    user("operations_2", "Andi Setiawan", "Operasional"),
    user("hr_1", "Dina Kurnia", "HR"),
    user("finance_1", "Rama Kusuma", "Keuangan"),
    user("customer_1", "Tari Wulan", "Pelanggan", "customer"),
    user("customer_2", "Farhan Akbar", "Pelanggan", "customer"),
    user("it_1", "Salsa Anisa", "IT Support", "it", "it"),
    user("dev_niaga", "Arif Wijaya", "Pengembang Niaga", "developer", "dev_niaga"),
    user("dev_people", "Citra Lestari", "Pengembang Ruang Kerja", "developer", "dev_people"),
]}

TEAM_NAMES = {"it": "IT Support", "dev_niaga": "Pengembang Niaga", "dev_people": "Pengembang Ruang Kerja"}
