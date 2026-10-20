# Copyright (c) 2023-2024 METTLER TOLEDO
# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Roadmaps and scenarios: schedule tasks on resource pools along a timeline."""

from __future__ import annotations

import datetime as dt
import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap

from projplan.filehandlers import CsvRaw, FileHandler
from projplan.labels import (
    ColumnLabelSpecifiers,
    TaskgroupColumnLabels,
    TasklistColumnLabels,
    column_name,
    split_column_name,
)
from projplan.resources import ResourcePool
from projplan.timehandling import Timeline

logger = logging.getLogger(__name__)

# Work or resources below this threshold are treated as zero to absorb rounding errors.
ROUNDING_ERROR_MIN = 0.01
WEEKEND_FIRST_WEEKDAY = 5  # Saturday


class Roadmap(Timeline):
    """A named list of milestones (task groups) with deadlines, shown as one row in a plot."""

    def __init__(
        self,
        name: str = "unknown-scenario",
        *,
        color: str = "#000000",
        vert_lines: bool = True,
        timeline_start: str | dt.date | pd.Timestamp = "1945-07-01",
        timeline_end: str | dt.date | pd.Timestamp | None = None,
    ) -> None:
        """
        Parameters
        ----------
        name           : Name of the roadmap, defaults to unknown-scenario.
        color          : Plot colour of the milestones.
        vert_lines     : Whether the plot draws a vertical line at every milestone.
        timeline_start : First day of the timeline, defaults to 1945-07-01.
        timeline_end   : Last day of the timeline, defaults to today plus five years.
        """
        super().__init__(timeline_start, timeline_end)
        self.name = name
        self.color = color
        self.vert_lines = vert_lines
        self._taskgroups: pd.DataFrame | None = None

    @property
    def taskgroups(self) -> pd.DataFrame:
        """Milestones: column ``Name`` and a column named like the roadmap with the deadlines."""
        if self._taskgroups is None:
            self._taskgroups = pd.DataFrame(
                {
                    TaskgroupColumnLabels.GROUP_NAME: pd.Series(dtype=object),
                    self.name: pd.Series(dtype=object),
                }
            )
        return self._taskgroups

    @taskgroups.setter
    def taskgroups(self, value: pd.DataFrame) -> None:
        self._taskgroups = value

    @property
    def colordict(self) -> dict[str, str]:
        return {self.name: self.color}


@dataclass
class _BacklogItem:
    """A task that still has work left."""

    index: int  # row label in the task list
    remaining: float


