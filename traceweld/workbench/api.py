"""Finite, public synthetic replays. No user evidence, database, jobs or providers."""

from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Response

from traceweld.hierarchical import investigate
from traceweld.research.contracts import Frozen

from .contracts import Capture, Hypothesis, Report
from .measure import measure, segment
from .ranking import order
from .simulator import simulate
from .verify import rank, verify

# Fixed B1 training fit. Only used to inspect alternate orders on fictional replays.
FIT = (
    0.1667936107349009,
    -0.5119518175503803,
    -0.16573416822932738,
    1.8303291239184034,
    -3.120807376429372,
    0.0,
    1.054301316834025,
)
REPLAYS = (
    "query",
    "load",
    "parallel",
    "sequential",
    "confounded",
    "holder",
    "retry",
    "resolver",
    "journal",
    "overlap",
    "serial",
    "late",
    "gap",
    "missing",
    "conflict",
    "gradual",
    "relapse",
    "normal",
)
type Mode = Literal["deterministic", "learned", "combined"]
router = APIRouter()


class Replay(Frozen):
    capture: Capture
    report: Report
    mode: Mode
    rules: tuple[Hypothesis, ...]
    experimental: tuple[Hypothesis, ...]
    legacy: tuple[tuple[str, str], ...]


def replay(c: Capture, mode: Mode) -> Replay:
    a = measure(c)
    segment(a, c)
    rules = rank(a)
    learned, combined, _ = order(a, rules, FIT)
    selected = {"deterministic": rules, "learned": learned, "combined": combined}[mode]
    return Replay(
        capture=c,
        report=verify(c, selected),
        mode=mode,
        rules=rules,
        experimental=learned,
        legacy=tuple((s, k) for s, k in investigate(c.window)["roots"]),
    )


@lru_cache(maxsize=54)
def render(index: int, mode: Mode) -> bytes:
    return replay(simulate(21, REPLAYS[index]), mode).model_dump_json().encode()


@router.get("/api/engineering/replay/{index}", response_model=Replay)
def read_replay(
    index: Annotated[int, Path(ge=0, lt=len(REPLAYS))], mode: Mode = "deterministic"
) -> Response:
    return Response(
        render(index, mode),
        media_type="application/json",
        headers={"Cache-Control": "no-store", "X-Traceweld-Schema": "replay-1"},
    )
