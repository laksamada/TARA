"""All targets and procedures are bound by the operator, never by ticket content."""
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class Profile:
    key: str
    name: str
    team: str
    release: str
    workflow: str
    permissions: frozenset[str]
    check: str = ""
    operation: str | None = None
    required: frozenset[str] = frozenset()
    action_label: str = ""
    success: str = ""
    description: str = ""
    changed: str = ""

    def public(self):
        return {"id": self.key, "name": self.name, "team": self.team, "release": self.release,
                "capabilities": sorted(self.permissions)}


@dataclass(frozen=True)
class Target:
    org: str
    user: str
    reference: str | None = None


@dataclass(frozen=True)
class Finding:
    signal: Literal["DEFECT", "PATCH_AVAILABLE", "PREVIOUS_FIX", "EXPECTED", "UNCERTAIN"]
    summary: str
    fingerprint: str | None = None
    handoff: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()


class Denied(Exception):
    pass


class Connector(Protocol):
    profile: Profile

    def relevant(self, text: str) -> bool: ...
    def diagnose(self, target: Target, log) -> Finding: ...


class Procedure(Connector, Protocol):
    def context(self, target: Target) -> str | None: ...
    def apply(self, target: Target, fingerprint: str, key: str) -> None: ...
    def verify(self, target: Target, key: str) -> tuple[bool, str]: ...


def require(profile, grant):
    if grant not in profile.permissions:
        raise Denied()