class Scenario(Roadmap):
    """A set of resource pools that work off the tasks of a planning file."""

    def __init__(
        self,
        name: str = "unknown-scenario",
        *,
        planning_file_path: str | None = None,
        planning_file_backend: type[FileHandler] = CsvRaw,
        resource_pools: Sequence[ResourcePool] = (),
        resource_pools_with_tasks: Sequence[str] = (),
        max_resources: float = math.inf,
        color: str = "#000000",
        vert_lines: bool = True,
        timeline_start: str | dt.date | pd.Timestamp = "1945-07-01",
        timeline_end: str | dt.date | pd.Timestamp | None = None,
    ) -> None:
        """
        Parameters
        ----------
        name                      : Name of the scenario, defaults to unknown-scenario.
        planning_file_path        : Path to the planning file (required).
        planning_file_backend     : Reader for the planning file, defaults to ``CsvRaw``.
        resource_pools            : The resource pools of the scenario.
        resource_pools_with_tasks : Names of the pools that work on the tasks of the planning
                                    file. Pools with a ``<name>-deadline`` column in the task list
                                    are added automatically.
        max_resources             : FTEs available in total. The FTEs that the pools do not use
                                    are given to the pools with ``allocate_free_resources``.
        color                     : Plot colour of the milestones.
        vert_lines                : Whether the plot draws a vertical line at every milestone.
        timeline_start            : First day of the timeline, defaults to 1945-07-01.
        timeline_end              : Last day of the timeline, defaults to today plus five years.
        """
        super().__init__(
            name,
            color=color,
            vert_lines=vert_lines,
            timeline_start=timeline_start,
            timeline_end=timeline_end,
        )
        if planning_file_path is None:
            raise ValueError("Please define the parameter planning_file_path.")
        self.planning_file_path = planning_file_path
        self.planning_file_backend = planning_file_backend
        self.resource_pools = list(resource_pools)
        self.max_resources = max_resources
        self._configured_pools_with_tasks = list(resource_pools_with_tasks)
        self._tasklist: pd.DataFrame | None = None
        self._roadmap: pd.DataFrame | None = None

    # -- configuration ---------------------------------------------------------------------

    @property
    def resource_pools_dict(self) -> dict[str, ResourcePool]:
        return {rp.name: rp for rp in self.resource_pools}

    @property
    def colormap(self) -> ListedColormap:
        return ListedColormap(colors=[rp.color for rp in self.resource_pools])

    @property
    def colordict(self) -> dict[str, str]:
        return {rp.name: rp.color for rp in self.resource_pools}

    @property
    def resource_pools_with_tasks(self) -> list[str]:
        """Names of the pools that work on tasks, configured ones first."""
        names = list(self._configured_pools_with_tasks)
        if self._tasklist is not None:
            for column in self._tasklist.columns:
                pool_name, indicator = split_column_name(column)
                if (
                    indicator == ColumnLabelSpecifiers.DEADLINE_INDICATOR
                    and pool_name
                    and pool_name not in names
                ):
                    names.append(pool_name)
        return names

    @property
    def tasklist(self) -> pd.DataFrame:
        if self._tasklist is None:
            raise RuntimeError("The task list is only available after schedule_tasks().")
        return self._tasklist

    @tasklist.setter
    def tasklist(self, value: pd.DataFrame) -> None:
        self._tasklist = value

    @property
    def roadmap(self) -> pd.DataFrame:
        """FTEs per resource pool and day, available after :meth:`schedule_tasks`."""
        if self._roadmap is None:
            raise RuntimeError("The roadmap is only available after schedule_tasks().")
        return self._roadmap

    # -- scheduling ------------------------------------------------------------------------

    def schedule_tasks(self) -> None:
        """Read the planning file and schedule all tasks, filling in their deadlines."""
        self._synchronise_timelines()
        self._read_planning_file()
        self._build_roadmap()
        deadlines = self._schedule_forward()
        self._store_deadlines(deadlines)
        self._set_taskgroup_deadlines()

    def _synchronise_timelines(self) -> None:
        """Make sure the timelines of the scenario and all the resource pools are synchronized."""
        for rp in self.resource_pools:
            rp.timeline_start = self.timeline_start
            rp.timeline_end = self.timeline_end

    def _read_planning_file(self) -> None:
        planning = self.planning_file_backend.read_planning_file(self.planning_file_path)
        self.taskgroups = planning.taskgroups
        self._tasklist = planning.tasklist
        self._rename_generic_columns()

        known = self.resource_pools_dict
        unknown = [name for name in self.resource_pools_with_tasks if name not in known]
        if unknown:
            raise ValueError(
                f"Resource pools with tasks are not defined as resource pools: {unknown}"
            )
        if not self.resource_pools_with_tasks:
            raise ValueError("Please define resource_pools_with_tasks.")
        missing = [
            name for name in self.resource_pools_with_tasks if name not in self.tasklist.columns
        ]
        if missing:
            raise ValueError(
                f"The planning file has no effort column for the resource pools {missing}."
            )

    def _rename_generic_columns(self) -> None:
        """Assign the generic columns of some backends (e.g. GitLab) to the first pool with tasks.

        These backends know neither the resource pools nor their names.
        """
        generic = {
            ColumnLabelSpecifiers.EFFORT_INDICATOR,
            ColumnLabelSpecifiers.CONSTRAINT_INDICATOR,
            ColumnLabelSpecifiers.DEADLINE_INDICATOR,
            ColumnLabelSpecifiers.PRIORITY_INDICATOR,
        }
        if not (generic & (set(self.tasklist.columns) | set(self.taskgroups.columns))):
            return
        if not self._configured_pools_with_tasks:
            raise ValueError(
                "The planning file has generic columns, please define resource_pools_with_tasks."
            )
        pool = self._configured_pools_with_tasks[0]
        renaming = {indicator: column_name(pool, indicator) for indicator in generic}
        self._tasklist = self.tasklist.rename(columns=renaming)
        self.taskgroups = self.taskgroups.rename(columns=renaming)

    def _build_roadmap(self) -> None:
        index = self.timeline
        roadmap = pd.DataFrame(
            {
                rp.name: rp.parameters[ResourcePool.RESOURCES_COLUMN_LABEL].to_numpy()
                for rp in self.resource_pools
            },
            index=index,
        )
        # Fill up the roadmap to max_resources; if at some point too many resources are
        # allocated keep them.
        allocating = [rp.name for rp in self.resource_pools if rp.allocate_free_resources]
        if allocating:
            if not math.isfinite(self.max_resources):
                raise ValueError("allocate_free_resources requires a finite max_resources.")
            free = ((self.max_resources - roadmap.sum(axis=1)) / len(allocating)).clip(lower=0)
            for name in allocating:
                roadmap[name] = roadmap[name] + free
        self._roadmap = roadmap

    def _schedule_forward(self) -> dict[str, dict[int, pd.Timestamp]]:
        """Work off the backlogs day by day, return the finish day of every task and pool."""
        index = self.roadmap.index
        pools = {name: self.resource_pools_dict[name] for name in self.resource_pools_with_tasks}
        is_weekend = np.asarray(index.weekday >= WEEKEND_FIRST_WEEKDAY)  # type: ignore[attr-defined]

        unused = {}
        parallelizability = {}
        efficiency = {}
        backlogs: dict[str, list[_BacklogItem]] = {}
        for name, rp in pools.items():
            parameters = rp.parameters
            unused[name] = np.where(
                is_weekend, 0.0, parameters[ResourcePool.RESOURCES_COLUMN_LABEL].to_numpy()
            )
            parallelizability[name] = parameters[
                ResourcePool.PARALLELIZABILITY_COLUMN_LABEL
            ].to_numpy()
            efficiency[name] = parameters[ResourcePool.EFFICIENCY_COLUMN_LABEL].to_numpy()
            work = self.tasklist[name]
            backlogs[name] = [
                _BacklogItem(cast("int", task_index), float(remaining))
                for task_index, remaining in work[work != 0].items()
            ]

        finished: dict[str, dict[int, pd.Timestamp]] = {name: {} for name in pools}
        day = 0
        # Schedule until the end of the timeline or until all backlogs are empty.
        while day < len(index) and any(backlogs.values()):
            for name, backlog in backlogs.items():
                available = unused[name][day]
                day_efficiency = efficiency[name][day]
                for item in backlog:
                    if available <= 0 or day_efficiency <= 0:
                        break
                    # Work on the task: it gets at most one FTE, its share of the unused
                    # resources, and no more than it needs to finish.
                    spent = min(
                        1.0,
                        available / parallelizability[name][day],
                        item.remaining / day_efficiency,
                    )
                    item.remaining -= day_efficiency * spent
                    available -= spent
                    if item.remaining < ROUNDING_ERROR_MIN:
                        item.remaining = 0.0
                        finished[name][item.index] = index[day]
                    if available < ROUNDING_ERROR_MIN:
                        available = 0.0
                backlogs[name] = [item for item in backlog if item.remaining > 0]
            day += 1

        logger.info("Finished scheduling at date %s", index[min(day, len(index) - 1)])
        for name, backlog in backlogs.items():
            logger.info("%d tasks remaining in backlog for %s", len(backlog), name)
        return finished

    def _store_deadlines(self, deadlines: dict[str, dict[int, pd.Timestamp]]) -> None:
        for name, finished in deadlines.items():
            deadline_column = self.resource_pools_dict[name].name_deadline
            self.tasklist[deadline_column] = pd.Series(
                [finished.get(cast("int", i), "") for i in self.tasklist.index],
                index=self.tasklist.index,
                dtype=object,
            )

    def _set_taskgroup_deadlines(self) -> None:
        """The deadline of a task group is the latest deadline of its tasks.

        A group only gets a deadline if all its tasks with work for the pool are scheduled.
        """
        group_idx = self.tasklist[TasklistColumnLabels.TASK_GROUP_IDX]
        for name in self.resource_pools_with_tasks:
            column = self.resource_pools_dict[name].name_deadline
            deadlines = pd.to_datetime(
                self.tasklist[column].where(self.tasklist[column] != ""), errors="coerce"
            )
            latest = deadlines.groupby(group_idx).max().dropna()
            unfinished = ((self.tasklist[name] != 0) & deadlines.isna()).groupby(group_idx).any()
            self.taskgroups[column] = self.taskgroups.get(column, "")
            self.taskgroups[column] = self.taskgroups[column].astype(object)
            for group_index, deadline in latest.items():
                if not unfinished.get(group_index, False):
                    self.taskgroups.loc[group_index, column] = deadline
