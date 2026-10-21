# Migrating from the previous API

The code base was cleaned up: all names follow PEP 8 (`snake_case` functions, attributes and
keyword arguments, `CapWords` classes, `UPPER_CASE` constants), `**kwargs` bags were replaced by
explicit keyword arguments, and several bugs were fixed. There are **no deprecated aliases**:
old names raise `TypeError` or `AttributeError`.

The module layout is unchanged except for the new `projplan.labels` module. Python 3.10 and
pandas 2.2 or newer are required.

## Quick checklist

1. Rename the keyword arguments and methods using the tables below.
2. Pass keyword arguments by name: only the `name` of scenarios, pools and roadmaps, and the
   `scenario` of a plot can be positional.
3. Replace `RoadmapPlot.plot(save=True, dir=...)` by `RoadmapPlot(path=...)` and `plot(save=True)`.
4. Check the [behavior changes](#behavior-changes).

## `projplan` (constants)

| Before                                         | After |
|------------------------------------------------|-------|
| `ConstantsGroup.allConstantDict()`             | `ConstantsGroup.all_constant_dict()` (definition order, strings only); new: `all_values()` |
| `ColumnLabelSpecifiers.CONSTRAINTINDICATOR`    | `CONSTRAINT_INDICATOR` |
| `ColumnLabelSpecifiers.DEADLINEINDICATOR`      | `DEADLINE_INDICATOR` |
| `ColumnLabelSpecifiers.EFFORTINDICATOR`        | `EFFORT_INDICATOR` |
| `ColumnLabelSpecifiers.PRIORITYINDICATOR`      | `PRIORITY_INDICATOR` |
| `TasklistColumnLabels.TASKNUMBER`              | `TASK_NUMBER` |
| `TasklistColumnLabels.TASKNAME`                | `TASK_NAME` |
| `TasklistColumnLabels.TASKGROUPIDX`            | `TASK_GROUP_IDX` |
| `TaskgroupColumnLabels.GROUNAME` (typo)        | `GROUP_NAME` |
| `projplan.filehandlers.SearchRegex`            | `projplan.labels.SearchRegex` (also importable from `projplan`) |
| `SearchRegex.REGEX_TASKNUMBER`                 | `REGEX_TASK_NUMBER` |
| `SearchRegex.REGEX_TASKGROUPNUMBER`            | `REGEX_TASK_GROUP_NUMBER` |

The *values* of the constants (the column names `Name`, `Number`, `Groupindex`, `deadline`, ...)
are unchanged, so data frames and files keep their layout. The regexes no longer contain `^`
and `$` and now escape their dots (`\d+\.\d+`); use `re.fullmatch`.

New: `column_name(pool, indicator)` and `split_column_name(column)` build and parse
`<pool>-<indicator>` column names.

## `projplan.timehandling`

| Before                              | After |
|-------------------------------------|-------|
| `Datehandler`                       | `DateHandler` |
| `Datehandler.asStr`                 | `DateHandler.as_str` |
| `Datehandler.asDtDatetime`          | `DateHandler.as_datetime` (was broken: raised `AttributeError`) |
| `Datehandler.asPdTimestamp`         | `DateHandler.as_timestamp` |
| `Timeline(timelineStart=, timelineEnd=)` | `Timeline(timeline_start=, timeline_end=)` |
| `Timeline.timelineStart`, `.timelineEnd` | `Timeline.timeline_start`, `.timeline_end` |
| `Timeline.timelineLut`              | removed (use `pd.DataFrame(timeline.timeline)`) |

## `projplan.resources`

| Before                                    | After |
|-------------------------------------------|-------|
| `Constraint.infiniteStart()` / `infiniteEnd()` | `Constraint.infinite_start()` / `infinite_end()` |
| `ResourcePool(initParams=)`               | `ResourcePool(init_params=)` |
| `ResourcePool(defaultEfficiency=)`        | `default_efficiency=` |
| `ResourcePool(defaultResources=)`         | `default_resources=` (was ignored before) |
| `ResourcePool(defaultParallelizability=)` | `default_parallelizability=` (default `1.0`, was `-1.0`) |
| `ResourcePool(allocateFreeResources=)`    | `allocate_free_resources=` |
| `ResourcePool(yieldUnusedResources=)`     | `yield_unused_resources=` |
| `ResourcePool(timelineStart=, timelineEnd=)` | `timeline_start=`, `timeline_end=` |
| `ResourcePool.nameConstraint` / `namePriority` / `nameDeadline` | `name_constraint` / `name_priority` / `name_deadline` |
| `ResourcePool.allocateFreeResources` etc. (read-only properties) | plain attributes `allocate_free_resources`, `yield_unused_resources`, `color`, `label`, `name` |

The docstring used to mention a `resources` and an `efficiency` argument. They never existed;
use `init_params`.

## `projplan.scenario`

| Before                                    | After |
|-------------------------------------------|-------|
| `Roadmap(vertLines=)`, `.vertLines`       | `vert_lines` |
| `Roadmap(timelineStart=, timelineEnd=)`   | `timeline_start=`, `timeline_end=` |
| `Scenario(planningFilePath=)`             | `planning_file_path=` |
| `Scenario(planningFileBackend=)`           | `planning_file_backend=` |
| `Scenario(resourcePools=)`                | `resource_pools=` |
| `Scenario(resourcePoolsWithTasks=)`       | `resource_pools_with_tasks=` |
| `Scenario(maxResources=)`                 | `max_resources=` |
| `Scenario(showUnusedResources=)`          | removed (was documented, never used) |
| `Scenario.resourcePoolsDict`              | `resource_pools_dict` |
| `Scenario.resourcePoolsWithTasks`         | `resource_pools_with_tasks` |
| `Scenario.scheduleTasks()`                | `schedule_tasks()` |
| `Scenario.backlogs`, `.unusedResources`, `.parallelizability` | removed (internal state of the scheduler) |

`Scenario.roadmap` and `Scenario.tasklist` raise a `RuntimeError` before `schedule_tasks()`
instead of an `AttributeError`.

## `projplan.filehandlers`

The package now exports all backends: `from projplan.filehandlers import CsvRaw, GitlabCsv, MrdCsv`.

| Before                                       | After |
|----------------------------------------------|-------|
| base class `filehandlers`                    | `FileHandler` (abstract) |
| `getDataFileEnding()`                        | `data_file_ending()` |
| `readPlanningFile(path)`                     | `read_planning_file(path)` |
| returns a plain tuple `(taskgroups, tasklist)` | returns `PlanningData(taskgroups, tasklist)`, a named tuple that still unpacks like a tuple |
| `ValueError('planning path is not valid')`   | `FileNotFoundError` |
| `projplan.filehandlers.mrd.csvParse(path)`   | `MrdCsv.read_planning_file(path)`, see below |

**MRD files.** The old `csvParse` could not run (it imported names that did not exist) and
expected a numbered format. The `MrdCsv` backend reads the requirement list in
`example/mrd.csv` instead (`REQ`, `Project`, `<Pool>-Effort`, `Deadline Q`, `Deadline Y`,
`Priority`); see [usage.md](usage.md#mrdcsv-requirement-list). Numbered files are read by
`CsvRaw`.

**CSV parsing.** The raw backend no longer uses a regular expression as column separator. Quoted
fields with commas now work, and numbers like `1.1` are no longer turned into floats.

## `projplan.plotting`

`RoadmapPlot` is now a dataclass: `RoadmapPlot(scenario, *, ...)`. Everything but `scenario`
must be passed by keyword.

| Before                              | After |
|-------------------------------------|-------|
| `RoadmapPlot(scenario=sc, ...)`     | `RoadmapPlot(sc, ...)` or `RoadmapPlot(scenario=sc, ...)` |
| `path=`, `name=`, `dpi=`            | unchanged |
| `tickFreq`                          | `tick_freq` |
| `plotwidth` / `plotheight`          | `plot_width` / `plot_height` |
| `startDate` / `endDate`             | `start_date` / `end_date` (now default to the scenario timeline as `pd.Timestamp`) |
| `stackedMilestones`                 | `stacked_milestones` |
| `milestoneVertSpacing`              | `milestone_vert_spacing` |
| `ylabelOffset`                      | `ylabel_offset` |
| *(shared `ylabelOffset`)*           | `y_milestone_offset` (own setting now) |
| `ytickinterval`                     | `ytick_interval` |
| `showReleasing`                     | `show_releasing` (tuples or `ReleasingStep`) |
| `rollingReleases`                   | `rolling_releases` |
| `extraMilestoneSlots`               | `extra_milestone_slots` |
| `projectRoadmaps`                   | `project_roadmaps` |
| `scenarioRoadmaps`                  | `scenario_roadmaps` |
| `.filename`                         | `.file_name` |
| `.dateToIdx(date)`                  | `.date_to_idx(date)` |
| `.numMilestoneRPs`                  | `.num_milestone_rps` |
| `.milestoneVertSpace`, `.yMax`, `.yMin` | `.milestone_vert_space`, `.y_max`, `.y_min` |
| `plot(save=True, dir="out")`        | `RoadmapPlot(sc, path="out").plot(save=True)`, or `plot()` followed by `save()` |

Before, `dir` created a directory but the file was written to `path`. Now `plot()` returns the
`Figure` and `save()` returns the path of the written file.

The settings that were `kwargs` entries with setters (`plot.tickFreq = ...`) are ordinary
attributes now (`plot.tick_freq = ...`).

## Behavior changes

These fix defects; results of existing scenarios can change.

* **Scheduler.** A task that finished made the scheduler skip the next task of the backlog for
  that day. Fixed, tasks now use all resources of a day.
* **Efficiency below 1.** The remaining work was compared with FTEs rather than FTE-days of
  work, so a task could take many extra days to "converge" to zero. Tasks now finish when their
  work is done.
* **Parallelizability** defaults to `1` instead of `-1`; values of `0` or less are rejected.
* **Milestone deadlines.** A task group only gets a deadline when all its tasks with work for
  the pool are scheduled; it used to get the date of its finished tasks only.
* **Resource pools without `init_params`** use their defaults (`default_resources`, ...) rather
  than `NaN`.
* **Pools from column names.** A pool name may contain hyphens (`Base-Dev`); the suffix
  `-deadline`, `-constraint` is split off instead of removing all hyphens.
* **GitLab export.** The `undetermined` milestone is appended; before, it overwrote the last
  real milestone when it was not in the export. Milestones sort by version number
  (`v2` before `v10`), issues without estimate or labels no longer fail, and the sort is stable.
* **Plot layout.** `y_milestone_offset` no longer follows `ylabel_offset`; milestone rows of
  `scenario_roadmaps` are counted correctly and no longer overlap those of `project_roadmaps`.
  Milestone names are matched completely (`v1.2.0`, not `v1.2.0-rc1`).
* **Plot file names.** Names with path separators or other special characters are rejected
  (`ValueError`); default names derived from the scenario name are sanitised.
* **Figures.** `RoadmapPlot.plot()` no longer creates the figure with `pyplot`. It is a plain
  `matplotlib.figure.Figure`: it is not shown by `plt.show()` and not closed by `plt.close()`.
  Show it with `figure.show()`/in a GUI canvas or save it with `plot.save()`. In notebooks use
  `IPython.display.display(figure)`.
* **Logging.** Scheduling progress is logged to `projplan.scenario` instead of printed.
* **Dates.** `datetime.date` and `pd.Timestamp` are accepted wherever dates are; other types
  raise `TypeError` instead of being silently ignored.

## Removed

* `example/example.ipynb`. It used modules that no longer existed (`projplan.focusareas`,
  `projplan.mrdplotting`). See `example/roadmap.py` for a working replacement.
