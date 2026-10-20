# Copyright (c) 2023-2024 METTLER TOLEDO
# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Resource pools: who can work on which tasks, how much, and how efficiently."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from numbers import Real
from typing import TypeAlias

import numpy as np
import pandas as pd

from projplan.labels import ColumnLabelSpecifiers, column_name
from projplan.timehandling import DateHandler, Timeline

DateLike: TypeAlias = str | dt.date | pd.Timestamp | None
# (start, end, efficiency, resources, parallelizability)
ParameterSpan: TypeAlias = tuple[DateLike, DateLike, float, float, float]


class Constraint:
    """A value that applies between ``start`` and ``end`` (inclusive).

    A missing (``None``) start or end means the span is open on that side.
    """

    def __init__(self, start: DateLike, end: DateLike, value: float) -> None:
        self.start = start
        self.end = end
        self.value = value

    @staticmethod
    def infinite_start() -> dt.datetime:
        return dt.datetime(year=1, month=1, day=1)

    @staticmethod
    def infinite_end() -> dt.datetime:
        return dt.datetime(year=9999, month=12, day=31)

    @staticmethod
    def _to_datetime(value: DateLike) -> dt.datetime | None:
        if value is None:
            return None
        if isinstance(value, dt.datetime):  # includes pd.Timestamp
            return value
        if isinstance(value, dt.date):
            return dt.datetime.combine(value, dt.time())
        if isinstance(value, str):
            return DateHandler(value).as_datetime
        raise TypeError(f"Cannot convert {type(value).__name__} to a date.")

    @property
    def start(self) -> dt.datetime:
        return self._start if self._start is not None else Constraint.infinite_start()

    @start.setter
    def start(self, value: DateLike) -> None:
        self._start = self._to_datetime(value)

    @property
    def end(self) -> dt.datetime:
        return self._end if self._end is not None else Constraint.infinite_end()

    @end.setter
    def end(self, value: DateLike) -> None:
        self._end = self._to_datetime(value)


