"""Bounded, duplicate-key rejecting JSON. Never echo source values."""

import json
import math
import os
import tempfile
from decimal import Decimal
from pathlib import Path
from typing import NoReturn

from traceweld.research.contracts import Row, encode

INPUT = 1 << 20
OUTPUT = 4 << 20
DEPTH = 24


class Invalid(ValueError):
    pass


def require(ok: object, reason: str = "invalid evidence") -> None:
    if not ok:
        raise Invalid(reason)


def read(path: Path, limit: int = INPUT) -> bytes:
    require(path.is_file() and path.stat().st_size <= limit, "file missing or over budget")
    with path.open("rb") as src:
        data = src.read(limit + 1)
    require(len(data) <= limit, "file over budget")
    return data


def unique(items: list[tuple[str, object]]) -> Row:
    obj = dict(items)
    require(len(obj) == len(items), "duplicate JSON key")
    return obj


def invalid_number(_: str) -> NoReturn:
    raise Invalid("invalid number")


class RoundedInteger(float):
    """Decimal fraction that became an integer in binary64. Never a valid native clock."""


def finite(value: str) -> float:
    v = float(value)
    require(math.isfinite(v))
    if v.is_integer() and Decimal(value) != v:
        return RoundedInteger(v)
    return v


def parse(raw: bytes, limit: int = INPUT) -> Row:
    require(len(raw) <= limit, "byte budget exceeded")
    depth = 0
    escaped = quoted = False
    for b in raw:
        if escaped:
            escaped = False
        elif quoted and b == 92:
            escaped = True
        elif b == 34:
            quoted = not quoted
        elif not quoted:
            if b in (91, 123):
                depth += 1
                require(depth <= DEPTH, "nesting budget exceeded")
            elif b in (93, 125):
                depth -= 1
                require(depth >= 0)
    try:
        obj = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=unique,
            parse_constant=invalid_number,
            parse_float=finite,
        )
    except Invalid:
        raise
    except ValueError:
        raise Invalid("invalid UTF-8 JSON") from None
    require(isinstance(obj, dict))
    return obj


def bounded(obj: object, limit: int = OUTPUT) -> bytes:
    raw = encode(obj)
    require(len(raw) <= limit, "output budget exceeded")
    return raw


def publish(path: Path, data: bytes) -> None:
    """Same-filesystem link provides atomic publication with no clobber."""
    require(len(data) <= OUTPUT, "output budget exceeded")
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, path)
