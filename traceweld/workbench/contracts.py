"""Bounded Track B observations and decisions. All times are milliseconds on one synthetic clock."""

from typing import Literal, Self

from pydantic import Field, model_validator

from traceweld.research.contracts import Frozen, Id
from traceweld.robustness.schema import Window

type Kind = Literal["query", "resolver", "retry", "journal", "holder"]
KINDS: tuple[Kind, ...] = ("query", "resolver", "retry", "journal", "holder")


class Interval(Frozen):
    start: int = Field(ge=0)
    end: int = Field(ge=0)

    @property
    def duration(self) -> int:
        return self.end - self.start


class Attempt(Frozen):
    number: int
    lookup: Interval
    result: Literal["temporary", "ok"]
    backoff: Interval | None = None


class ObservationRecord(Frozen):
    """Side receipt keyed to the original Sample. Offsets relative to that sample."""

    producer: int
    consumer: int
    lost: int = 0
    cpu_pct: int = Field(ge=0, le=100)
    slot: Literal["ingress", "task", "scheduled"]
    resource: Id
    waits_for: Id | None = None
    wait: Interval | None = None
    holder: Id | None = None
    lease: Interval | None = None
    query: Interval | None = None
    attempts: tuple[Attempt, ...] = Field(default=(), max_length=2)
    flush: Interval | None = None
    barrier: Id | None = None
    committed: Id | None = None
    join: Literal["serial", "all"] = "serial"


class Capture(Frozen):
    source: Literal["checkout-b1"] = "checkout-b1"
    window: Window
    receipts: dict[Id, ObservationRecord] = Field(max_length=96)
    # Producer high-water marks, including scheduled work. Initial sequence is 1.
    ends: dict[str, int] = Field(max_length=6)

    @model_validator(mode="after")
    def scope(self) -> Self:
        rows = self.window.records
        refs = {r.ref for r in rows}
        if (
            not rows
            or len(rows) != len(refs)
            or len(rows) > 96
            or refs != self.receipts.keys()
            or len(self.window.visible()) != len(rows)
            or {r.service for r in rows} != self.ends.keys()
        ):
            raise ValueError("Incomplete snapshot, duplicate identity or outside cutoff")
        return self


class DerivedFeature(Frozen):
    method: Literal["join-union-b1"] = "join-union-b1"
    operation: str
    task: Id
    ingress: Id
    baseline: tuple[Id, ...]
    normal_ms: float
    elapsed_ms: float
    exclusive_ms: float
    measured_ms: float
    overlap_ms: float
    unknown_ms: float
    symptom: bool
    excess: dict[Kind, float]


class Episode(Frozen):
    key: Id
    operation: str
    members: tuple[Id, ...]
    onset: tuple[float, float]
    recovery: tuple[float, float] | None
    relation: Literal["single", "serial", "overlap", "unresolved"]


class Hypothesis(Frozen):
    episode: Id
    mechanism: Kind
    refs: tuple[Id, ...] = Field(min_length=1, max_length=96)


class EvidenceBinding(Frozen):
    witnesses: tuple[Id, ...]
    support: tuple[Id, ...]
    contrary: tuple[Id, ...]
    missing: tuple[str, ...]


class AcceptedClaim(Frozen):
    episode: Id
    operation: str
    mechanism: Kind
    evidence: EvidenceBinding


class UnresolvedHypothesis(Frozen):
    proposal: Hypothesis
    evidence: EvidenceBinding


class AbstentionRecord(Frozen):
    codes: tuple[str, ...]
    residual: tuple[Id, ...]
    next_measurement: tuple[str, ...]


class Report(Frozen):
    snapshot: str
    features: tuple[DerivedFeature, ...]
    episodes: tuple[Episode, ...]
    proposals: tuple[Hypothesis, ...]
    accepted: tuple[AcceptedClaim, ...]
    unresolved: tuple[UnresolvedHypothesis, ...]
    abstention: AbstentionRecord | None
    contradictions: tuple[Id, ...]
    complete: bool
