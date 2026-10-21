# Copyright (c) 2023-2024 METTLER TOLEDO
# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Plot the resources and the milestones of a scenario as a roadmap."""

from __future__ import annotations

import datetime as dt
import math
import pathlib as pl
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from projplan.labels import TaskgroupColumnLabels
from projplan.scenario import Roadmap, Scenario

_VERSION_PATTERN = re.compile(r"v([1-9]\d*)\.(\d+)\.0")
_SAFE_NAME = re.compile(r"[\w.-]+")
_UNDETERMINED = "undetermined"
EXPORT_FILE_EXTENSION = "png"


class ReleasingStep(NamedTuple):
    """One follow-up label per release, e.g. the date a release goes to customers.

    version_offset_base : Minor (patch for minor releases) version of the label's release.
    patchlevel_offset   : Added to the patch level of the label.
    delay               : Time between the previous label (or the release) and this label.
    vert_line           : Whether to draw a vertical line at the label.
    """

    version_offset_base: int
    patchlevel_offset: int
    delay: pd.DateOffset | pd.Timedelta
    vert_line: bool


@dataclass
class Milestone:
    x: int
    y: float
    label: str
    vert_line: bool
    position: int


def sanitize_file_name(name: str) -> str:
    """Turn a scenario name into a file name: ``"Base 0.5FTE"`` -> ``"base-0.5fte"``."""
    return re.sub(r"[^\w.-]+", "-", name.strip()).strip("-.").lower() or "roadmap"


