# Usage

## Installation

projplan needs Python 3.10 or newer.

```console
pip install .            # from a checkout; pulls in pandas, numpy and matplotlib
```

For development see the [README](../README.md#development).

## Graphical user interface

```console
python -m projplan        # or, if installed by pip: projplan
```

opens a window to choose a planning file, define the resource pools, draw the roadmap and export
the results. It needs `tkinter`, which is part of Python on Windows and macOS; on Debian and
Ubuntu install `python3-tk`.

| Area                | Purpose |
|---------------------|---------|
| **Planning file**   | Browse for the file and choose its format (see [Planning files](#planning-files)). |
| **Scenario**        | Name, start and end of the timeline (`YYYY-MM-DD`), and optionally the total number of FTEs (`max_resources`). |
| **Resource pools**  | The pool table, see below. |
| **Generate plot**   | Schedules the tasks and shows the roadmap in the window (with zoom and pan). Problems are shown in a message box. Tasks that do not fit into the timeline are counted in the status line. |
| **Export plot...**  | Saves the roadmap as PNG, SVG or PDF, chosen by the file extension. Exports are always 25 x 6 inches, independent of the window size. |
| **Tasks CSV... / Milestones CSV...** | Saves the scheduled task list or the milestone deadlines. |

### The pool table

One row per [resource pool](#resource-pools). **Add...** and **Edit...** (or a double click) open
a dialog:

| Field | Meaning |
|-------|---------|
| Name  | Must match the pool name in the planning file (`Proj1` for the column `Proj1`/`Proj1-Effort`). Unique, ignoring case. |
| Colour | Hex colour `#rrggbb`, **Pick...** opens a colour chooser. |
| FTEs, Efficiency, Parallelizability | Constant values for every day. Greyed out (and not used) while the pool has time spans. |
| Works on the tasks of the planning file | The pool is listed in `resource_pools_with_tasks` and gets a milestone row. At least one pool needs this. |
| Takes over free FTEs | `allocate_free_resources`; needs *Max. FTEs*. |
| Time spans | Optional. Each span has an (optional) start and end date, efficiency, FTEs and parallelizability. As soon as there is one span, the constant values are not used; days outside of all spans take the values of the closest span. |

The five fields below the span list are an editor for one span:

* To **add** a span, fill in the fields and press **Add as new**.
* To **change** a span, select it in the list (its values appear in the fields), edit the fields and
  press **Update selected**.
* **Remove selected** deletes the selected span.

Nothing is dropped silently: pressing **OK** while the fields contain input that was not applied
asks whether to apply it, and closing the dialog (Cancel, Escape or the window's close button) with
changes asks for confirmation. **OK** also saves the pool as a whole; a plot that is already shown is
redrawn right away ("Plot updated." in the status line). Changes to the planning file, the
timeline or *Max. FTEs* still need **Generate plot**.

**Remove**, **Up** and **Down** manage the rows. The order is the stacking order in the plot.

#### Exporting and importing the pool table

**Export JSON...** writes the table to a file, **Import JSON...** replaces the table by the
contents of a file (after asking if the table is not empty). An invalid file is rejected with a
message and leaves the table untouched. Example, see also [`example/pools.json`](../example/pools.json):

```json
{
  "version": 1,
  "pools": [
    {
      "name": "Proj2",
      "color": "#6ab023",
      "resources": 0.0,
      "efficiency": 1.0,
      "parallelizability": 1.0,
      "has_tasks": true,
      "allocate_free_resources": false,
      "spans": [
        {"start": null, "end": "2024-12-31", "efficiency": 1.0, "resources": 2.0, "parallelizability": 1.0},
        {"start": "2025-01-01", "end": null, "efficiency": 1.0, "resources": 4.0, "parallelizability": 1.0}
      ]
    }
  ]
}
```

| Entry | Type | Rules |
|-------|------|-------|
| `version` | number | Must be `1`. |
| `name` | string | Required, not empty, unique ignoring case. |
| `color` | string | `#rrggbb`. |
| `resources`, `efficiency` | number | At least 0. |
| `parallelizability` | number | Larger than 0. |
| `has_tasks`, `allocate_free_resources` | boolean | |
| `spans` | list | Optional. `start`/`end` are `YYYY-MM-DD` or `null` (open), `start` must not be after `end`; the other entries follow the rules above. |

Unknown entries are rejected, which catches typos. The same files can be handled in code with
`projplan.project.load_pools`, `save_pools` and `build_scenario`.

## Concepts

* A **planning file** lists work packages (tasks), optionally grouped into milestones (task
  groups), with an effort estimate in work days.
* A **resource pool** is a set of people that can work on tasks, e.g. "Project A" or
  "Customer support". It has FTEs, an efficiency and a parallelizability per day.
* A **scenario** combines a planning file with resource pools and a timeline. Scheduling it
  yields a deadline for every task and milestone.
* A **roadmap plot** shows the resources of a scenario and its milestones.

## A minimal example

`plan.csv`:

```csv
Number, Name, Dev
1.1, Prototype
1.1.1, Parser, 5
1.1.2, Scheduler, 8
1.2, Release
1.2.1, Documentation, 3
```

```python
import pathlib as pl

from projplan.plotting import RoadmapPlot
from projplan.resources import ResourcePool
from projplan.scenario import Scenario

dev = ResourcePool("Dev", init_params=1.5, color="#004494")  # 1.5 FTEs
scenario = Scenario(
    "Release plan",
    planning_file_path="plan.csv",
    resource_pools=[dev],
    timeline_start="2024-01-01",
    timeline_end="2025-12-31",
)
scenario.schedule_tasks()

print(scenario.tasklist)  # one deadline per task in the column "Dev-deadline"
print(scenario.taskgroups)  # one deadline per milestone

RoadmapPlot(scenario, path=pl.Path("figures")).plot(save=True)  # figures/release-plan.png
```

A larger, runnable example based on a requirement list is in
[`example/roadmap.py`](../example/roadmap.py).

## Planning files

All backends are classes in `projplan.filehandlers`; pass one as `planning_file_backend`.
The default is `CsvRaw`.

### `CsvRaw`: numbered CSV (default)

The first two columns are the number and the name of a row. Rows numbered `n.m` are task groups
(milestones), rows numbered `n.m.k` are tasks of the preceding group. All other rows are ignored.
Every further column belongs to a resource pool `Pool`:

| Column            | Meaning |
|-------------------|---------|
| `Pool`            | Effort of the task for that pool in work days. Empty means `0`. |
| `Pool-constraint` | Number of a task this task depends on (read, not enforced yet). |
| `Pool-deadline`   | Reserved for fixed deadlines. Filled by the scheduler. |

Missing `-constraint` and `-deadline` columns are added, spaces around the separators are
ignored, quoted fields may contain commas. All pools named in the file must exist as resource
pools of the scenario.

### `GitlabCsv`: GitLab issue export

Use the CSV export of a GitLab issue list (columns `Title`, `Issue ID`, `Milestone`, `Labels`,
`Time Estimate`).

* Milestones become task groups, sorted by version (`v2.0.0` before `v10.0.0`). Issues without a
  milestone are in the group `undetermined`, which is always the last group.
* The time estimate in seconds is converted to work days of eight hours; issues without estimate
  have no work.
* The labels `priority::high`, `priority::medium` and `priority::low` become the priorities 3, 2
  and 1 (otherwise 0). Within a milestone tasks are worked on by descending priority.

The export does not know about resource pools. List the pool that works on the issues in
`resource_pools_with_tasks`:

```python
Scenario("Issues", planning_file_path="issues.csv", planning_file_backend=GitlabCsv,
         resource_pools=[dev], resource_pools_with_tasks=["Dev"], ...)
```

### `MrdCsv`: requirement list

A requirement list with one requirement per row:

```csv
REQ,Project,Proj1-Effort,Proj2-Effort,Deadline Q,Deadline Y,Priority
Basic Dev. Infrastructure,Proj2,0,26.7,,2024,1
MCU BSP,,123.3,40,,2025,2
```

* `REQ` is the name of the requirement, `Priority` its priority: the requirements with the same
  priority form the task group `Priority <n>`, groups are ordered by priority.
* `<Pool>-Effort` columns hold the effort in work days for the pool `<Pool>`. Add as many as
  there are pools.
* `Project`, `Deadline Q` and `Deadline Y` are informational and not used for scheduling.

See [`example/mrd.csv`](../example/mrd.csv).

## Resource pools

```python
ResourcePool(
    "Dev",
    label="Developers",  # legend entry, defaults to the name
    init_params=[  # FTEs over time ...
        (None, "2024-12-31", 1.0, 2.0, 1.0),
        ("2025-01-01", None, 1.0, 4.0, 1.0),
    ],  # ... or just a number for a constant number of FTEs
    color="#6ab023",
)
```

`init_params` is a number (constant FTEs) or a list of
`(start, end, efficiency, resources, parallelizability)`. A `None` start or end leaves the span
open. Days that are not covered take the value of the closest covered day.

* `resources` are the FTEs available on a working day (Monday to Friday).
* `efficiency` is the work done per FTE-day; `0.5` takes twice as long as planned.
* `parallelizability` (> 0) controls how the FTEs are shared: a task gets at most one FTE and
  `unused FTEs / parallelizability` of what is left. With `1` a task takes as much as it can get;
  with `2` it only takes half.

`default_efficiency`, `default_resources` and `default_parallelizability` apply where nothing is
defined.

## Scenarios

```python
Scenario(
    "Name",
    planning_file_path="plan.csv",
    planning_file_backend=CsvRaw,
    resource_pools=[...],
    resource_pools_with_tasks=["Dev"],  # pools of the file; usually found automatically
    max_resources=10,  # see below
    timeline_start="2024-01-01",
    timeline_end="2030-12-31",
)
```

`max_resources` is the total number of FTEs. What the pools with `allocate_free_resources=True`
do not use up to this number is divided between them in the roadmap (and so in the plot).

`schedule_tasks()` reads the file, schedules, and then makes available

* `scenario.tasklist`: tasks with a `<pool>-deadline` column per pool,
* `scenario.taskgroups`: milestones with their deadline per pool,
* `scenario.roadmap`: FTEs per pool and day.

Tasks the pools cannot finish within the timeline have an empty deadline; milestones with such
tasks have no deadline and are not drawn. Progress is reported through the `projplan.scenario`
logger, e.g. `logging.basicConfig(level=logging.INFO)`.

A `Roadmap` is a plain list of milestones that is not scheduled, for example for customer
deadlines. Set `taskgroups` to a table with the columns `Name` and one named like the roadmap:

```python
customer = Roadmap("Customer", color="#ff0000")
customer.taskgroups = pd.DataFrame(
    {"Name": ["Demo", "Launch"], "Customer": pd.to_datetime(["2025-02-01", "2025-06-01"])}
)
RoadmapPlot(scenario, project_roadmaps=[customer])
```

## Plots

```python
plot = RoadmapPlot(
    scenario,
    path="figures",  # directory, created if needed; default: current directory
    name="my-plot",  # file name without extension; default from the scenario name
    start_date="2024-01-01",
    end_date="2028-12-31",  # visible range, default: the timeline
    tick_freq="2QE",  # every second quarter end
    plot_width=20,
    plot_height=6,
    dpi=100,
)
figure = plot.plot()  # returns the matplotlib figure
plot.save()  # figures/my-plot.png, or plot.plot(save=True)
```

Further options: `stacked_milestones`, `milestone_vert_spacing`, `ylabel_offset`,
`y_milestone_offset`, `ytick_interval`, `extra_milestone_slots`. All are documented in the
docstring of `RoadmapPlot`.

* **More rows:** `project_roadmaps=[...]` adds the milestones of `Roadmap` objects,
  `scenario_roadmaps=[...]` those of other, already scheduled scenarios (for comparisons).
* **Releases:** milestones named `vX.Y.0` can be followed by further labels, e.g. when a release
  reaches customers:

  ```python
  from projplan.plotting import ReleasingStep
  import pandas as pd

  RoadmapPlot(
      scenario,
      show_releasing=[
          ReleasingStep(0, 0, pd.DateOffset(days=0), True),  # the release itself
          ReleasingStep(1, 0, pd.DateOffset(weeks=6), False),  # the first patch, 6 weeks later
      ],
      rolling_releases=pd.DateOffset(months=6),  # a major release every 6 months after the last
  )
  ```

  `ReleasingStep(version_offset_base, patchlevel_offset, delay, vert_line)`: for a major release
  `vX.0.0` the label is `v(X-1).<version_offset_base>.0`, for a minor release `vX.Y.0` it is
  `vX.(Y-1).<version_offset_base>`; both plus `patchlevel_offset` on the patch level. A step with
  both offsets `0` repeats the release itself. `delay` is added to the date of the previous step.
* Plot names are restricted to letters, digits, `_`, `-` and `.`; anything else raises a
  `ValueError`.

The matplotlib backend is not touched. In scripts without a display, select a non-interactive
backend before plotting, e.g. `MPLBACKEND=Agg`.
