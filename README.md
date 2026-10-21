# projplan

[![CI](https://github.com/miedlp/projplan/actions/workflows/ci.yml/badge.svg)](https://github.com/miedlp/projplan/actions/workflows/ci.yml)

Plan a project from estimates of its work packages: projplan schedules the work on the people
that are available and draws the result as a roadmap, showing FTEs over time and when each
milestone (for example a release) is reached.

> **Status: pre-alpha.** The API is not stable and the package is not released yet.

* Reads work packages from a numbered CSV, a GitLab issue export or a requirement list.
* Models teams as resource pools with FTEs, efficiency and parallelizability that change over
  time; weekends are skipped.
* Computes deadlines for every task and milestone, and compares scenarios in one plot.
* Draws roadmaps with matplotlib, including follow-up labels for releases.
* Comes with a small GUI (`python -m projplan`) with a pool table that can be exported to and
  imported from JSON.

## Installation

Python 3.10 or newer is required.

```console
git clone https://github.com/miedlp/projplan.git
cd projplan
pip install .
```

## Quick start

`plan.csv`: groups are numbered `n.m`, tasks `n.m.k`, the third column is the effort in work days
of the resource pool `Dev`.

```csv
Number, Name, Dev
1.1, Prototype
1.1.1, Parser, 5
1.1.2, Scheduler, 8
1.2, Release
1.2.1, Documentation, 3
```

```python
from projplan.plotting import RoadmapPlot
from projplan.resources import ResourcePool
from projplan.scenario import Scenario

scenario = Scenario(
    "Release plan",
    planning_file_path="plan.csv",
    resource_pools=[ResourcePool("Dev", init_params=1.5, color="#004494")],  # 1.5 FTEs
    timeline_start="2024-01-01",
    timeline_end="2025-12-31",
)
scenario.schedule_tasks()
print(scenario.taskgroups)  # deadline of every milestone

RoadmapPlot(scenario, path="figures").plot(save=True)  # figures/release-plan.png
```

A complete example with two projects and a requirement list is in
[`example/roadmap.py`](example/roadmap.py): `python example/roadmap.py`.

## Graphical interface

```console
python -m projplan
```

Choose the planning file, edit the resource pools in the table, press **Generate plot** and export
the plot (PNG, SVG, PDF) or the schedule (CSV). The pool table can be saved to and loaded from a
JSON file, try [`example/pools.json`](example/pools.json) with [`example/mrd.csv`](example/mrd.csv)
(format *Requirement list (MRD)*). Needs `tkinter` (Debian/Ubuntu: `sudo apt install python3-tk`).
See [Usage](docs/usage.md#graphical-user-interface).

## Documentation

* [Usage](docs/usage.md): file formats, resource pools, scenarios and plots.
* [Architecture](docs/architecture.md): data model, scheduling algorithm, how to add a file format.
* [Migration guide](docs/migration.md): what changed compared to the previous API.

## Development

The repository uses [uv](https://docs.astral.sh/uv/) and a lock file. With
[Nix](https://nixos.org/) (flakes enabled) the dev shell provides Python, uv and the environment:

```console
nix develop          # installs the locked dependencies into .venv and activates it
```

Without Nix, install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run
`uv sync`, then prefix the commands below with `uv run`.

| Task                  | Command |
|-----------------------|---------|
| Run the tests         | `pytest` (coverage must stay above 80 %) |
| Lint                  | `ruff check .` |
| Format                | `ruff format .` |
| Type check            | `mypy` |
| Security lint         | `bandit -r projplan` |
| Audit dependencies    | `pip-audit --skip-editable` |
| Build                 | `uv build` |

GitHub Actions run all of these on every push and pull request, the tests (the GUI tests under a
virtual display) on Python 3.10 to 3.13, and check the Nix dev shell ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

When running without a display, for example in scripts or CI, set `MPLBACKEND=Agg`.

## License

Licensed under the [European Union Public Licence 1.2](LICENSE) (EUPL-1.2).

Copyright (c) 2023-2024 METTLER TOLEDO, (c) 2024 Philipp Miedl.
