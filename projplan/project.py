# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Describe resource pools as plain data: validation, JSON import/export, scenario building.

This is the GUI-free part of the graphical front end, so it can be tested and reused.
"""

from __future__ import annotations

import json
import math
import pathlib as pl
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from projplan.filehandlers import CsvRaw, FileHandler, GitlabCsv, MrdCsv
from projplan.resources import ResourcePool
from projplan.scenario import Scenario

POOLS_FILE_VERSION = 1
MAX_POOLS_FILE_BYTES = 1_000_000
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")

BACKENDS: dict[str, type[FileHandler]] = {
    "Numbered CSV": CsvRaw,
    "GitLab issue export": GitlabCsv,
    "Requirement list (MRD)": MrdCsv,
}

_SPAN_KEYS = {"start", "end", "efficiency", "resources", "parallelizability"}
_POOL_KEYS = {
    "name",
    "color",
    "resources",
    "efficiency",
    "parallelizability",
    "has_tasks",
    "allocate_free_resources",
    "spans",
}


def _number(value: Any, what: str, *, minimum: float = 0.0, exclusive: bool = False) -> float:
    """Return ``value`` as finite float that is at least (or above) ``minimum``."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{what} must be a number, not {value!r}.")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{what} must be finite.")
    if number < minimum or (exclusive and number == minimum):
        relation = "larger than" if exclusive else "at least"
        raise ValueError(f"{what} must be {relation} {minimum:g}.")
    return number