class ResourcePool(Timeline):
    """Resources that work on a specific set of tasks.

    A resource pool can be something generic like customer support, or a specific
    project. For every day of the timeline it knows

    * ``resources``         : how many FTEs are available,
    * ``efficiency``        : how much work one FTE-day gets done,
    * ``parallelizability`` : among how many tasks the resources are spread
      at most (a task never gets more than one FTE per day).
    """

    RESOURCES_COLUMN_LABEL = "resources"
    EFFICIENCY_COLUMN_LABEL = "efficiency"
    PARALLELIZABILITY_COLUMN_LABEL = "parallelizability"
    _PARAMETER_COLUMNS = (
        EFFICIENCY_COLUMN_LABEL,
        RESOURCES_COLUMN_LABEL,
        PARALLELIZABILITY_COLUMN_LABEL,
    )

    def __init__(
        self,
        name: str = "General",
        *,
        label: str | None = None,
        init_params: float | Sequence[ParameterSpan] | None = None,
        default_efficiency: float = 1.0,
        default_resources: float = 0.0,
        default_parallelizability: float = 1.0,
        allocate_free_resources: bool = False,
        yield_unused_resources: bool = False,
        color: str = "#000000",
        timeline_start: str | dt.date | pd.Timestamp = "1945-07-01",
        timeline_end: str | dt.date | pd.Timestamp | None = None,
    ) -> None:
        """
        Parameters
        ----------
        name                      : Name of the resource pool, defaults to "General".
        label                     : Name shown in plot legends, defaults to ``name``.
        init_params               : Constant number of FTEs, or a list of
                                    ``(start, end, efficiency, resources, parallelizability)``
                                    tuples. Days not covered by any tuple take the value of the
                                    closest covered day. ``None`` uses the defaults everywhere.
        default_efficiency        : Efficiency where nothing else is defined, defaults to 1.
        default_resources         : FTEs where nothing else is defined, defaults to 0.
        default_parallelizability : Parallelizability where nothing else is defined, defaults to 1.
                                    Must be larger than 0.
        allocate_free_resources   : True if the pool may take over FTEs of its scenario that no
                                    other pool uses (see ``Scenario.max_resources``).
        yield_unused_resources    : True if the pool gives up FTEs it cannot use. Reserved,
                                    currently has no effect.
        color                     : Plot colour of the pool.
        timeline_start            : First day of the timeline, defaults to 1945-07-01.
        timeline_end              : Last day of the timeline, defaults to today plus five years.
        """
        super().__init__(timeline_start, timeline_end)
        if default_parallelizability <= 0:
            raise ValueError("default_parallelizability must be larger than 0.")
        self.name = name
        self.label = label if label is not None else name
        self.allocate_free_resources = allocate_free_resources
        self.yield_unused_resources = yield_unused_resources
        self.color = color
        self._init_params = init_params
        self._defaults = {
            self.EFFICIENCY_COLUMN_LABEL: default_efficiency,
            self.RESOURCES_COLUMN_LABEL: default_resources,
            self.PARALLELIZABILITY_COLUMN_LABEL: default_parallelizability,
        }
        self._parameters: pd.DataFrame | None = None
        self._parameters_key: tuple[str, str] | None = None

    def __str__(self) -> str:
        return self.name

    def __repr__(self) -> str:
        return f"ResourcePool({self.name!r})"

    @property
    def name_constraint(self) -> str:
        return column_name(self.name, ColumnLabelSpecifiers.CONSTRAINT_INDICATOR)

    @property
    def name_priority(self) -> str:
        return column_name(self.name, ColumnLabelSpecifiers.PRIORITY_INDICATOR)

    @property
    def name_deadline(self) -> str:
        return column_name(self.name, ColumnLabelSpecifiers.DEADLINE_INDICATOR)

    @property
    def parameters(self) -> pd.DataFrame:
        """Efficiency, resources and parallelizability for every day of the timeline."""
        key = (self.timeline_start, self.timeline_end)
        if self._parameters is None or self._parameters_key != key:
            self._parameters = self._build_parameters()
            self._parameters_key = key
        return self._parameters

    def _build_parameters(self) -> pd.DataFrame:
        timeline = self.timeline
        parameters = pd.DataFrame(
            {column: np.full(timeline.shape, np.nan) for column in self._PARAMETER_COLUMNS},
            index=timeline,
        )
        constraints: dict[str, list[Constraint]] = {col: [] for col in self._PARAMETER_COLUMNS}
        init_params = self._init_params
        if isinstance(init_params, Real) and not isinstance(init_params, bool):
            constraints[self.EFFICIENCY_COLUMN_LABEL].append(
                Constraint(None, None, self._defaults[self.EFFICIENCY_COLUMN_LABEL])
            )
            constraints[self.RESOURCES_COLUMN_LABEL].append(
                Constraint(None, None, float(init_params))
            )
            constraints[self.PARALLELIZABILITY_COLUMN_LABEL].append(
                Constraint(None, None, self._defaults[self.PARALLELIZABILITY_COLUMN_LABEL])
            )
        elif isinstance(init_params, Sequence) and not isinstance(init_params, str):
            for start, end, efficiency, resources, parallelizability in init_params:
                constraints[self.EFFICIENCY_COLUMN_LABEL].append(Constraint(start, end, efficiency))
                constraints[self.RESOURCES_COLUMN_LABEL].append(Constraint(start, end, resources))
                constraints[self.PARALLELIZABILITY_COLUMN_LABEL].append(
                    Constraint(start, end, parallelizability)
                )
        elif init_params is not None:
            raise TypeError("init_params must be a number or a sequence of 5-tuples.")
        for column, column_constraints in constraints.items():
            for constraint in column_constraints:
                in_span = (parameters.index >= constraint.start) & (
                    parameters.index <= constraint.end
                )
                parameters.loc[in_span, column] = constraint.value
            parameters[column] = parameters[column].ffill().bfill().fillna(self._defaults[column])
        if (parameters[self.PARALLELIZABILITY_COLUMN_LABEL] <= 0).any():
            raise ValueError(
                f"Parallelizability of resource pool {self.name!r} must be larger than 0."
            )
        return parameters
