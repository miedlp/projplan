# Copyright (c) 2023-2024 METTLER TOLEDO
# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Reader for the CSV export of GitLab issues."""

from __future__ import annotations

import pathlib as pl
import re

import pandas as pd

from projplan.filehandlers.base import FileHandler, PlanningData
from projplan.labels import ColumnLabelSpecifiers, TaskgroupColumnLabels, TasklistColumnLabels

SECONDS_PER_WORKDAY = 8 * 3600
PRIORITY_LABELS = (("priority::high", 3), ("priority::medium", 2), ("priority::low", 1))
REQUIRED_COLUMNS = ("Milestone", "Labels", "Title", "Issue ID", "Time Estimate")


def _natural_key(text: str) -> list[tuple[int, int | str]]:
    """Sort key that orders ``v2.0.0`` before ``v10.0.0``."""
    return [(0, int(part)) if part.isdigit() else (1, part) for part in re.split(r"(\d+)", text)]


class GitlabCsv(FileHandler):
    """Read issues exported from GitLab.

    Milestones become task groups, ordered by version number. Issues without a milestone
    go to the milestone ``undetermined``, which is always the last group. The time estimate
    (seconds) is converted to work days of eight hours and the ``priority::*`` labels to a
    priority from 1 (low) to 3 (high); issues without such a label get priority 0.
    """

    MILESTONE_UNDETERMINED = "undetermined"

    @staticmethod
    def data_file_ending() -> str:
        return ".csv"

    @staticmethod
    def read_planning_file(filepath: str | pl.Path) -> PlanningData:
        """
        Parameters
        ----------
        filepath: Path to the planning csv file

        Return
        ------
        A named tuple of two dataframes: (taskgroups, tasklist)
        """
        path = FileHandler.check_file(filepath)
        rawcsv = pd.read_csv(path, skip_blank_lines=True)
        missing = [column for column in REQUIRED_COLUMNS if column not in rawcsv.columns]
        if missing:
            raise ValueError(f"GitLab export {str(path)!r} lacks the columns {missing}.")

        undetermined = GitlabCsv.MILESTONE_UNDETERMINED
        milestones = sorted(
            {m for m in rawcsv["Milestone"].dropna() if m != undetermined}, key=_natural_key
        )
        group_names = [*milestones, undetermined]
        group_index = {name: idx for idx, name in enumerate(group_names)}
        taskgroups = pd.DataFrame(
            {
                TaskgroupColumnLabels.GROUP_NAME: group_names,
                ColumnLabelSpecifiers.DEADLINE_INDICATOR: [""] * len(group_names),
            }
        )

        rows = []
        for _, row in rawcsv.iterrows():
            labels = row["Labels"] if isinstance(row["Labels"], str) else ""
            priority = next((value for label, value in PRIORITY_LABELS if label in labels), 0)
            rows.append(
                {
                    TasklistColumnLabels.TASK_GROUP_IDX: group_index.get(
                        row["Milestone"], group_index[undetermined]
                    ),
                    TasklistColumnLabels.TASK_NAME: row["Title"],
                    TasklistColumnLabels.TASK_NUMBER: row["Issue ID"],
                    ColumnLabelSpecifiers.EFFORT_INDICATOR: (
                        0.0
                        if pd.isna(row["Time Estimate"])
                        else row["Time Estimate"] / SECONDS_PER_WORKDAY
                    ),
                    ColumnLabelSpecifiers.PRIORITY_INDICATOR: priority,
                    ColumnLabelSpecifiers.CONSTRAINT_INDICATOR: "",
                }
            )
        columns = [
            *TasklistColumnLabels.all_values(),
            ColumnLabelSpecifiers.EFFORT_INDICATOR,
            ColumnLabelSpecifiers.PRIORITY_INDICATOR,
            ColumnLabelSpecifiers.CONSTRAINT_INDICATOR,
        ]
        tasklist = pd.DataFrame(rows, columns=columns)
        tasklist = tasklist.sort_values(
            by=[TasklistColumnLabels.TASK_GROUP_IDX, ColumnLabelSpecifiers.PRIORITY_INDICATOR],
            ascending=[True, False],
            kind="stable",
        ).reset_index(drop=True)
        return PlanningData(taskgroups, tasklist)
