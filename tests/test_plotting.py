# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

import matplotlib.pyplot as plt
import pandas as pd
import pytest

from projplan.filehandlers import GitlabCsv
from projplan.plotting import ReleasingStep, RoadmapPlot, sanitize_file_name
from projplan.resources import ResourcePool
from projplan.scenario import Roadmap, Scenario


@pytest.fixture
def scenario(data_dir):
    pool = ResourcePool("Dev", init_params=2.0, color="#009cdd")
    scenario = Scenario(
        "Base 0.5FTE",
        planning_file_path=data_dir / "gitlab_issues.csv",
        planning_file_backend=GitlabCsv,
        resource_pools=[pool],
        resource_pools_with_tasks=["Dev"],
        timeline_start="2024-01-01",
        timeline_end="2024-12-31",
    )
    scenario.schedule_tasks()
    return scenario


@pytest.fixture(autouse=True)
def _close_figures():
    yield
    plt.close("all")


def test_sanitize_file_name():
    assert sanitize_file_name("Base 0.5FTE") == "base-0.5fte"
    assert sanitize_file_name("../../etc/passwd") == "etc-passwd"
    assert sanitize_file_name("///") == "roadmap"


def test_plot_and_save(scenario, tmp_path):
    plot = RoadmapPlot(scenario, path=tmp_path / "figures", plot_width=8, plot_height=4)
    figure = plot.plot(save=True)
    assert figure is plot.figure
    assert plot.filepath == tmp_path / "figures" / "base-0.5fte.png"
    assert plot.filepath.stat().st_size > 0


def test_save_requires_plot(scenario, tmp_path):
    with pytest.raises(RuntimeError, match=r"plot\(\)"):
        RoadmapPlot(scenario, path=tmp_path).save()


@pytest.mark.parametrize("name", ["../escape", "a/b", "", "..", ".", "with space"])
def test_unsafe_names_are_rejected(scenario, tmp_path, name):
    plot = RoadmapPlot(scenario, path=tmp_path, name=name)
    with pytest.raises(ValueError, match="Invalid plot name"):
        _ = plot.filepath


def test_custom_name(scenario, tmp_path):
    assert RoadmapPlot(scenario, path=tmp_path, name="my_plot-1").file_name == "my_plot-1.png"


def test_default_path_is_cwd(scenario, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert RoadmapPlot(scenario).filepath.parent == tmp_path


def test_date_outside_timeline(scenario):
    plot = RoadmapPlot(scenario)
    assert plot.date_to_idx("2024-01-01") == 0
    assert plot.date_to_idx(pd.Timestamp("2024-01-03 10:00")) == 2
    with pytest.raises(ValueError, match="outside the timeline"):
        plot.date_to_idx("2030-01-01")


def test_ticks(scenario):
    indices, labels = RoadmapPlot(scenario)._generate_ticks()
    assert labels == ["", "Q1-24", "Q2-24", "Q3-24", "Q4-24"]
    assert indices[:2] == [0, 90]  # 2024-03-31


def test_milestone_rows_cover_all_roadmaps(scenario, data_dir):
    roadmap = Roadmap("Customer", color="#ff0000")
    roadmap.taskgroups = pd.DataFrame(
        {
            "Name": ["Demo", "Launch"],
            "Customer": [pd.Timestamp("2024-02-01"), pd.Timestamp("2024-06-01")],
        }
    )
    plot = RoadmapPlot(
        scenario, project_roadmaps=[roadmap], scenario_roadmaps=[scenario], extra_milestone_slots=1
    )
    assert plot.num_milestone_rps == 1 + 1 + 1 + 1
    assert plot.y_min == -4 * plot.milestone_vert_space
    plot.plot()
    assert plot.axes is not None
    texts = {text.get_text() for text in plot.axes.texts}
    assert {"Customer", "Dev", "FTE"} <= texts


def test_milestone_labels_alternate_rows(scenario):
    plot = RoadmapPlot(scenario, stacked_milestones=2)
    grid = [-0.5, -1.5]
    milestones = plot._milestone_parameters(scenario.taskgroups, "Dev-deadline", grid, False)
    assert [m.label for m in milestones] == ["v1.0.0", "v1.1.0", "v2.0.0"]  # backlog is not drawn
    assert [m.y for m in milestones] == [-0.5, -1.5, -0.5]


def test_releasing_labels(scenario):
    steps = [
        ReleasingStep(0, 0, pd.DateOffset(days=0), True),
        (1, 0, pd.DateOffset(days=7), False),
    ]
    plot = RoadmapPlot(scenario, show_releasing=steps)
    milestones = plot._milestone_parameters(
        scenario.taskgroups, "Dev-deadline", [-0.5, -1.5, -2.5], True
    )
    assert [m.label for m in milestones] == [
        "v1.0.0", "v0.1.0",  # a major release is followed by a minor of the previous major
        "v1.1.0", "v1.0.1",  # a minor release is followed by a patch of the previous minor
        "v2.0.0", "v1.1.0",
    ]  # fmt: skip
    assert [m.vert_line for m in milestones][:2] == [True, False]
    plot.plot()


def test_rolling_releases(scenario):
    plot = RoadmapPlot(scenario, rolling_releases=pd.DateOffset(months=3))
    milestones = plot._milestone_parameters(
        scenario.taskgroups, "Dev-deadline", [-0.5, -1.5], False
    )
    assert [m.label for m in milestones] == [
        "v1.0.0",
        "v1.1.0",
        "v2.0.0",
        "v3.0.0",
        "v4.0.0",
        "v5.0.0",
    ]


def test_rolling_releases_need_version_names():
    roadmap = Roadmap("R", timeline_start="2024-01-01", timeline_end="2024-12-31")
    frame = pd.DataFrame(
        {"Name": ["first", "second", "undetermined"], "R": [pd.Timestamp("2024-01-05")] * 3}
    )
    plot = RoadmapPlot.__new__(RoadmapPlot)
    plot.rolling_releases = pd.DateOffset(months=1)
    assert roadmap.name == "R"
    with pytest.raises(ValueError, match="rolling releases"):
        plot._rolling_release_entries(
            [("first", pd.Timestamp("2024-01-05")), ("second", pd.Timestamp("2024-01-06"))]
        )
    assert len(frame) == 3
