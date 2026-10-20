# Copyright (c) 2023-2024 METTLER TOLEDO
# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Common interface of all planning file readers."""

from __future__ import annotations

import pathlib as pl
from abc import ABC, abstractmethod
from typing import NamedTuple

import pandas as pd


class PlanningData(NamedTuple):
    """Result of reading a planning file.

    taskgroups : One row per task group (milestone), indexed by group index.
    tasklist   : One row per task, ``Groupindex`` refers to the index of ``taskgroups``.
    """

    taskgroups: pd.DataFrame
    tasklist: pd.DataFrame


class FileHandler(ABC):
    """A backend that knows how to read one planning file format."""

    @staticmethod
    @abstractmethod
    def data_file_ending() -> str:
        """File extension of the planning files, including the dot."""

    @staticmethod
    @abstractmethod
    def read_planning_file(filepath: str | pl.Path) -> PlanningData:
        """Read ``filepath`` and return the task groups and the task list."""

    @staticmethod
    def check_file(filepath: str | pl.Path) -> pl.Path:
        """Return ``filepath`` as a Path, raise if it is not an existing file."""
        path = pl.Path(filepath)
        if not path.is_file():
            raise FileNotFoundError(f"Planning file {str(path)!r} does not exist.")
        return path
