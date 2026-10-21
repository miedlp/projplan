# Architecture

projplan turns a list of work packages with effort estimates into a schedule and draws it as a
roadmap. This document describes how the pieces fit together; see [usage.md](usage.md) for how
to use them and [migration.md](migration.md) for changes compared to the previous API.

## Overview

```
 planning file ──► FileHandler ──► PlanningData ──► Scenario.schedule_tasks() ──► RoadmapPlot ──► PNG
 (csv)             (filehandlers)  taskgroups,       ▲        │                    (plotting)
                                   tasklist          │        ▼
                                          ResourcePool(s)   roadmap, tasklist
                                          (resources)       (deadlines filled in)
```

1. A **file handler** reads a planning file into two tables, the *task groups* (milestones) and
   the *task list*.
2. A **scenario** owns one or more **resource pools**. `schedule_tasks()` assigns the work of
   every task to working days and records when each task, and with it each task group, is
   finished.
3. A **roadmap plot** draws the available FTEs over time and the milestones below.

## Modules

| Module                         | Responsibility |
|--------------------------------|----------------|
| `projplan.labels`              | Column names (`TasklistColumnLabels`, ...) and the naming scheme `<pool>-<indicator>` (`column_name`, `split_column_name`). |
| `projplan.timehandling`        | `DateHandler` (date conversion) and `Timeline` (a daily date range), base class of pools and scenarios. |
| `projplan.resources`           | `ResourcePool`: FTEs, efficiency and parallelizability per day. `Constraint`: a value valid for a date range. |
| `projplan.filehandlers`        | `FileHandler` interface and the backends `CsvRaw`, `GitlabCsv`, `MrdCsv`. |
| `projplan.scenario`            | `Roadmap` (named milestone list) and `Scenario` (resource pools + planning file + scheduler). |
| `projplan.plotting`            | `RoadmapPlot`, `ReleasingStep`. |
| `projplan.project`             | GUI-free description of the pool table: `PoolSpec`, `PoolSpan`, JSON import/export, `build_scenario`. |
| `projplan.gui`                 | The tkinter window (`App`, `PoolDialog`). Optional, imported only by `python -m projplan`. |

## Data model

### Task groups (`Scenario.taskgroups`)

One row per milestone, indexed `0..n-1` in the order of the planning file.

| Column            | Content |
|-------------------|---------|
| `Name`            | Milestone name, e.g. `v1.2.0`. |
| `<pool>-deadline` | Day on which all tasks of the group are finished for that pool, `""` if not (yet) known. |

### Task list (`Scenario.tasklist`)

One row per task.

| Column              | Content |
|---------------------|---------|
| `Groupindex`        | Index of the task's group in the task group table. |
| `Name`, `Number`    | Name and identifier of the task. |
| `<pool>`            | Remaining effort of the task for the pool, in work days. `0` means no work for that pool. |
| `<pool>-constraint` | Identifier of a task this one depends on. Read, but **not enforced** by the scheduler yet. |
| `<pool>-deadline`   | Filled by the scheduler with the day the pool finishes the task, `""` if it does not. |

The order of the rows is the order in which tasks are worked on.

### Resource parameters (`ResourcePool.parameters`)

A table indexed by the timeline (one row per day) with

* `resources`: FTEs available,
* `efficiency`: work days done per FTE-day,
* `parallelizability`: see below.

They are built from `init_params`: a constant, or a list of
`(start, end, efficiency, resources, parallelizability)` spans. Days not covered by a span take
the value of the closest covered day; a pool without `init_params` uses its defaults.

## Scheduling

`Scenario.schedule_tasks()` runs these steps:

1. **Synchronise** the timelines of all pools with the timeline of the scenario.
2. **Read** the planning file with the configured backend. Backends that do not know about
   resource pools (GitLab) emit generic columns (`effort`, `deadline`, ...), which are assigned
   to the first entry of `resource_pools_with_tasks`. Every pool with a task list column of
   the same name must be a known resource pool.
3. **Build the roadmap** table: the FTEs of every pool per day. Pools with
   `allocate_free_resources` share the FTEs of `max_resources` that the other pools do not use.
