# Copyright (c) 2023-2024 METTLER TOLEDO
# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Reader for the generic numbered planning CSV."""

from __future__ import annotations

import pathlib as pl
import re

import pandas as pd

from projplan.filehandlers.base import FileHandler, PlanningData
from projplan.labels import (
    ColumnLabelSpecifiers,
    SearchRegex,
    TaskgroupColumnLabels,
    TasklistColumnLabels,
    column_name,
    split_column_name,
)

_TEXT_INDICATORS = (
    ColumnLabelSpecifiers.CONSTRAINT_INDICATOR,
    ColumnLabelSpecifiers.DEADLINE_INDICATOR,
)


class CsvRaw(FileHandler):
    """Read a CSV in which task groups (``1.1``) and tasks (``1.1.1``) are numbered.

    The first two columns are the number and the name of the row. Every further column
    belongs to a resource pool ``Pool``: ``Pool`` holds the effort of a task, ``Pool-constraint``
    the number of a task it depends on, and ``Pool-deadline`` a fixed deadline. Missing columns
    of a pool are added.
    """

    NUM_FIXED_COLUMNS = 2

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
        # Read everything as text: group numbers like "1.1" must not become floats.
        rawcsv = pd.read_csv(path, dtype=str, skipinitialspace=True, skip_blank_lines=True)
        rawcsv.columns = [str(column).strip() for column in rawcsv.columns]
        if len(rawcsv.columns) <= CsvRaw.NUM_FIXED_COLUMNS:
            raise ValueError(f"Planning file {str(path)!r} has no resource pool columns.")
        rawcsv = rawcsv.apply(lambda column: column.str.strip())

        # Ensure that effort, constraint and deadline column are present for every pool.
        for column in list(rawcsv.columns[CsvRaw.NUM_FIXED_COLUMNS :]):
            pool_name, _ = split_column_name(column)
            for indicator in (
                ColumnLabelSpecifiers.EFFORT_INDICATOR,
                *_TEXT_INDICATORS,
            ):
                complementary = column_name(pool_name, indicator)
                if complementary not in rawcsv.columns:
                    rawcsv[complementary] = pd.NA

        pool_columns = list(rawcsv.columns[CsvRaw.NUM_FIXED_COLUMNS :])
        for column in pool_columns:
            if split_column_name(column)[1] in _TEXT_INDICATORS:
                rawcsv[column] = rawcsv[column].fillna("")
            else:
                rawcsv[column] = pd.to_numeric(rawcsv[column], errors="raise").fillna(0.0)

        group_rows: list[dict[str, str]] = []
        task_rows: list[dict[str, object]] = []
        for line, row in enumerate(rawcsv.itertuples(index=False), start=2):
            number, name = str(row[0]), str(row[1])
            if re.fullmatch(SearchRegex.REGEX_TASK_GROUP_NUMBER, number):
                group_rows.append({TaskgroupColumnLabels.GROUP_NAME: name})
            elif re.fullmatch(SearchRegex.REGEX_TASK_NUMBER, number):
                if not group_rows:
                    raise ValueError(
                        f"Line {line} of {str(path)!r}: task {number} precedes the first group."
                    )
                task_rows.append(
                    {
                        TasklistColumnLabels.TASK_GROUP_IDX: len(group_rows) - 1,
                        TasklistColumnLabels.TASK_NAME: name,
                        TasklistColumnLabels.TASK_NUMBER: number,
                        **dict(zip(pool_columns, row[CsvRaw.NUM_FIXED_COLUMNS :], strict=True)),
                    }
                )

        taskgroups = pd.DataFrame(group_rows, columns=[TaskgroupColumnLabels.GROUP_NAME])
        tasklist = pd.DataFrame(
            task_rows, columns=[*TasklistColumnLabels.all_values(), *pool_columns]
        )
        for column in pool_columns:
            if split_column_name(column)[1] == ColumnLabelSpecifiers.DEADLINE_INDICATOR:
                taskgroups[column] = ""
        return PlanningData(taskgroups, tasklist)
