# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

import math

import pandas as pd
import pytest

from projplan.filehandlers import GitlabCsv, MrdCsv
from projplan.resources import ResourcePool
from projplan.scenario import Roadmap, Scenario

START, END = "2024-01-01", "2024-01-31"  # 2024-01-01 is a Monday


def make_scenario(data_dir, resource_pools=None, **kwargs):
    pools = resource_pools or [
        ResourcePool("Dev", init_params=1.0),
        ResourcePool("Test", init_params=1.0),
    ]
    kwargs.setdefault("planning_file_path", data_dir / "raw_plan.csv")
    return Scenario(
        "Test Scenario", resource_pools=pools, timeline_start=START, timeline_end=END, **kwargs
    )


def deadlines(frame, column="Dev-deadline"):
    return [d.strftime("%m-%d") if d != "" else "" for d in frame[column]]


def test_schedule_skips_weekends(data_dir):
    scenario = make_scenario(data_dir)
    scenario.schedule_tasks()
    # 3 + 2 days of work from Monday, the last day of work is after the weekend.
    assert deadlines(scenario.tasklist) == ["01-03", "01-05", "01-08"]
    assert deadlines(scenario.taskgroups) == ["01-05", "01-08"]
    assert scenario.resource_pools_with_tasks == ["Dev", "Test"]


def test_efficiency_stretches_work(data_dir):
    pool = ResourcePool("Dev", init_params=[(None, None, 0.5, 1.0, 1.0)])
    scenario = make_scenario(data_dir, [pool, ResourcePool("Test")])
    scenario.schedule_tasks()
    # Work of 3, 2 and 1 days takes twice as long: 6 + 4 + 2 = 12 working days.
    assert deadlines(scenario.tasklist) == ["01-08", "01-12", "01-16"]


def test_parallelizability_shares_resources(tmp_path):
    plan = tmp_path / "plan.csv"
    plan.write_text("Number,Name,Dev\n1.1,Group\n1.1.1,Task,2\n")
    for parallelizability, last_day in [(1.0, "01-02"), (2.0, "01-04")]:
        pool = ResourcePool("Dev", init_params=[(None, None, 1.0, 1.0, parallelizability)])
        scenario = Scenario(
            "x", planning_file_path=plan, resource_pools=[pool],
            timeline_start=START, timeline_end=END,
        )  # fmt: skip
        scenario.schedule_tasks()
        # With parallelizability 2 a task only gets half of the unused FTEs per day.
        assert deadlines(scenario.tasklist) == [last_day]


def test_idle_pool_makes_no_progress(data_dir):
    pool = ResourcePool("Dev", init_params=[(None, None, 0.0, 1.0, 1.0)])
    scenario = make_scenario(data_dir, [pool, ResourcePool("Test")])
    scenario.schedule_tasks()
    assert deadlines(scenario.tasklist) == ["", "", ""]


def test_unfinished_tasks_get_no_deadline(data_dir):
    scenario = make_scenario(data_dir)
    scenario.timeline_end = "2024-01-04"
    scenario.schedule_tasks()
    assert deadlines(scenario.tasklist) == ["01-03", "", ""]
    assert deadlines(scenario.taskgroups) == ["", ""]  # group A is only partly done


def test_gitlab_backend_assigns_generic_columns(data_dir):
    pool = ResourcePool("Dev", init_params=2.0)
    scenario = make_scenario(
        data_dir,
        [pool],
        planning_file_path=data_dir / "gitlab_issues.csv",
        planning_file_backend=GitlabCsv,
        resource_pools_with_tasks=["Dev"],
    )
    scenario.schedule_tasks()
    # Hand-computed: 2 FTEs, at most one FTE per task and day.
    assert deadlines(scenario.tasklist) == [
        "01-01", "01-01", "01-03", "01-04", "01-04", "01-08", "01-05", "01-08",
    ]  # fmt: skip
    assert deadlines(scenario.taskgroups) == ["01-03", "01-04", "01-08", "01-08"]
    assert {"Dev", "Dev-priority", "Dev-constraint"} <= set(scenario.tasklist.columns)


