from datetime import datetime, timedelta
from typing import Protocol, TypedDict


class FixtureClock:
    def __init__(self, instant: datetime):
        if instant.utcoffset() is None:
            raise ValueError("Fixture time requires an offset")
        self._instant = instant

    def now(self) -> datetime:
        return self._instant

    def advance(self, minutes: int) -> None:
        self._instant += timedelta(minutes=minutes)


class Proposal(TypedDict):
    baseRevision: int
    changedRuns: list[dict]
    unserved: list[str]
    reasons: list[dict]
    solverStatus: str


class Planner(Protocol):
    def solve(self, snapshot: dict, event: dict, policy: dict, clock: FixtureClock) -> Proposal: ...
    def validate(self, snapshot: dict, proposal: Proposal) -> list[dict]: ...
