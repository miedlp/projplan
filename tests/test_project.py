# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

import json
import math

import pytest

from projplan.filehandlers import CsvRaw, MrdCsv
from projplan.project import (
    BACKENDS,
    PoolSpan,
    PoolSpec,
    build_scenario,
    check_pools,
    load_pools,
    pools_from_json,
    pools_to_json,
    save_pools,
)


@pytest.fixture
def pools():
    return [
        PoolSpec("Admin", "#dadada", resources=1.0),
        PoolSpec(
            "Dev",
            "#004494",
            has_tasks=True,
            allocate_free_resources=False,
            spans=[
                PoolSpan(None, "2024-12-31", 0.5, 1.0, 2.0),
                PoolSpan("2025-01-01", None, 1, 3, 1),
            ],
        ),
    ]


def test_json_roundtrip(pools):
    text = pools_to_json(pools)
    assert json.loads(text)["version"] == 1
    assert pools_from_json(text) == pools


def test_file_roundtrip(pools, tmp_path):
    save_pools(pools, tmp_path / "pools.json")
    assert load_pools(tmp_path / "pools.json") == pools


def test_example_file_is_valid(data_dir):
    loaded = load_pools(data_dir.parent.parent / "example" / "pools.json")
    assert [p.name for p in loaded] == ["Admin", "Proj1", "Proj2"]
    assert [p.has_tasks for p in loaded] == [False, True, True]


def test_values_are_normalised():
    pool = PoolSpec("  Dev ", "#AABBCC", resources=2, spans=[PoolSpan("2024-1-5", " ", 1, 1, 1)])
    assert pool.name == "Dev"
    assert pool.resources == 2.0
    assert pool.spans[0].start == "2024-01-05"
    assert pool.spans[0].end is None


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"name": " "}, "needs a name"),
        ({"name": "x", "color": "red"}, "Colour"),
        ({"name": "x", "color": "#12345"}, "Colour"),
        ({"name": "x", "resources": -1}, "FTEs"),
        ({"name": "x", "resources": float("nan")}, "finite"),
        ({"name": "x", "resources": "3"}, "number"),
        ({"name": "x", "resources": True}, "number"),
        ({"name": "x", "efficiency": -0.1}, "Efficiency"),
        ({"name": "x", "parallelizability": 0}, "Parallelizability"),
        ({"name": "x", "has_tasks": 1}, "true or false"),
    ],
)
def test_invalid_pools(kwargs, message):
    with pytest.raises(ValueError, match=message):
        PoolSpec(**kwargs)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"start": "2024-02-01", "end": "2024-01-01"}, "before it starts"),
        ({"start": "soon"}, "not a valid date"),
        ({"start": 20240101}, "date string"),
        ({"parallelizability": 0}, "Parallelizability"),
    ],
)
def test_invalid_spans(kwargs, message):
    with pytest.raises(ValueError, match=message):
        PoolSpan(**kwargs)


def test_duplicate_names_are_rejected():
    with pytest.raises(ValueError, match="more than once"):
        check_pools([PoolSpec("Dev"), PoolSpec("dev")])
    with pytest.raises(ValueError, match="more than once"):
        pools_to_json([PoolSpec("Dev"), PoolSpec("DEV")])


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{", "Not a valid JSON"),
        ("[]", "JSON object"),
        ('{"version": 2, "pools": []}', "Unsupported file version"),
        ('{"version": 1}', "'pools' must be a list"),
        ('{"version": 1, "pools": [], "extra": 1}', "Unknown entries"),
        ('{"version": 1, "pools": [5]}', "must be an object"),
        ('{"version": 1, "pools": [{"color": "#000000"}]}', "needs a name"),
        ('{"version": 1, "pools": [{"name": "a", "colour": "#000000"}]}', "Unknown entries"),
        ('{"version": 1, "pools": [{"name": "a", "spans": 1}]}', "spans must be a list"),
        ('{"version": 1, "pools": [{"name": "a", "spans": [{"end": "x"}]}]}', "not a valid date"),
        ('{"version": 1, "pools": [{"name": "a", "spans": [{"foo": 1}]}]}', "Unknown entries"),
        ('{"version": 1, "pools": [{"name": "a"}, {"name": "A"}]}', "more than once"),
    ],
)
def test_invalid_json(text, message):
    with pytest.raises(ValueError, match=message):
        pools_from_json(text)


def test_load_rejects_huge_files(tmp_path):
    path = tmp_path / "big.json"
    path.write_text(" " * 1_000_001)
    with pytest.raises(ValueError, match="too large"):
        load_pools(path)


def test_to_pool_constant_and_spans():
    constant = PoolSpec("Dev", resources=2.5, efficiency=0.5, parallelizability=2.0).to_pool(
        "2024-01-01", "2024-01-10"
    )
    parameters = constant.parameters
    assert (parameters["resources"] == 2.5).all()
    assert (parameters["efficiency"] == 0.5).all()
    assert (parameters["parallelizability"] == 2.0).all()

    spans = PoolSpec(
        "Dev", spans=[PoolSpan(None, "2024-01-05", 1, 1, 1), PoolSpan("2024-01-06", None, 1, 4, 1)]
    )
    resources = spans.to_pool("2024-01-01", "2024-01-10").parameters["resources"]
    assert list(resources) == [1, 1, 1, 1, 1, 4, 4, 4, 4, 4]


def test_build_scenario(data_dir, pools):
    scenario = build_scenario(
        data_dir / "mrd_example.csv",
        "Requirement list (MRD)",
        [
            PoolSpec("Proj1", resources=5, has_tasks=True),
            PoolSpec("Proj2", resources=5, has_tasks=True),
        ],
        timeline_start="2024-01-01",
        timeline_end="2026-12-31",
        name="  My scenario ",
    )
    assert scenario.name == "My scenario"
    assert scenario.planning_file_backend is MrdCsv
    assert scenario.resource_pools_with_tasks == ["Proj1", "Proj2"]
    assert math.isinf(scenario.max_resources)
    scenario.schedule_tasks()
    assert (scenario.taskgroups["Proj2-deadline"] != "").all()


def test_build_scenario_max_resources(data_dir):
    scenario = build_scenario(
        data_dir / "raw_plan.csv",
        "Numbered CSV",
        [PoolSpec("Dev", resources=1, has_tasks=True)],
        timeline_start="2024-01-01",
        timeline_end="2024-01-31",
        max_resources=4,
    )
    assert scenario.max_resources == 4
    assert scenario.planning_file_backend is CsvRaw


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"planning_file": " "}, "planning file"),
        ({"backend": "nope"}, "Unknown file format"),
        ({"pools": []}, "at least one"),
        ({"pools": [PoolSpec("Dev")]}, "has tasks"),
        ({"timeline_start": ""}, "start and an end"),
        ({"timeline_end": "2023-01-01"}, "ends before"),
        ({"max_resources": 0}, "Max. FTEs"),
    ],
)
def test_build_scenario_validation(data_dir, changes, message):
    arguments = {
        "planning_file": data_dir / "raw_plan.csv",
        "backend": next(iter(BACKENDS)),
        "pools": [PoolSpec("Dev", resources=1, has_tasks=True)],
        "timeline_start": "2024-01-01",
        "timeline_end": "2024-12-31",
    } | changes
    planning_file, backend, pool_list = (
        arguments.pop(k) for k in ("planning_file", "backend", "pools")
    )
    with pytest.raises(ValueError, match=message):
        build_scenario(planning_file, backend, pool_list, **arguments)