4. **Schedule forward**: day by day, for every pool with open tasks, the unused FTEs of the day
   are handed to the tasks in task list order until they are used up:
   * Saturdays and Sundays have no resources.
   * A task gets `min(1 FTE, unused / parallelizability, remaining / efficiency)`, i.e. at most one
     FTE, a share of what is left, and not more than it needs. Its remaining work shrinks by
     `efficiency * FTEs`.
   * Work and FTEs below 0.01 are treated as zero to absorb rounding errors.
   * A task with no remaining work is finished on that day.
   Scheduling ends when all backlogs are empty or the timeline ends.
5. **Store deadlines** in the `<pool>-deadline` task list columns and derive the group
   deadlines: the latest task deadline, but only if every task of the group with work for the
   pool is finished.

The scheduler works on NumPy arrays, not on DataFrames, and touches the pandas objects only at
the start and the end.

## Plotting

`RoadmapPlot.plot()` draws, in order,

1. the stacked area chart of `Scenario.roadmap` (one area per resource pool, coloured with the
   pool colours),
2. ticks at `tick_freq` (default: quarter ends, labelled `Q<quarter>-<yy>`),
3. one milestone row per resource pool with tasks (of the scenario and of `scenario_roadmaps`),
   then one per entry of `project_roadmaps`. A row has `stacked_milestones` label slots; labels
   are placed on the slots in turn so neighbouring milestones do not overlap,
4. optional release follow-ups (`show_releasing`) and extrapolated releases
   (`rolling_releases`) for milestones named `vX.Y.0`.

The x axis counts days since the start of the timeline; `RoadmapPlot.date_to_idx` converts
dates. The undetermined milestone (the backlog) is not drawn.

Files are only written by `RoadmapPlot.save()` into the directory `path` under the name
`name`. The name may only consist of letters, digits, `_`, `-` and `.`, so a plot can not be
written outside of `path`.

## Graphical user interface

The GUI is a thin layer: everything it does is also possible in code.

* `projplan.project` holds the data of the pool table as plain dataclasses (`PoolSpec` for a row,
  `PoolSpan` for a time span). Their constructors validate, so an object is always valid. They
  convert to `ResourcePool` (`PoolSpec.to_pool`), and the JSON import/export
  (`pools_from_json`, `pools_to_json`) is strict: unknown keys, wrong types, duplicate names and
  files over 1 MB are rejected with a `ValueError`. `build_scenario` turns the form values into a
  `Scenario`.
* `projplan.gui.App` keeps the pool table as a list of `PoolSpec`, the Treeview only displays it.
  Every button calls a method that takes plain values (`import_pools(path)`,
  `export_plot(path)`, ...); the file dialogs are separate methods that only ask for the path.
  That keeps the logic testable without a display and is why the tests do not click.
* The roadmap is drawn onto a `matplotlib.figure.Figure` that is *not* registered with `pyplot`.
  The window embeds it (`FigureCanvasTkAgg`); exports draw a fresh, larger figure and save it.
  `projplan.gui.make_plot` derives the tick interval and the label offsets from the figure width
  and the length of the timeline, because the library defaults assume a wide figure.
* Errors during scheduling or drawing are caught at the GUI boundary, logged, and shown in a
  message box.

## Extending

### A new planning file format

Subclass `projplan.filehandlers.FileHandler` and return a `PlanningData`:

```python
class MyFormat(FileHandler):
    @staticmethod
    def data_file_ending() -> str:
        return ".json"

    @staticmethod
    def read_planning_file(filepath):
        path = FileHandler.check_file(filepath)
        ...
        return PlanningData(taskgroups, tasklist)
```

The task list needs the columns of `TasklistColumnLabels`, a column per pool with the effort and
(optional) `<pool>-constraint` and `<pool>-deadline`; the task groups need the `Name` column.
Use `column_name(pool, indicator)` to build the names. Pass the class as
`planning_file_backend`.

## Known limitations

* Constraints between tasks are read but not enforced.
* `allocate_free_resources` changes the roadmap (and so the plot) but not the capacity the
  scheduler uses.
* `yield_unused_resources` has no effect yet.
* Tasks without estimate (effort `0`) are not scheduled and get no deadline.
* The share of a task is `unused / parallelizability` of the FTEs that are left when it is its
  turn, so tasks at the end of the list get less than tasks at the beginning.
