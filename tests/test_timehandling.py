# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

import datetime as dt

import pandas as pd
import pytest

from projplan.timehandling import DateHandler, Timeline


@pytest.mark.parametrize(
    "value",
    [
        "2024-03-05",
        "2024-3-5",
        dt.datetime(2024, 3, 5, 13),
        dt.date(2024, 3, 5),
        pd.Timestamp("2024-03-05"),
    ],
)
def test_date_handler_accepts_common_types(value):
    handler = DateHandler(value)
    assert handler.as_str == str(handler) == "2024-03-05"
    assert handler.as_datetime == dt.datetime(2024, 3, 5)
    assert handler.as_timestamp == pd.Timestamp("2024-03-05")


def test_date_handler_rejects_other_types():
    with pytest.raises(TypeError):
        DateHandler(20240305)  # type: ignore[arg-type]


def test_timeline_is_inclusive_and_daily():
    timeline = Timeline("2024-01-30", "2024-02-02").timeline
    assert [d.strftime("%m-%d") for d in timeline] == ["01-30", "01-31", "02-01", "02-02"]


def test_timeline_defaults():
    timeline = Timeline()
    assert timeline.timeline_start == "1945-07-01"
    assert pd.Timestamp(timeline.timeline_end).year >= pd.Timestamp.today().year + 5


def test_timeline_setters_and_order_check():
    timeline = Timeline("2024-01-01", "2024-01-31")
    timeline.timeline_end = dt.date(2023, 1, 1)
    with pytest.raises(ValueError, match="before"):
        _ = timeline.timeline
