# Copyright (c) 2023-2024 METTLER TOLEDO
# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Date conversion and the daily timeline shared by scenarios and resource pools."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pandas as pd

DEFAULT_TIMELINE_START = "1945-07-01"
DATE_FORMAT = "%Y-%m-%d"


class DateHandler:
    """Store a date with day resolution and convert it between common types."""

    def __init__(self, date: str | dt.date | pd.Timestamp) -> None:
        self._date = self._convert_to_store_value(date)

    @staticmethod
    def _convert_to_store_value(value: Any) -> str:
        if isinstance(value, str):
            # Normalise and validate, e.g. ``2024-1-5`` -> ``2024-01-05``.
            return pd.Timestamp(value).strftime(DATE_FORMAT)
        if isinstance(value, dt.date):  # also covers datetime and pd.Timestamp
            return value.strftime(DATE_FORMAT)
        raise TypeError(f"Cannot convert {type(value).__name__} to a date.")

    def __str__(self) -> str:
        return self._date

    def __repr__(self) -> str:
        return f"DateHandler({self._date!r})"

    @property
    def as_str(self) -> str:
        return self._date

    @property
    def as_datetime(self) -> dt.datetime:
        return dt.datetime.strptime(self._date, DATE_FORMAT)

    @property
    def as_timestamp(self) -> pd.Timestamp:
        return pd.Timestamp(self._date)


def default_timeline_end() -> pd.Timestamp:
    """Return the default end of a timeline: today plus five years."""
    return pd.Timestamp.today().normalize() + pd.DateOffset(years=5)


class Timeline:
    """A daily timeline between two dates."""

    def __init__(
        self,
        timeline_start: str | dt.date | pd.Timestamp = DEFAULT_TIMELINE_START,
        timeline_end: str | dt.date | pd.Timestamp | None = None,
    ) -> None:
        """
        Parameters
        ----------
        timeline_start : First day of the timeline, defaults to 1945-07-01.
        timeline_end   : Last day of the timeline, defaults to today plus five years.
        """
        self.timeline_start = timeline_start
        self.timeline_end = default_timeline_end() if timeline_end is None else timeline_end

    @property
    def timeline(self) -> pd.DatetimeIndex:
        """All days from ``timeline_start`` to ``timeline_end`` (inclusive)."""
        start = self._timeline_start.as_timestamp
        end = self._timeline_end.as_timestamp
        if end < start:
            raise ValueError(
                f"timeline_end {end:%Y-%m-%d} is before timeline_start {start:%Y-%m-%d}."
            )
        return pd.date_range(
            start=start,
            end=end,
            freq="D",
            unit="s",
        )

    @property
    def timeline_start(self) -> str:
        return self._timeline_start.as_str

    @timeline_start.setter
    def timeline_start(self, value: str | dt.date | pd.Timestamp) -> None:
        self._timeline_start = DateHandler(value)

    @property
    def timeline_end(self) -> str:
        return self._timeline_end.as_str

    @timeline_end.setter
    def timeline_end(self, value: str | dt.date | pd.Timestamp) -> None:
        self._timeline_end = DateHandler(value)
