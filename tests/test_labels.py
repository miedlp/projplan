# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

import pytest

from projplan import (
    ColumnLabelSpecifiers,
    TaskgroupColumnLabels,
    TasklistColumnLabels,
    column_name,
    split_column_name,
)


def test_constants_keep_definition_order():
    assert TasklistColumnLabels.all_values() == ["Groupindex", "Name", "Number"]
    assert TaskgroupColumnLabels.all_constant_dict() == {"GROUP_NAME": "Name"}
    assert "DEADLINE_INDICATOR" in ColumnLabelSpecifiers.all_constant_dict()


@pytest.mark.parametrize(
    ("pool", "indicator", "expected"),
    [
        ("Dev", "effort", "Dev"),
        ("Dev", "deadline", "Dev-deadline"),
        ("Dev", "constraint", "Dev-constraint"),
        ("Dev", "priority", "Dev-priority"),
    ],
)
def test_column_name_roundtrip(pool, indicator, expected):
    assert column_name(pool, indicator) == expected
    assert split_column_name(expected) == (pool, indicator)


def test_split_column_name_with_hyphenated_pool():
    assert split_column_name("Base-Dev-deadline") == ("Base-Dev", "deadline")
    assert split_column_name("Base-Dev") == ("Base-Dev", "effort")


def test_split_generic_column():
    assert split_column_name("deadline") == ("", "deadline")
