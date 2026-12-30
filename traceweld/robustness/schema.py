from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from traceweld.research.contracts import Frozen, Id, Row

type Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,48}$")]
type FieldName = Literal[
    "pool_pct",
    "active",
    "connections",
    "acquire",
    "query",
    "locks",
    "disconnects",
    "timeouts",
    "retries",
    "cancelled",
    "transport",
    "available",
    "queue",
    "queued_ms",
    "workers_pct",
    "completed",
    "hits",
    "misses",
    "breaker",
    "allocation_errors",
    "cpu_pct",
    "transactions_failed",
    "fanout",
    "queue_wait",
    "cache_ms",
]


class Sample(Frozen):
    ref: Id
    service: Name
    operation: Name
    at: float
    seen: float
    received: float
    trace: Id | None = None
    parent: Id | None = None
    ms: float = Field(default=0, ge=0, le=60000)
    error: bool | None = None
    wait: float | None = Field(default=None, ge=0)
    async_work: bool = False
    version: int | None = None
    change: Literal["deploy", "configure", "rollback"] | None = None
    log: Literal["ok", "failed", "timeout", "cancelled", "refused"] | None = None
    metrics: dict[FieldName, float] = Field(default_factory=dict, max_length=24)

    @model_validator(mode="after")
    def clocks(self) -> Self:
        if (
            self.seen < self.at + self.ms
            or self.received < self.seen
            or self.change
            and (self.trace or self.version is None)
        ):
            raise ValueError("Invalid observation")
        if any(v < 0 for v in self.metrics.values()):
            raise ValueError("Invalid measurement")
        return self


class Window(Frozen):
    start: float
    onset: float
    cutoff: float
    records: tuple[Sample, ...] = Field(max_length=192)

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if not self.start < self.onset < self.cutoff:
            raise ValueError("Invalid scope")
        return self

    def visible(self) -> list[Sample]:
        by_id: dict[str, Sample] = {}
        for r in self.records:
            if r.at < self.start or r.received > self.cutoff or r.at < self.onset < r.at + r.ms:
                continue
            if r.ref in by_id and r != by_id[r.ref]:
                raise ValueError("Conflicting identities")
            by_id[r.ref] = r
        if len(by_id) > 96:
            raise ValueError("Tool record limit")
        return sorted(by_id.values(), key=lambda r: (r.at, r.ref))

    def clean(self) -> Row:
        return self.model_copy(update={"records": tuple(self.visible())}).model_dump(
            mode="json", exclude_none=True
        )
