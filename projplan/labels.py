# Copyright (c) 2023-2024 METTLER TOLEDO
# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Column labels and naming conventions shared by file handlers and the scheduler."""

from __future__ import annotations

from typing import ClassVar


class ConstantsGroup:
    """Base class for groups of string constants (class attributes in UPPER_CASE)."""

    @classmethod
    def all_constant_dict(cls) -> dict[str, str]:
        """Return all constants of the group as ``{NAME: value}``, in definition order."""
        return {
            name: value
            for name, value in vars(cls).items()
            if name.isupper() and not name.startswith("_") and isinstance(value, str)
        }

    @classmethod
    def all_values(cls) -> list[str]:
        """Return the values of all constants of the group, in definition order."""
        return list(cls.all_constant_dict().values())


class ColumnLabelSpecifiers(ConstantsGroup):
    """Suffixes that mark the role of a column, e.g. ``Dev-deadline``."""

    CONSTRAINT_INDICATOR = "constraint"
    DEADLINE_INDICATOR = "deadline"
    EFFORT_INDICATOR = "effort"
    PRIORITY_INDICATOR = "priority"


class TasklistColumnLabels(ConstantsGroup):
    """Fixed columns of every task list."""

    TASK_GROUP_IDX = "Groupindex"
    TASK_NAME = "Name"
    TASK_NUMBER = "Number"


class TaskgroupColumnLabels(ConstantsGroup):
    """Fixed columns of every task group table."""

    GROUP_NAME = "Name"


class SearchRegex(ConstantsGroup):
    """Patterns to tell task groups (``1.1``) from tasks (``1.1.1``) in numbered files."""

    REGEX_TASK_NUMBER: ClassVar[str] = r"\d+\.\d+\.\d+"
    REGEX_TASK_GROUP_NUMBER: ClassVar[str] = r"\d+\.\d+"


def column_name(pool_name: str, indicator: str) -> str:
    """Return the column name for ``indicator`` of the resource pool ``pool_name``.

    The effort column carries the plain pool name, all other columns get the
    indicator as suffix: ``column_name("Dev", "deadline") == "Dev-deadline"``.
    """
    if indicator == ColumnLabelSpecifiers.EFFORT_INDICATOR:
        return pool_name
    return f"{pool_name}-{indicator}"


def split_column_name(column: str) -> tuple[str, str]:
    """Split a column name into ``(pool_name, indicator)``.

    Columns without a known suffix are effort columns. The pool name of a generic
    column (``"deadline"``, as produced by some backends) is the empty string.
    """
    for indicator in (
        ColumnLabelSpecifiers.CONSTRAINT_INDICATOR,
        ColumnLabelSpecifiers.DEADLINE_INDICATOR,
        ColumnLabelSpecifiers.PRIORITY_INDICATOR,
    ):
        if column == indicator:
            return "", indicator
        if column.endswith("-" + indicator):
            return column.removesuffix("-" + indicator), indicator
    return column, ColumnLabelSpecifiers.EFFORT_INDICATOR
