"""Discrete-event checkout simulator. Only Capture crosses the inference boundary."""

from collections import Counter
from random import Random

from traceweld.research.contracts import opaque
from traceweld.robustness.schema import Sample, Window

from .contracts import Attempt, Capture, Interval, ObservationRecord

ROWS = (
    "query",
    "holder",
    "resolver",
    "retry",
    "journal",
    "serial",
    "parallel",
    "sequential",
    "overlap",
    "relapse",
    "gradual",
    "load",
    "normal",
    "missing",
    "gap",
    "conflict",
    "unknown",
    "detached",
    "late",
    "confounded",
    "orphan",
    "consumer",
)


def seed(family: int, row: str) -> int:
    return 62170 + 100 * family + ROWS.index(row)


def interval(a: int, b: int) -> Interval:
    return Interval(start=a, end=b)


def simulate(family: int, row: str) -> Capture:
    rng = Random(seed(family, row))
    cadence = 1050 + 17 * family
    records: list[Sample] = []
    receipts: dict[str, ObservationRecord] = {}
    counts: Counter[str] = Counter()

    def record(s: Sample, r: ObservationRecord) -> None:
        counts[s.service] += 1
        n = counts[s.service]
        receipts[s.ref] = r.model_copy(update={"producer": n, "consumer": n})
        records.append(s)

    for path in range(2 if row == "overlap" else 1):
        service = ("inventory", "payments")[path]
        operation = ("reserve", "commit")[path]
        resource = opaque(service, "pool")
        for i in range(-4, 10):
            start = (i + 4) * cadence + 80 + path * 40 + rng.randint(0, 15)
            task_at = start + 5
            trace, root, child, barrier, owner, job = (opaque(rng.getrandbits(96)) for _ in range(6))
            active = 0 <= i < 4
            extra = 194 + family * 3 + rng.randrange(35)
            q = 8 + rng.randrange(5) + family % 4
            dns = 4 + family % 3
            fs = 6 + family % 5
            block = backoff = unknown = 0
            if row in ("serial", "parallel", "confounded"):
                if 0 <= i < 6 and (row == "confounded" or i < 4):
                    q += extra
                if 0 <= i < 6 and (row == "confounded" or i >= 2):
                    fs += extra + 12
            elif row == "sequential":
                if 0 <= i < 2:
                    q += extra
                if 5 <= i < 8:
                    fs += extra
            elif row == "overlap":
                if path == 0 and active:
                    q += extra
                if path == 1 and 2 <= i < 6:
                    fs += extra
            elif row == "relapse":
                if i in (0, 1, 3, 4):
                    q += extra
            elif row == "gradual":
                if 0 <= i < 5:
                    q += (35, 80, 170, 195, 215)[i]
            elif row == "late" and i == 5:
                fs += extra
            elif active:
                if row in ("orphan", "holder"):
                    block = extra
                elif row == "resolver":
                    dns += extra
                elif row == "retry":
                    backoff = extra
                elif row in ("journal", "detached"):
                    fs += extra
                elif row == "unknown":
                    unknown = extra
                elif row != "normal":
                    q += extra
            cpu = rng.randrange(15, 55)
            if block or (row == "load" and active):
                cpu = 94
                length = block or extra
                if row != "orphan":
                    record(
                        Sample(
                            ref=owner,
                            service=service,
                            operation="compact",
                            trace=job,
                            at=task_at - 2,
                            ms=length + 2,
                            seen=task_at + length,
                            received=task_at + length + 1,
                            async_work=True,
                            error=False,
                        ),
                        ObservationRecord(
                            producer=0,
                            consumer=0,
                            slot="scheduled",
                            resource=resource if block else opaque(service, "other"),
                            cpu_pct=cpu,
                            lease=interval(0, length + 2),
                        ),
                    )
            lookup = interval(block, block + dns)
            attempts: tuple[Attempt, ...] = (Attempt(number=1, lookup=lookup, result="ok"),)
            at = lookup.end
            if backoff:
                attempts = (
                    Attempt(
                        number=1, lookup=lookup, result="temporary", backoff=interval(at, at + backoff)
                    ),
                    Attempt(number=2, lookup=interval(at + backoff, at + backoff + 4), result="ok"),
                )
                at += backoff + 4
            query = interval(at, at + q)
            parallel = row == "parallel"
            journal_start = at if parallel else query.end
            flush = interval(journal_start, journal_start + fs)
            elapsed = max(flush.end, query.end) + 3 + unknown
            duration = elapsed + 10
            record(
                Sample(
                    ref=root,
                    service="gateway",
                    operation=operation,
                    trace=trace,
                    at=start,
                    ms=duration,
                    wait=elapsed,
                    seen=start + duration,
                    received=start + duration + 1,
                    error=False,
                ),
                ObservationRecord(
                    producer=0,
                    consumer=0,
                    slot="ingress",
                    resource=resource,
                    cpu_pct=cpu,
                    waits_for=child,
                    wait=interval(5, elapsed + 5),
                ),
            )
            record(
                Sample(
                    ref=child,
                    service=service,
                    operation=operation,
                    trace=trace,
                    parent=root,
                    at=task_at,
                    ms=elapsed,
                    seen=task_at + elapsed,
                    received=task_at + elapsed + 1,
                    error=False,
                    metrics={
                        "query": float(1 if active and row == "conflict" else q),
                        "queue_wait": float(block),
                        "retries": float(len(attempts) - 1),
                        "cpu_pct": float(cpu),
                    },
                ),
                ObservationRecord(
                    producer=0,
                    consumer=0,
                    slot="task",
                    resource=resource,
                    cpu_pct=cpu,
                    holder=owner if block else None,
                    wait=interval(0, block),
                    attempts=attempts,
                    query=None if active and row == "missing" else query,
                    flush=flush,
                    barrier=barrier,
                    committed=None if active and row == "detached" else barrier,
                    join="all" if parallel else "serial",
                ),
            )
            if i == 1 and row in ("gap", "consumer"):
                r = receipts[child]
                receipts[child] = r.model_copy(
                    update={("producer" if row == "gap" else "consumer"): r.producer + 1}
                )
    ordered = sorted(records, key=lambda x: (x.at, x.ref))
    # Gateway streams interleave across routes. Preserve corruption in the task stream.
    n = 0
    for s in ordered:
        if s.service == "gateway":
            n += 1
            receipts[s.ref] = receipts[s.ref].model_copy(update={"producer": n, "consumer": n})
    return Capture(
        window=Window(start=0, onset=4 * cadence, cutoff=14 * cadence, records=tuple(ordered)),
        receipts=receipts,
        ends=dict(counts),
    )
