# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

import datetime as dt

import pandas as pd
import pytest

from projplan.resources import Constraint, ResourcePool


def make_pool(**kwargs):
    kwargs.setdefault("timeline_start", "2024-01-01")
    kwargs.setdefault("timeline_end", "2024-01-10")
    return ResourcePool("Dev", **kwargs)


def test_constraint_defaults_to_open_span():
    constraint = Constraint(None, None, 1.0)
    assert constraint.start == dt.datetime(1, 1, 1)
    assert constraint.end == dt.datetime(9999, 12, 31)


@pytest.mark.parametrize(
    "value",
    [pd.Timestamp("2024-05-01"), dt.datetime(2024, 5, 1), dt.date(2024, 5, 1), "2024-05-01"],
)
def test_constraint_accepts_dates(value):
    assert Constraint(value, value, 1).start == dt.datetime(2024, 5, 1)


def test_constraint_rejects_garbage():
    with pytest.raises(TypeError):
        Constraint(1, None, 1.0)  # type: ignore[arg-type]


def test_constant_resources():
    parameters = make_pool(init_params=2.5).parameters
    assert len(parameters) == 10
    assert (parameters["resources"] == 2.5).all()
    assert (parameters["efficiency"] == 1.0).all()
    assert (parameters["parallelizability"] == 1.0).all()


def test_no_init_params_uses_defaults():
    parameters = make_pool(default_resources=0.5, default_efficiency=0.8).parameters
    assert (parameters["resources"] == 0.5).all()
    assert (parameters["efficiency"] == 0.8).all()


def test_spans_are_extended_to_uncovered_days():
    pool = make_pool(
        init_params=[("2024-01-04", "2024-01-06", 0.5, 3, 2), ("2024-01-08", None, 1, 1, 1)]
    )
    resources = pool.parameters["resources"]
    assert resources.iloc[0] == 3  # before the first span: back-filled
    assert resources.loc["2024-01-05"] == 3
    assert resources.loc["2024-01-07"] == 3  # gap: forward-filled
    assert resources.loc["2024-01-10"] == 1
    assert pool.parameters["efficiency"].loc["2024-01-05"] == 0.5


def test_parameters_follow_timeline_changes():
    pool = make_pool(init_params=1.0)
    assert len(pool.parameters) == 10
    pool.timeline_end = "2024-01-20"
    assert len(pool.parameters) == 20


def test_invalid_parallelizability_is_rejected():
    with pytest.raises(ValueError, match="default_parallelizability"):
        make_pool(default_parallelizability=-1)
    with pytest.raises(ValueError, match="Parallelizability"):
        _ = make_pool(init_params=[(None, None, 1, 1, 0)]).parameters


def test_invalid_init_params_type():
    with pytest.raises(TypeError):
        _ = make_pool(init_params="lots").parameters  # type: ignore[arg-type]


def test_names_and_labels():
    pool = ResourcePool("Dev", label="Developers")
    assert (str(pool), pool.label) == ("Dev", "Developers")
    assert pool.name_deadline == "Dev-deadline"
    assert pool.name_constraint == "Dev-constraint"
    assert pool.name_priority == "Dev-priority"
    assert ResourcePool().name == "General"
