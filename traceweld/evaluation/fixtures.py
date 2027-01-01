"""Construct evidence directly from interventions. No simulator or inference imports."""

import json
from collections import Counter
from pathlib import Path
from typing import Literal

from traceweld.research.contracts import Row, opaque
from traceweld.robustness.schema import FieldName, Sample, Window
from traceweld.workbench.contracts import Attempt, Capture, Interval, ObservationRecord

MANIFEST = json.loads(Path(__file__).with_name("manifest-v1.json").read_text())
type Step = str | tuple[int, int]


def task_id(lane: int, i: int) -> str:
    return opaque("task", lane, i)


def operation(lane: int) -> str:
    return f"service-{lane} / work-{lane}"


def schedule(lanes: list[list[Step]], fault: str = "") -> Capture:
    records = []
    receipts = {}

    def interval(a: int, b: int) -> Interval:
        return Interval(start=a, end=b)

    def add(
        ref: str,
        svc: str,
        op: str,
        trace: str,
        at: int,
        ms: int,
        slot: Literal["ingress", "scheduled", "task"],
        resource: str,
        *,
        parent: str | None = None,
        metrics: dict[FieldName, float] | None = None,
        **kwargs,
    ) -> None:
        records.append(
            Sample(
                ref=ref,
                service=svc,
                operation=op,
                trace=trace,
                parent=parent,
                at=at,
                ms=ms,
                seen=at + ms,
                received=at + ms + 2,
                error=False,
                async_work=slot == "scheduled",
                metrics=metrics or {},
                wait=ms - 8 if slot == "ingress" else None,
            )
        )
        receipts[ref] = ObservationRecord(
            producer=1, consumer=1, cpu_pct=23, resource=resource, slot=slot, **kwargs
        )

    for lane, steps in enumerate(lanes):
        svc, op = operation(lane).split(" / ")
        pool = opaque("pool", lane)
        for n, step in enumerate(
            ["-"] * 3 + steps + ([] if fault == "open" and lane == len(lanes) - 1 else ["-"] * 3)
        ):
            i = n - 3
            t = 100 + 900 * n + 11 * lane
            trace, root, barrier, owner = [
                opaque(k, lane, i) for k in ("trace", "root", "commit", "owner")
            ]
            task = task_id(lane, i)
            q, j = (
                step
                if isinstance(step, tuple)
                else (190 if step in "qb" else 0, 211 if step in "jb" else 0)
            )
            block = 180 if step == "h" else 0
            if block:
                add(
                    owner,
                    svc,
                    "batch",
                    opaque("batch", lane, i),
                    t - 8,
                    block + 12,
                    "scheduled",
                    pool,
                    lease=interval(0, block + 12),
                )
            lookup = interval(block, block + 6 + (200 if step == "d" else 0))
            cursor = lookup.end
            attempts: tuple[Attempt, ...] = (Attempt(number=1, result="ok", lookup=lookup),)
            if step == "r":
                attempts = (
                    Attempt(
                        number=1,
                        result="temporary",
                        lookup=lookup,
                        backoff=interval(cursor, cursor + 175),
                    ),
                    Attempt(number=2, result="ok", lookup=interval(cursor + 175, cursor + 181)),
                )
                cursor += 181
            query = interval(cursor, cursor + 12 + q)
            flush = interval(query.end, query.end + 7 + j)
            duration = flush.end + 3 + (185 if step == "u" else 0)
            add(
                root,
                "gateway",
                op,
                trace,
                t,
                duration + 8,
                "ingress",
                pool,
                waits_for=task,
                wait=interval(4, duration + 4),
            )
            add(
                task,
                svc,
                op,
                trace,
                t + 4,
                duration,
                "task",
                pool,
                parent=root,
                metrics={
                    "query": query.duration,
                    "queue_wait": block,
                    "retries": len(attempts) - 1,
                    "cpu_pct": 23,
                },
                wait=interval(0, block),
                holder=owner if block else None,
                attempts=attempts,
                barrier=barrier,
                committed=barrier,
                query=None if fault == "timer" and i == 0 else query,
                flush=flush,
            )
    counts: Counter[str] = Counter()
    records.sort(key=lambda s: (s.at, s.ref))
    for s in records:
        counts[s.service] += 1
        seq = counts[s.service] - int(fault == "duplicate" and s.ref == task_id(0, 0))
        receipts[s.ref] = receipts[s.ref].model_copy(update={"producer": seq, "consumer": seq})
    return Capture(
        window=Window(start=0, onset=2700, cutoff=30000, records=tuple(records)),
        receipts=receipts,
        ends=dict(counts),
    )


def ordinary(spec: Row) -> Row:
    spans = []
    for i, parent in enumerate(spec["parent"]):
        spans.append(
            {
                "name": "catalog",
                "traceId": "1" * 32,
                "spanId": f"{i + 1:016x}",
                "parentSpanId": "" if parent is None else f"{parent + 1:016x}",
                "startTimeUnixNano": str(10**18 + spec["start"][i]),
                "endTimeUnixNano": str(10**18 + spec["end"][i]),
            }
        )
    return {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}
