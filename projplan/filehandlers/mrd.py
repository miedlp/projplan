# Copyright (c) 2023-2024 METTLER TOLEDO
# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Reader for requirement lists (market requirements documents, MRD) in CSV form."""

from __future__ import annotations

import pathlib as pl
import re

import pandas as pd

from projplan.filehandlers.base import FileHandler, PlanningData
from projplan.labels import (
    ColumnLabelSpecifiers,
    TaskgroupColumnLabels,
    TasklistColumnLabels,
    column_name,
)

NAME_COLUMN = "REQ"
PRIORITY_COLUMN = "Priority"
EFFORT_COLUMN_SUFFIX = "-Effort"
IGNORED_COLUMNS = ("Project", "Deadline Q", "Deadline Y")


class MrdCsv(FileHandler):
    """Read a requirement list, one requirement per row.

    Columns:

    * ``REQ``        : name of the requirement,
    * ``Priority``   : number, rows with the same priority form a task group named ``Priority <n>``
      (ascending),
    * ``<Pool>-Effort`` : effort in work days for the resource pool ``<Pool>``, any number of
      these columns,
    * ``Project``, ``Deadline Q``, ``Deadline Y`` : informational, not used for scheduling.

    Empty efforts count as zero.
    """

    @staticmethod
    def data_file_ending() -> str:
        return ".csv"

    @staticmethod
    def read_planning_file(filepath: str | pl.Path) -> PlanningData:
        """
        Parameters
        ----------
        filepath: Path to the MRD csv file

        Return
        ------
        A named tuple of two dataframes: (taskgroups, tasklist)
        """
        path = FileHandler.check_file(filepath)
        mrd = pd.read_csv(path, skipinitialspace=True, skip_blank_lines=True)
        mrd.columns = [str(column).strip() for column in mrd.columns]
        for required in (NAME_COLUMN, PRIORITY_COLUMN):
            if required not in mrd.columns:
                raise ValueError(f"MRD file {str(path)!r} lacks the column {required!r}.")
        effort_columns = {
            column: re.sub(f"{re.escape(EFFORT_COLUMN_SUFFIX)}$", "", column)
            for column in mrd.columns
            if column.endswith(EFFORT_COLUMN_SUFFIX)
        }
        if not effort_columns:
            raise ValueError(
                f"MRD file {str(path)!r} has no '<Pool>{EFFORT_COLUMN_SUFFIX}' column."
            )

        mrd[PRIORITY_COLUMN] = (
            pd.to_numeric(mrd[PRIORITY_COLUMN], errors="raise").fillna(0).astype(int)
        )
        for column in effort_columns:
            mrd[column] = pd.to_numeric(mrd[column], errors="raise").fillna(0.0)

        priorities = sorted(mrd[PRIORITY_COLUMN].unique())
        group_index = {int(priority): idx for idx, priority in enumerate(priorities)}
        taskgroups = pd.DataFrame(
            {TaskgroupColumnLabels.GROUP_NAME: [f"Priority {priority}" for priority in priorities]}
        )

        counter: dict[int, int] = {}
        rows = []
        for _, row in mrd.iterrows():
            priority = int(row[PRIORITY_COLUMN])
            counter[priority] = counter.get(priority, 0) + 1
            task = {
                TasklistColumnLabels.TASK_GROUP_IDX: group_index[priority],
                TasklistColumnLabels.TASK_NAME: row[NAME_COLUMN],
                TasklistColumnLabels.TASK_NUMBER: f"{priority}.{counter[priority]}",
            }
            for effort_column, pool_name in effort_columns.items():
                task[column_name(pool_name, ColumnLabelSpecifiers.EFFORT_INDICATOR)] = row[
                    effort_column
                ]
                task[column_name(pool_name, ColumnLabelSpecifiers.CONSTRAINT_INDICATOR)] = ""
                task[column_name(pool_name, ColumnLabelSpecifiers.DEADLINE_INDICATOR)] = ""
            rows.append(task)
        tasklist = pd.DataFrame(rows)
        tasklist = tasklist.sort_values(
            by=TasklistColumnLabels.TASK_GROUP_IDX, kind="stable"
        ).reset_index(drop=True)
        for pool_name in effort_columns.values():
            taskgroups[column_name(pool_name, ColumnLabelSpecifiers.DEADLINE_INDICATOR)] = ""
        return PlanningData(taskgroups, tasklist)