def _date(value: Any, what: str) -> str | None:
    """Return ``value`` (``None`` or a date string) normalised to ``YYYY-MM-DD``."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str):
        raise ValueError(f"{what} must be a date string like 2024-01-31 or empty.")
    try:
        return pd.Timestamp(value.strip()).strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        raise ValueError(f"{what} is not a valid date: {value!r}.") from None


def _boolean(value: Any, what: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{what} must be true or false.")
    return value


def _check_keys(data: Mapping[str, Any], allowed: set[str], what: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValueError(f"Unknown entries in {what}: {', '.join(map(repr, unknown))}.")


@dataclass
class PoolSpan:
    """FTEs, efficiency and parallelizability between two dates (``None``: open)."""

    start: str | None = None
    end: str | None = None
    efficiency: float = 1.0
    resources: float = 0.0
    parallelizability: float = 1.0

    def __post_init__(self) -> None:
        self.start = _date(self.start, "Start of a span")
        self.end = _date(self.end, "End of a span")
        if self.start and self.end and pd.Timestamp(self.start) > pd.Timestamp(self.end):
            raise ValueError(f"A span ends ({self.end}) before it starts ({self.start}).")
        self.efficiency = _number(self.efficiency, "Efficiency")
        self.resources = _number(self.resources, "FTEs")
        self.parallelizability = _number(
            self.parallelizability, "Parallelizability", exclusive=True
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PoolSpan:
        if not isinstance(data, Mapping):
            raise ValueError("Every span must be an object.")
        _check_keys(data, _SPAN_KEYS, "a span")
        return cls(**data)

    def to_dict(self) -> dict[str, Any]:
        return {
            "start": self.start,
            "end": self.end,
            "efficiency": self.efficiency,
            "resources": self.resources,
            "parallelizability": self.parallelizability,
        }


@dataclass
class PoolSpec:
    """One row of the pool table.

    ``resources``, ``efficiency`` and ``parallelizability`` are the constant values; if
    ``spans`` is not empty they are replaced by the spans.
    """

    name: str
    color: str = "#000000"
    resources: float = 0.0
    efficiency: float = 1.0
    parallelizability: float = 1.0
    has_tasks: bool = False
    allocate_free_resources: bool = False
    spans: list[PoolSpan] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("A pool needs a name.")
        self.name = self.name.strip()
        if not isinstance(self.color, str) or not _COLOR.fullmatch(self.color):
            raise ValueError(f"Colour of {self.name!r} must look like #1a2b3c.")
        self.resources = _number(self.resources, "FTEs")
        self.efficiency = _number(self.efficiency, "Efficiency")
        self.parallelizability = _number(
            self.parallelizability, "Parallelizability", exclusive=True
        )
        self.has_tasks = _boolean(self.has_tasks, "has_tasks")
        self.allocate_free_resources = _boolean(
            self.allocate_free_resources, "allocate_free_resources"
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PoolSpec:
        if not isinstance(data, Mapping):
            raise ValueError("Every pool must be an object.")
        _check_keys(data, _POOL_KEYS, f"pool {data.get('name')!r}")
        if "name" not in data:
            raise ValueError("A pool needs a name.")
        spans = data.get("spans", [])
        if not isinstance(spans, list):
            raise ValueError("spans must be a list.")
        values = {key: value for key, value in data.items() if key != "spans"}
        return cls(**values, spans=[PoolSpan.from_dict(span) for span in spans])

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "color": self.color,
            "resources": self.resources,
            "efficiency": self.efficiency,
            "parallelizability": self.parallelizability,
            "has_tasks": self.has_tasks,
            "allocate_free_resources": self.allocate_free_resources,
            "spans": [span.to_dict() for span in self.spans],
        }

    def to_pool(
        self,
        timeline_start: str | pd.Timestamp,
        timeline_end: str | pd.Timestamp,
    ) -> ResourcePool:
        """Create the resource pool this row describes."""
        init_params: float | list[tuple[str | None, str | None, float, float, float]]
        if self.spans:
            init_params = [
                (s.start, s.end, s.efficiency, s.resources, s.parallelizability) for s in self.spans
            ]
        else:
            init_params = self.resources
        return ResourcePool(
            self.name,
            init_params=init_params,
            default_efficiency=self.efficiency,
            default_parallelizability=self.parallelizability,
            allocate_free_resources=self.allocate_free_resources,
            color=self.color,
            timeline_start=timeline_start,
            timeline_end=timeline_end,
        )


def check_pools(pools: Sequence[PoolSpec]) -> None:
    """Raise a ``ValueError`` if the pool names are not unique."""
    seen: set[str] = set()
    for pool in pools:
        if pool.name.casefold() in seen:
            raise ValueError(f"The pool name {pool.name!r} is used more than once.")
        seen.add(pool.name.casefold())


def pools_to_json(pools: Iterable[PoolSpec]) -> str:
    """Serialise the pool table."""
    pools = list(pools)
    check_pools(pools)
    document = {"version": POOLS_FILE_VERSION, "pools": [pool.to_dict() for pool in pools]}
    return json.dumps(document, indent=2) + "\n"


def pools_from_json(text: str) -> list[PoolSpec]:
    """Parse and validate a pool table; raises ``ValueError`` with a readable message."""
    try:
        document = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"Not a valid JSON file: {error}") from None
    if not isinstance(document, dict):
        raise ValueError("The file must contain a JSON object.")
    _check_keys(document, {"version", "pools"}, "the file")
    if document.get("version") != POOLS_FILE_VERSION:
        raise ValueError(
            f"Unsupported file version {document.get('version')!r}, expected {POOLS_FILE_VERSION}."
        )
    entries = document.get("pools")
    if not isinstance(entries, list):
        raise ValueError("'pools' must be a list.")
    pools = [PoolSpec.from_dict(entry) for entry in entries]
    check_pools(pools)
    return pools


def save_pools(pools: Iterable[PoolSpec], path: str | pl.Path) -> None:
    pl.Path(path).write_text(pools_to_json(pools), encoding="utf-8")


def load_pools(path: str | pl.Path) -> list[PoolSpec]:
    file = pl.Path(path)
    if file.stat().st_size > MAX_POOLS_FILE_BYTES:
        raise ValueError(f"{file.name} is too large to be a pool table.")
    return pools_from_json(file.read_text(encoding="utf-8"))


def build_scenario(
    planning_file: str | pl.Path,
    backend: str,
    pools: Sequence[PoolSpec],
    *,
    timeline_start: str,
    timeline_end: str,
    max_resources: float | None = None,
    name: str = "Scenario",
) -> Scenario:
    """Create a scenario from form values; raises ``ValueError`` for invalid input."""
    if backend not in BACKENDS:
        raise ValueError(f"Unknown file format {backend!r}.")
    if not str(planning_file).strip():
        raise ValueError("Please choose a planning file.")
    if not pools:
        raise ValueError("Please define at least one resource pool.")
    check_pools(pools)
    with_tasks = [pool.name for pool in pools if pool.has_tasks]
    if not with_tasks:
        raise ValueError("At least one pool must be marked as 'has tasks'.")
    start = _date(timeline_start, "Timeline start")
    end = _date(timeline_end, "Timeline end")
    if start is None or end is None:
        raise ValueError("Please enter a start and an end date for the timeline.")
    if pd.Timestamp(end) < pd.Timestamp(start):
        raise ValueError("The timeline ends before it starts.")
    if max_resources is not None:
        max_resources = _number(max_resources, "Max. FTEs", exclusive=True)
    return Scenario(
        name.strip() or "Scenario",
        planning_file_path=str(planning_file),
        planning_file_backend=BACKENDS[backend],
        resource_pools=[pool.to_pool(start, end) for pool in pools],
        resource_pools_with_tasks=with_tasks,
        max_resources=math.inf if max_resources is None else max_resources,
        timeline_start=start,
        timeline_end=end,
    )