@dataclass
class RoadmapPlot:
    """Draw a scenario as stacked area chart of the FTEs with the milestones below.

    Attributes
    ----------
    scenario                : The scenario to plot, it must have been scheduled.
    path                    : Directory the plot is saved in, defaults to the current directory.
    name                    : File name (without extension), defaults to the scenario name.
    tick_freq               : pandas frequency of the x ticks, defaults to quarter ends.
    plot_width, plot_height : Figure size in inches.
    dpi                     : Resolution of the figure.
    start_date, end_date    : Visible range, defaults to the timeline of the scenario.
    stacked_milestones      : Number of milestone label rows per resource pool.
    milestone_vert_spacing  : Height of a milestone label row in FTEs.
    ylabel_offset           : Distance of the FTE label from the y axis (in days).
    y_milestone_offset      : Distance of the milestone row names from the y axis (in days).
    ytick_interval          : Distance between y ticks.
    show_releasing          : :class:`ReleasingStep` s to show for every ``vX.Y.0`` milestone.
    rolling_releases        : Interval of further major releases, derived from the last release.
    extra_milestone_slots   : Empty milestone rows to reserve below the plot.
    project_roadmaps        : Further roadmaps drawn as milestone rows.
    scenario_roadmaps       : Further scenarios whose milestones are drawn as milestone rows.
    """

    scenario: Scenario
    path: pl.Path | str | None = None
    name: str | None = None
    tick_freq: str = "QE"
    plot_width: float = 25
    plot_height: float = 6
    dpi: int = 100
    start_date: str | dt.date | pd.Timestamp | None = None
    end_date: str | dt.date | pd.Timestamp | None = None
    stacked_milestones: int = 4
    milestone_vert_spacing: float = 1
    ylabel_offset: int = 30
    y_milestone_offset: int = 10
    ytick_interval: int = 2
    show_releasing: Sequence[ReleasingStep | tuple[int, int, pd.DateOffset, bool]] = ()
    rolling_releases: pd.DateOffset | None = None
    extra_milestone_slots: int = 0
    project_roadmaps: Sequence[Roadmap] = field(default_factory=list)
    scenario_roadmaps: Sequence[Scenario] = field(default_factory=list)
    figure: Figure | None = field(default=None, init=False, repr=False)
    axes: Axes | None = field(default=None, init=False, repr=False)

    # -- derived settings ------------------------------------------------------------------

    @property
    def directory(self) -> pl.Path:
        return pl.Path.cwd() if self.path is None else pl.Path(self.path)

    @property
    def file_name(self) -> str:
        """Name of the plot file, without directory."""
        stem = sanitize_file_name(self.scenario.name) if self.name is None else self.name
        if not _SAFE_NAME.fullmatch(stem) or stem in {".", ".."}:
            raise ValueError(
                f"Invalid plot name {stem!r}: use letters, digits, '_', '-' and '.' only."
            )
        return f"{stem}.{EXPORT_FILE_EXTENSION}"

    @property
    def filepath(self) -> pl.Path:
        return self.directory / self.file_name

    @property
    def _start(self) -> pd.Timestamp:
        return pd.Timestamp(
            self.scenario.timeline_start if self.start_date is None else self.start_date
        )

    @property
    def _end(self) -> pd.Timestamp:
        return pd.Timestamp(self.scenario.timeline_end if self.end_date is None else self.end_date)

    @property
    def num_milestone_rps(self) -> int:
        """Number of milestone rows below the x axis."""
        scenarios = [self.scenario, *self.scenario_roadmaps]
        return (
            sum(len(scenario.resource_pools_with_tasks) for scenario in scenarios)
            + self.extra_milestone_slots
            + len(self.project_roadmaps)
        )

    @property
    def milestone_vert_space(self) -> float:
        return self.stacked_milestones * self.milestone_vert_spacing

    @property
    def y_max(self) -> float:
        return float(self.scenario.roadmap.sum(axis=1).max())

    @property
    def y_min(self) -> float:
        return -(self.num_milestone_rps * self.milestone_vert_space)

    # -- helpers ---------------------------------------------------------------------------

    def date_to_idx(self, date: str | dt.date | pd.Timestamp) -> int:
        """Position of ``date`` on the x axis (days since the start of the timeline)."""
        timestamp = pd.Timestamp(date).normalize()
        try:
            return int(self.scenario.roadmap.index.get_loc(timestamp))  # type: ignore[arg-type]
        except KeyError:
            raise ValueError(
                f"Date {timestamp:%Y-%m-%d} is outside the timeline of "
                f"scenario {self.scenario.name!r}."
            ) from None

    def _generate_ticks(self) -> tuple[list[int], list[str]]:
        ticks = pd.date_range(start=self._start, end=self._end, freq=self.tick_freq)
        indices = [0, *[self.date_to_idx(tick) for tick in ticks]]
        labels = ["", *[f"Q{tick.quarter}-{tick:%y}" for tick in ticks]]
        return indices, labels

    # -- plotting --------------------------------------------------------------------------

    def plot(self, save: bool = False) -> Figure:
        """Draw the roadmap, optionally save it to :attr:`filepath`, and return the figure."""
        scenario = self.scenario
        x_start, x_end = self.date_to_idx(self._start), self.date_to_idx(self._end)
        to_plot = scenario.roadmap.set_axis(
            [rp.label for rp in scenario.resource_pools], axis=1
        ).reset_index(drop=True)

        # Not created through pyplot: the figure does not outlive the plot object and can be
        # embedded into a GUI as well as saved to a file.
        self.figure = Figure(figsize=(self.plot_width, self.plot_height), dpi=self.dpi)
        self.axes = self.figure.subplots(1, 1)
        axes = self.axes
        to_plot.plot.area(cmap=scenario.colormap, ax=axes)
        axes.legend(bbox_to_anchor=(1, 1), loc="upper left", fontsize=15)
        axes.set_xlim((x_start, x_end))

        indices, labels = self._generate_ticks()
        axes.set_xticks(ticks=indices, labels=labels, fontsize=15)

        # Draw horizontal separating lines
        for idx in range(self.num_milestone_rps):
            axes.hlines(
                xmin=x_start,
                xmax=x_end,
                y=[-idx * self.milestone_vert_space],
                colors="black",
                linewidths=0.25,
                linestyles="dashed",
            )

        # Draw the milestones of all scenarios, then of the project roadmaps.
        row = 0
        for sc in [scenario, *self.scenario_roadmaps]:
            for pool_name in sc.resource_pools_with_tasks:
                rp = sc.resource_pools_dict[pool_name]
                self._plot_milestones(
                    sc,
                    row,
                    rp.name_deadline,
                    pool_name,
                    sc.colordict[pool_name],
                    show_releasing=len(self.show_releasing) > 0,
                )
                row += 1
        for roadmap in self.project_roadmaps:
            self._plot_milestones(roadmap, row, roadmap.name, roadmap.name, roadmap.color, False)
            row += 1

        axes.hlines(xmin=x_start, xmax=x_end, y=0, colors="black", linewidths=0.75)
        axes.set_ylim((self.y_min, self.y_max))
        axes.set_ylabel("")
        yticks = list(range(0, math.ceil(self.y_max) + 1, self.ytick_interval))
        axes.set_yticks(ticks=yticks, labels=[str(tick) for tick in yticks], fontsize=15)
        axes.text(
            x_start - self.ylabel_offset,
            self.y_max / 2,
            "FTE",
            rotation=0,
            fontsize=25,
            verticalalignment="center",
            horizontalalignment="right",
        )
        if save:
            self.save()
        return self.figure

    def save(self) -> pl.Path:
        """Save the plotted figure to :attr:`filepath` and return the path."""
        if self.figure is None:
            raise RuntimeError("Call plot() before save().")
        directory = self.directory
        directory.mkdir(parents=True, exist_ok=True)
        filepath = self.filepath
        if filepath.resolve().parent != directory.resolve():  # defence in depth
            raise ValueError(f"Refusing to write outside of {str(directory)!r}.")
        self.figure.savefig(filepath)
        return filepath

    def _plot_milestones(
        self,
        roadmap: Roadmap,
        row: int,
        deadline_col: str,
        row_name: str,
        color: str,
        show_releasing: bool,
    ) -> None:
        if self.axes is None:
            raise RuntimeError("Call plot() to draw milestones.")
        axes = self.axes
        row_top = -(row * self.milestone_vert_space)
        row_bottom = row_top - self.milestone_vert_space
        grid = [
            row_top - self.milestone_vert_spacing * 0.5 - self.milestone_vert_spacing * idx
            for idx in range(self.stacked_milestones)
        ]
        for milestone in self._milestone_parameters(
            roadmap.taskgroups, deadline_col, grid, show_releasing
        ):
            axes.scatter(x=milestone.x, y=milestone.y, marker="D", color=color)
            axes.annotate(
                milestone.label,
                xy=(milestone.x, milestone.y),
                xytext=(10, np.sign(milestone.y) * 3),
                textcoords="offset points",
                horizontalalignment="left",
                verticalalignment="center",
                fontsize=15,
            )
            if milestone.vert_line and roadmap.vert_lines:
                # White background line below the dashed colour indicator line.
                axes.vlines(milestone.x, self.y_min, self.y_max, color="white", linestyles="solid")
                axes.vlines(milestone.x, self.y_min, self.y_max, color=color, linestyles="dashed")
        axes.text(
            self.date_to_idx(self._start) - self.y_milestone_offset,
            (row_bottom - row_top) / 2 + row_top,
            row_name,
            rotation=0,
            fontsize=15,
            verticalalignment="center",
            horizontalalignment="right",
        )

    def _rolling_release_entries(
        self, entries: list[tuple[str, pd.Timestamp]]
    ) -> list[tuple[str, pd.Timestamp]]:
        """Extend the milestones by future major releases every ``rolling_releases``."""
        if self.rolling_releases is None or len(entries) < 2:
            return entries
        # The last milestone is the backlog, the one before it the latest release.
        last_name, last_date = entries[-2]
        numbers = [int(num) for num in re.findall(r"\d+", last_name)]
        if len(numbers) < 3:
            raise ValueError(f"Cannot derive rolling releases from milestone {last_name!r}.")
        extended = list(entries)
        date = last_date + self.rolling_releases
        while date < self._end:
            numbers[0] += 1
            extended.append((f"v{numbers[0]}.{numbers[1]}.{numbers[2]}", date))
            date = date + self.rolling_releases
        return extended

    def _milestone_parameters(
        self,
        taskgroups: pd.DataFrame,
        deadline_col: str,
        grid: list[float],
        show_releasing: bool,
    ) -> list[Milestone]:
        entries = [
            (str(row[TaskgroupColumnLabels.GROUP_NAME]), pd.Timestamp(row[deadline_col]))
            for _, row in taskgroups.iterrows()
            if not (isinstance(row[deadline_col], str) and row[deadline_col] == "")
            and not pd.isna(row[deadline_col])
        ]
        entries = self._rolling_release_entries(entries)

        milestones: list[Milestone] = []
        for name, date in entries:
            release = _VERSION_PATTERN.fullmatch(name)
            if show_releasing and release:
                major, minor = int(release.group(1)), int(release.group(2))
                release_date = date
                for level, step in enumerate(self.show_releasing):
                    base, patch_offset, delay, vert_line = step
                    release_date = release_date + delay
                    if base != 0 or patch_offset != 0:
                        if minor == 0:  # increasing major version
                            label_version = (major - 1, base, 0)
                        else:  # increasing minor version
                            label_version = (major, minor - 1, base)
                    else:
                        label_version = (major, minor, base)
                    label = "v{}.{}.{}".format(*label_version[:2], label_version[2] + patch_offset)
                    milestones.append(
                        Milestone(
                            self.date_to_idx(release_date), grid[level], label, vert_line, level
                        )
                    )
            elif name.startswith(_UNDETERMINED):
                # Do not plot the undetermined milestone (this is the backlog and most likely
                # nobody cares how much is in the backlog)
                continue
            else:
                position = (milestones[-1].position + 1) % len(grid) if milestones else 0
                milestones.append(
                    Milestone(self.date_to_idx(date), grid[position], name, True, position)
                )
        return milestones
