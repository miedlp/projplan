# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

import pytest

from projplan.filehandlers import CsvRaw, GitlabCsv, MrdCsv


@pytest.mark.parametrize("backend", [CsvRaw, GitlabCsv, MrdCsv])
def test_missing_file(backend, tmp_path):
    with pytest.raises(FileNotFoundError):
        backend.read_planning_file(tmp_path / "nope.csv")
    assert backend.data_file_ending() == ".csv"


def test_raw_groups_and_tasks(data_dir):
    taskgroups, tasklist = CsvRaw.read_planning_file(data_dir / "raw_plan.csv")
    assert list(taskgroups["Name"]) == ["Milestone A", "Milestone B"]
    assert list(tasklist["Number"]) == ["1.1.1", "1.1.2", "1.2.1"]
    assert list(tasklist["Groupindex"]) == [0, 0, 1]
    assert list(tasklist["Name"])[1] == "Task two, with comma"
    assert list(tasklist["Dev"]) == [3.0, 2.0, 1.0]


def test_raw_adds_missing_columns(data_dir):
    taskgroups, tasklist = CsvRaw.read_planning_file(data_dir / "raw_plan.csv")
    for column in ("Dev-constraint", "Test", "Test-deadline", "Dev-deadline"):
        assert column in tasklist.columns
    assert list(tasklist["Test-constraint"]) == ["", "1.1.1", ""]
    assert list(tasklist["Test"]) == [0.0, 0.0, 0.0]
    assert {"Dev-deadline", "Test-deadline"} <= set(taskgroups.columns)


def test_raw_task_before_group(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("Number,Name,Dev\n1.1.1,Orphan,1\n")
    with pytest.raises(ValueError, match="precedes"):
        CsvRaw.read_planning_file(path)


def test_raw_needs_pool_columns(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("Number,Name\n1.1,Group\n")
    with pytest.raises(ValueError, match="no resource pool"):
        CsvRaw.read_planning_file(path)


def test_gitlab(data_dir):
    taskgroups, tasklist = GitlabCsv.read_planning_file(data_dir / "gitlab_issues.csv")
    assert list(taskgroups["Name"]) == ["v1.0.0", "v1.1.0", "v2.0.0", "undetermined"]
    # Sorted by group, then by descending priority; effort in 8h days
    assert list(tasklist["Number"]) == [1, 3, 2, 4, 5, 8, 7, 6]
    assert list(tasklist["effort"]) == [1.0, 1.0, 2.0, 3.0, 0.5, 2.0, 1.0, 1.0]
    assert list(tasklist["priority"]) == [3, 3, 1, 2, 1, 3, 2, 0]
    assert list(tasklist["Groupindex"]) == [0, 0, 0, 1, 1, 2, 3, 3]


def test_gitlab_orders_versions_naturally(tmp_path):
    path = tmp_path / "issues.csv"
    path.write_text(
        "Title,Issue ID,Milestone,Labels,Time Estimate\n"
        "a,1,v10.0.0,,\n"
        "b,2,v2.0.0,,3600\n"
        "c,3,undetermined,,\n"
    )
    taskgroups, tasklist = GitlabCsv.read_planning_file(path)
    assert list(taskgroups["Name"]) == ["v2.0.0", "v10.0.0", "undetermined"]
    assert list(tasklist["effort"]) == [0.125, 0.0, 0.0]


def test_gitlab_requires_columns(tmp_path):
    path = tmp_path / "issues.csv"
    path.write_text("Title\nfoo\n")
    with pytest.raises(ValueError, match="lacks the columns"):
        GitlabCsv.read_planning_file(path)


def test_mrd_example(data_dir):
    taskgroups, tasklist = MrdCsv.read_planning_file(data_dir / "mrd_example.csv")
    assert list(taskgroups["Name"]) == ["Priority 1", "Priority 2", "Priority 3", "Priority 5"]
    assert len(tasklist) == 32
    assert tasklist["Number"].is_unique
    assert tasklist.loc[0, "Name"] == "Basic Dev. Infrastructure"
    assert tasklist.loc[0, "Proj2"] == 26.7
    assert tasklist.loc[0, "Proj1"] == 0.0
    assert {"Proj1-deadline", "Proj2-constraint"} <= set(tasklist.columns)
    assert {"Proj1-deadline", "Proj2-deadline"} <= set(taskgroups.columns)
    assert list(tasklist["Groupindex"]) == sorted(tasklist["Groupindex"])


def test_mrd_validates_columns(tmp_path):
    path = tmp_path / "mrd.csv"
    path.write_text("REQ,Priority\nfoo,1\n")
    with pytest.raises(ValueError, match="Effort"):
        MrdCsv.read_planning_file(path)
    path.write_text("REQ,Proj-Effort\nfoo,1\n")
    with pytest.raises(ValueError, match="Priority"):
        MrdCsv.read_planning_file(path)
