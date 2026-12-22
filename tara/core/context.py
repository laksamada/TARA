"""What every part of the server receives. Built once in tara.server."""
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .db import Database
from .settings import Settings


@dataclass(frozen=True)
class Context:
    settings: Settings
    db: Database
    clock: Callable[[], float] = time.time
    models: Any = None          # tara.ai.models.Models
    open_source: Any = None     # tara.repo.sources.open_source(ctx, project_id) -> Source
    github: Any = None          # tara.repo.github.GitHub, or None when not configured