def test_mrd_backend_schedules_everything(data_dir):
    pools = [ResourcePool("Proj1", init_params=10.0), ResourcePool("Proj2", init_params=10.0)]
    scenario = Scenario(
        "mrd",
        planning_file_path=data_dir / "mrd_example.csv",
        planning_file_backend=MrdCsv,
        resource_pools=pools,
        resource_pools_with_tasks=["Proj1", "Proj2"],
        timeline_start="2024-01-01",
        timeline_end="2026-12-31",
    )
    scenario.schedule_tasks()
    assert (
        scenario.tasklist["Proj1-deadline"].isin(["", None]) == (scenario.tasklist["Proj1"] == 0)
    ).all()
    assert scenario.taskgroups["Proj2-deadline"].map(lambda d: d != "").all()


def test_allocating_pools_fill_up_to_max_resources(data_dir):
    pools = [
        ResourcePool("Dev", init_params=1.0),
        ResourcePool("Test", init_params=0.0, allocate_free_resources=True),
        ResourcePool("Ops", init_params=0.0, allocate_free_resources=True),
    ]
    scenario = make_scenario(data_dir, pools, max_resources=5, resource_pools_with_tasks=["Dev"])
    scenario.schedule_tasks()
    assert (scenario.roadmap["Dev"] == 1.0).all()
    assert (scenario.roadmap["Test"] == 2.0).all()
    assert (scenario.roadmap.sum(axis=1) == 5.0).all()


def test_over_allocated_pools_keep_their_resources(data_dir):
    pools = [
        ResourcePool("Dev", init_params=4.0),
        ResourcePool("Test", init_params=3.0, allocate_free_resources=True),
    ]
    scenario = make_scenario(data_dir, pools, max_resources=5)
    scenario.schedule_tasks()
    assert (scenario.roadmap.sum(axis=1) == 7.0).all()


def test_allocation_needs_finite_max_resources(data_dir):
    pools = [ResourcePool("Dev", allocate_free_resources=True), ResourcePool("Test")]
    scenario = make_scenario(data_dir, pools)
    assert math.isinf(scenario.max_resources)
    with pytest.raises(ValueError, match="finite"):
        scenario.schedule_tasks()


def test_invalid_configuration(data_dir):
    with pytest.raises(ValueError, match="planning_file_path"):
        Scenario("x")
    with pytest.raises(ValueError, match="not defined"):
        make_scenario(data_dir, [ResourcePool("Dev")]).schedule_tasks()  # Test is missing
    gitlab = make_scenario(
        data_dir,
        [ResourcePool("Dev")],
        planning_file_path=data_dir / "gitlab_issues.csv",
        planning_file_backend=GitlabCsv,
    )
    with pytest.raises(ValueError, match="resource_pools_with_tasks"):
        gitlab.schedule_tasks()


def test_results_require_scheduling(data_dir):
    scenario = make_scenario(data_dir)
    with pytest.raises(RuntimeError):
        _ = scenario.roadmap
    with pytest.raises(RuntimeError):
        _ = scenario.tasklist


def test_scenario_helpers(data_dir):
    scenario = make_scenario(data_dir)
    assert scenario.colordict == {"Dev": "#000000", "Test": "#000000"}
    assert list(scenario.colormap.colors) == ["#000000", "#000000"]  # type: ignore[attr-defined]


def test_roadmap_default_taskgroups():
    roadmap = Roadmap("Project", color="#ff0000")
    assert list(roadmap.taskgroups.columns) == ["Name", "Project"]
    assert roadmap.colordict == {"Project": "#ff0000"}
    roadmap.taskgroups = pd.DataFrame({"Name": ["a"], "Project": [pd.Timestamp("2024-01-01")]})
    assert len(roadmap.taskgroups) == 1
