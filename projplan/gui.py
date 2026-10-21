# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""A small tkinter front end: choose a planning file, edit the resource pools, plot, export."""

from __future__ import annotations

import logging
import pathlib as pl
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

from projplan.labels import TasklistColumnLabels
from projplan.plotting import RoadmapPlot
from projplan.project import (
    BACKENDS,
    PoolSpan,
    PoolSpec,
    build_scenario,
    check_pools,
    load_pools,
    save_pools,
)
from projplan.scenario import Scenario

logger = logging.getLogger(__name__)

APP_TITLE = "projplan"
PLOT_FILE_TYPES = (("PNG image", "*.png"), ("SVG image", "*.svg"), ("PDF document", "*.pdf"))
EXPORT_DPI = 150
EXPORT_PLOT_SIZE = (25, 6)  # inches, same as the default of RoadmapPlot
PREVIEW_PLOT_SIZE = (10, 6)  # inches, the canvas rescales the figure to the window
DAYS_PER_QUARTER = 91.3
INCHES_PER_TICK_LABEL = 1.8
INCHES_FOR_FTE_LABEL = 1.1


def make_plot(scenario: Scenario, width: float, height: float) -> RoadmapPlot:
    """Create a plot whose ticks and labels stay readable at ``width`` inches.

    The defaults of :class:`RoadmapPlot` suit a wide figure; offsets are measured in days
    and tick labels must not overlap, so both depend on the width and on the timeline length.
    """
    span_days = max(
        (pd.Timestamp(scenario.timeline_end) - pd.Timestamp(scenario.timeline_start)).days, 1
    )
    quarters = span_days / DAYS_PER_QUARTER
    fitting = max(width / INCHES_PER_TICK_LABEL, 1)
    step = next((n for n in (1, 2, 4) if quarters <= n * fitting), 4)
    return RoadmapPlot(
        scenario,
        plot_width=width,
        plot_height=height,
        tick_freq="QE" if step == 1 else f"{step}QE",
        ylabel_offset=int(span_days * INCHES_FOR_FTE_LABEL / width),
    )


def _float(text: str, what: str) -> float:
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"{what} must be a number.") from None


class PoolDialog(tk.Toplevel):
    """Modal dialog to edit one resource pool; ``result`` is the new spec or ``None``."""

    def __init__(self, parent: tk.Tk, spec: PoolSpec | None = None) -> None:
        super().__init__(parent)
        self.title("Resource pool" if spec is None else f"Resource pool {spec.name}")
        self.transient(parent)
        self.resizable(False, False)
        self.result: PoolSpec | None = None
        is_new = spec is None
        # A new pool starts from these form defaults; an empty name is not a valid PoolSpec.
        spec = spec or PoolSpec(name="new", color="#1f77b4", resources=1.0)
        self._spans: list[PoolSpan] = list(spec.spans)

        self.name = tk.StringVar(self, "" if is_new else spec.name)
        self.color = tk.StringVar(self, spec.color)
        self.resources = tk.StringVar(self, f"{spec.resources:g}")
        self.efficiency = tk.StringVar(self, f"{spec.efficiency:g}")
        self.parallelizability = tk.StringVar(self, f"{spec.parallelizability:g}")
        self.has_tasks = tk.BooleanVar(self, spec.has_tasks)
        self.allocate = tk.BooleanVar(self, spec.allocate_free_resources)

        frame = ttk.Frame(self, padding=10)
        frame.grid(sticky="nsew")
        ttk.Label(frame, text="Name").grid(row=0, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.name, width=24).grid(row=0, column=1, sticky="ew")

        ttk.Label(frame, text="Colour").grid(row=1, column=0, sticky="w")
        color_row = ttk.Frame(frame)
        color_row.grid(row=1, column=1, sticky="ew")
        self._swatch = tk.Label(color_row, width=3, relief="sunken")
        self._swatch.pack(side="left")
        ttk.Entry(color_row, textvariable=self.color, width=9).pack(side="left", padx=4)
        ttk.Button(color_row, text="Pick...", command=self._pick_color).pack(side="left")
        self.color.trace_add("write", lambda *_: self._update_swatch())
        self._update_swatch()

        for row, (label, variable) in enumerate(
            [
                ("FTEs", self.resources),
                ("Efficiency", self.efficiency),
                ("Parallelizability", self.parallelizability),
            ],
            start=2,
        ):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w")
            ttk.Entry(frame, textvariable=variable, width=10).grid(row=row, column=1, sticky="w")
        ttk.Label(
            frame,
            text="These values apply every day, unless time spans are defined below.",
            foreground="gray40",
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(2, 8))

        ttk.Checkbutton(
            frame, text="Works on the tasks of the planning file", variable=self.has_tasks
        ).grid(row=6, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(
            frame, text="Takes over free FTEs (needs 'Max. FTEs')", variable=self.allocate
        ).grid(row=7, column=0, columnspan=2, sticky="w")

        spans_box = ttk.LabelFrame(frame, text="Time spans (optional)", padding=6)
        spans_box.grid(row=8, column=0, columnspan=2, sticky="ew", pady=8)
        columns = ("start", "end", "efficiency", "resources", "parallelizability")
        headings = ("Start", "End", "Efficiency", "FTEs", "Parallel.")
        self.span_tree = ttk.Treeview(spans_box, columns=columns, show="headings", height=4)
        for column, heading in zip(columns, headings, strict=True):
            self.span_tree.heading(column, text=heading)
            self.span_tree.column(column, width=85, anchor="center")
        self.span_tree.grid(row=0, column=0, columnspan=5, sticky="ew")
        self._span_vars = [tk.StringVar(self, value) for value in ("", "", "1", "1", "1")]
        for position, variable in enumerate(self._span_vars):
            ttk.Entry(spans_box, textvariable=variable, width=11).grid(
                row=1, column=position, pady=4
            )
        ttk.Label(
            spans_box, text="Dates as YYYY-MM-DD, empty start or end: open.", foreground="gray40"
        ).grid(row=2, column=0, columnspan=5, sticky="w")
        ttk.Button(spans_box, text="Add span", command=self._add_span).grid(row=3, column=0, pady=4)
        ttk.Button(spans_box, text="Remove selected", command=self._remove_span).grid(
            row=3, column=1, columnspan=2, pady=4
        )
        self._refresh_spans()

        buttons = ttk.Frame(frame)
        buttons.grid(row=9, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text="OK", command=self._ok).pack(side="left", padx=4)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left")
        self.bind("<Escape>", lambda _event: self.destroy())
        self.grab_set()

    def _update_swatch(self) -> None:
        try:
            self._swatch.configure(background=self.color.get())
        except tk.TclError:  # half-typed colour
            self._swatch.configure(background=self.cget("background"))

    def _pick_color(self) -> None:
        _, chosen = colorchooser.askcolor(color=self.color.get(), parent=self)
        if chosen:
            self.color.set(chosen)

    def _refresh_spans(self) -> None:
        self.span_tree.delete(*self.span_tree.get_children())
        for span in self._spans:
            self.span_tree.insert(
                "",
                "end",
                values=(
                    span.start or "",
                    span.end or "",
                    f"{span.efficiency:g}",
                    f"{span.resources:g}",
                    f"{span.parallelizability:g}",
                ),
            )

    def read_span(self) -> PoolSpan:
        start, end, efficiency, resources, parallelizability = (v.get() for v in self._span_vars)
        return PoolSpan(
            start=start.strip() or None,
            end=end.strip() or None,
            efficiency=_float(efficiency, "Efficiency"),
            resources=_float(resources, "FTEs"),
            parallelizability=_float(parallelizability, "Parallelizability"),
        )

    def _add_span(self) -> None:
        try:
            self._spans.append(self.read_span())
        except ValueError as error:
            messagebox.showerror(APP_TITLE, str(error), parent=self)
            return
        self._refresh_spans()

    def _remove_span(self) -> None:
        for item in self.span_tree.selection():
            del self._spans[self.span_tree.index(item)]
        self._refresh_spans()

    def read_spec(self) -> PoolSpec:
        """Build the pool from the form, raises ``ValueError`` if it is invalid."""
        return PoolSpec(
            name=self.name.get(),
            color=self.color.get().strip(),
            resources=_float(self.resources.get(), "FTEs"),
            efficiency=_float(self.efficiency.get(), "Efficiency"),
            parallelizability=_float(self.parallelizability.get(), "Parallelizability"),
            has_tasks=self.has_tasks.get(),
            allocate_free_resources=self.allocate.get(),
            spans=list(self._spans),
        )

    def _ok(self) -> None:
        try:
            self.result = self.read_spec()
        except ValueError as error:
            messagebox.showerror(APP_TITLE, str(error), parent=self)
            return
        self.destroy()


class App:
    """The main window."""

    POOL_COLUMNS = (
        ("name", "Pool", 110),
        ("color", "Colour", 70),
        ("resources", "FTEs", 60),
        ("efficiency", "Effic.", 50),
        ("parallelizability", "Parall.", 50),
        ("has_tasks", "Tasks", 45),
        ("allocate", "Alloc.", 45),
    )

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title(APP_TITLE)
        root.geometry("1400x700")
        self.pools: list[PoolSpec] = []
        self.scenario: Scenario | None = None
        self._canvas: FigureCanvasTkAgg | None = None
        self._toolbar: NavigationToolbar2Tk | None = None

        today = pd.Timestamp.today()
        self.planning_file = tk.StringVar(root)
        self.backend = tk.StringVar(root, next(iter(BACKENDS)))
        self.name = tk.StringVar(root, "Scenario")
        self.timeline_start = tk.StringVar(root, f"{today.year}-01-01")
        self.timeline_end = tk.StringVar(root, f"{today.year + 5}-12-31")
        self.max_resources = tk.StringVar(root)
        self.status = tk.StringVar(root, "Choose a planning file and define the resource pools.")
        self._build_widgets()

    # -- widgets ---------------------------------------------------------------------------

    def _build_widgets(self) -> None:
        paned = ttk.PanedWindow(self.root, orient="horizontal")
        paned.pack(fill="both", expand=True)
        left = ttk.Frame(paned, padding=8)
        self.plot_frame = ttk.Frame(paned)
        paned.add(left, weight=0)
        paned.add(self.plot_frame, weight=1)

        planning = ttk.LabelFrame(left, text="Planning file", padding=6)
        planning.pack(fill="x")
        ttk.Entry(planning, textvariable=self.planning_file, width=40).grid(
            row=0, column=0, sticky="ew"
        )
        ttk.Button(planning, text="Browse...", command=self.choose_planning_file).grid(
            row=0, column=1, padx=(4, 0)
        )
        ttk.Label(planning, text="Format").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(
            planning, textvariable=self.backend, values=list(BACKENDS), state="readonly"
        ).grid(row=2, column=0, columnspan=2, sticky="ew")
        planning.columnconfigure(0, weight=1)

        timeline = ttk.LabelFrame(left, text="Scenario", padding=6)
        timeline.pack(fill="x", pady=8)
        for row, (label, variable) in enumerate(
            [
                ("Name", self.name),
                ("Timeline start", self.timeline_start),
                ("Timeline end", self.timeline_end),
                ("Max. FTEs (optional)", self.max_resources),
            ]
        ):
            ttk.Label(timeline, text=label).grid(row=row, column=0, sticky="w")
            ttk.Entry(timeline, textvariable=variable, width=22).grid(
                row=row, column=1, sticky="ew", padx=(8, 0), pady=1
            )
        timeline.columnconfigure(1, weight=1)

        pools = ttk.LabelFrame(left, text="Resource pools", padding=6)
        pools.pack(fill="both", expand=True)
        self.pool_tree = ttk.Treeview(
            pools, columns=[c for c, _, _ in self.POOL_COLUMNS], show="headings", height=8
        )
        for column, heading, width in self.POOL_COLUMNS:
            self.pool_tree.heading(column, text=heading)
            self.pool_tree.column(column, width=width, anchor="w" if column == "name" else "center")
        self.pool_tree.pack(fill="both", expand=True)
        self.pool_tree.bind("<Double-1>", lambda _event: self.edit_pool())
        row1 = ttk.Frame(pools)
        row1.pack(fill="x", pady=(6, 0))
        for text, command in [
            ("Add...", self.add_pool),
            ("Edit...", self.edit_pool),
            ("Remove", self.remove_pool),
            ("Up", lambda: self.move_pool(-1)),
            ("Down", lambda: self.move_pool(1)),
        ]:
            ttk.Button(row1, text=text, command=command, width=8).pack(side="left", padx=(0, 2))
        row2 = ttk.Frame(pools)
        row2.pack(fill="x", pady=(4, 0))
        ttk.Button(row2, text="Import JSON...", command=self.import_pools_dialog).pack(
            side="left", padx=(0, 4)
        )
        ttk.Button(row2, text="Export JSON...", command=self.export_pools_dialog).pack(side="left")

        actions = ttk.Frame(left)
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="Generate plot", command=self.generate).pack(fill="x")
        exports = ttk.Frame(actions)
        exports.pack(fill="x", pady=(4, 0))
        for text, command in [
            ("Export plot...", self.export_plot_dialog),
            ("Tasks CSV...", lambda: self.export_table_dialog("tasks")),
            ("Milestones CSV...", lambda: self.export_table_dialog("milestones")),
        ]:
            ttk.Button(exports, text=text, command=command).pack(side="left", padx=(0, 2))
        ttk.Label(left, textvariable=self.status, wraplength=380, foreground="gray25").pack(
            fill="x", pady=(8, 0)
        )

    # -- helpers ---------------------------------------------------------------------------

    def show_error(self, message: str) -> None:
        self.status.set(message)
        messagebox.showerror(APP_TITLE, message, parent=self.root)

    def refresh_pools(self) -> None:
        self.pool_tree.delete(*self.pool_tree.get_children())
        for pool in self.pools:
            resources = f"{len(pool.spans)} spans" if pool.spans else f"{pool.resources:g}"
            self.pool_tree.insert(
                "",
                "end",
                values=(
                    pool.name,
                    pool.color,
                    resources,
                    "-" if pool.spans else f"{pool.efficiency:g}",
                    "-" if pool.spans else f"{pool.parallelizability:g}",
                    "yes" if pool.has_tasks else "",
                    "yes" if pool.allocate_free_resources else "",
                ),
            )

    def _selected(self) -> int | None:
        selection = self.pool_tree.selection()
        return self.pool_tree.index(selection[0]) if selection else None

    def _select(self, index: int) -> None:
        children = self.pool_tree.get_children()
        if 0 <= index < len(children):
            self.pool_tree.selection_set(children[index])

    # -- pool table ------------------------------------------------------------------------

    def set_pools(self, pools: list[PoolSpec]) -> None:
        """Replace the pool table; raises ``ValueError`` if the names are not unique."""
        check_pools(pools)
        self.pools = list(pools)
        self.refresh_pools()

    def _edit(self, spec: PoolSpec | None) -> PoolSpec | None:
        dialog = PoolDialog(self.root, spec)
        self.root.wait_window(dialog)
        return dialog.result

    def add_pool(self) -> None:
        pool = self._edit(None)
        if pool is not None:
            self._store_pool(None, pool)

    def edit_pool(self) -> None:
        index = self._selected()
        if index is None:
            self.status.set("Select a pool first.")
            return
        pool = self._edit(self.pools[index])
        if pool is not None:
            self._store_pool(index, pool)

    def _store_pool(self, index: int | None, pool: PoolSpec) -> None:
        pools = list(self.pools)
        if index is None:
            pools.append(pool)
            index = len(pools) - 1
        else:
            pools[index] = pool
        try:
            self.set_pools(pools)
        except ValueError as error:
            self.show_error(str(error))
            return
        self._select(index)

    def remove_pool(self) -> None:
        index = self._selected()
        if index is not None:
            del self.pools[index]
            self.refresh_pools()
            self._select(min(index, len(self.pools) - 1))

    def move_pool(self, offset: int) -> None:
        index = self._selected()
        if index is None or not 0 <= index + offset < len(self.pools):
            return
        self.pools[index], self.pools[index + offset] = (
            self.pools[index + offset],
            self.pools[index],
        )
        self.refresh_pools()
        self._select(index + offset)

    def import_pools(self, path: str | pl.Path) -> None:
        """Replace the pool table by the pools of a JSON file."""
        try:
            self.set_pools(load_pools(path))
        except (OSError, ValueError) as error:
            self.show_error(f"Cannot import {pl.Path(path).name}: {error}")
            return
        self.status.set(f"Imported {len(self.pools)} pools from {pl.Path(path).name}.")

    def export_pools(self, path: str | pl.Path) -> None:
        """Write the pool table to a JSON file."""
        try:
            save_pools(self.pools, path)
        except (OSError, ValueError) as error:
            self.show_error(f"Cannot export the pools: {error}")
            return
        self.status.set(f"Exported {len(self.pools)} pools to {pl.Path(path).name}.")

    def import_pools_dialog(self) -> None:
        if self.pools and not messagebox.askokcancel(
            APP_TITLE, "Replace the current pools by the ones from the file?", parent=self.root
        ):
            return
        path = filedialog.askopenfilename(
            parent=self.root, filetypes=(("JSON", "*.json"), ("All files", "*"))
        )
        if path:
            self.import_pools(path)

    def export_pools_dialog(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.root,
            defaultextension=".json",
            initialfile="pools.json",
            filetypes=(("JSON", "*.json"),),
        )
        if path:
            self.export_pools(path)

    # -- planning and plot -----------------------------------------------------------------

    def choose_planning_file(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root, filetypes=(("CSV", "*.csv"), ("All files", "*"))
        )
        if path:
            self.planning_file.set(path)

    def _max_resources(self) -> float | None:
        text = self.max_resources.get().strip()
        return _float(text, "Max. FTEs") if text else None

    def create_scenario(self) -> Scenario:
        """Build and schedule the scenario from the form; raises on invalid input."""
        scenario = build_scenario(
            self.planning_file.get(),
            self.backend.get(),
            self.pools,
            timeline_start=self.timeline_start.get(),
            timeline_end=self.timeline_end.get(),
            max_resources=self._max_resources(),
            name=self.name.get(),
        )
        scenario.schedule_tasks()
        return scenario

    def generate(self) -> None:
        """Schedule the scenario and show the roadmap plot."""
        try:
            scenario = self.create_scenario()
            width, height = PREVIEW_PLOT_SIZE
            plot = make_plot(scenario, width, height)
            figure = plot.plot()
            figure.set_layout_engine("tight")
        except Exception as error:
            logger.exception("Generating the plot failed")
            self.show_error(f"{type(error).__name__}: {error}")
            return
        self.scenario = scenario
        self._show_figure(figure)
        unscheduled = self._unscheduled_tasks(scenario)
        self.status.set(
            "Plot generated."
            + (f" {unscheduled} tasks do not fit into the timeline." if unscheduled else "")
        )

    @staticmethod
    def _unscheduled_tasks(scenario: Scenario) -> int:
        count = 0
        for name in scenario.resource_pools_with_tasks:
            pool = scenario.resource_pools_dict[name]
            tasks = scenario.tasklist
            count += int(((tasks[name] != 0) & (tasks[pool.name_deadline] == "")).sum())
        return count

    def _show_figure(self, figure: object) -> None:
        for widget in self.plot_frame.winfo_children():
            widget.destroy()
        self._canvas = FigureCanvasTkAgg(figure, master=self.plot_frame)
        self._toolbar = NavigationToolbar2Tk(self._canvas, self.plot_frame, pack_toolbar=False)
        self._toolbar.pack(side="bottom", fill="x")
        self._canvas.get_tk_widget().pack(side="top", fill="both", expand=True)
        self._canvas.draw()

    # -- exports ---------------------------------------------------------------------------

    def _require_scenario(self) -> Scenario | None:
        if self.scenario is None:
            self.show_error("Generate the plot first.")
        return self.scenario

    def export_plot(self, path: str | pl.Path) -> None:
        """Save the roadmap as PNG, SVG or PDF, chosen by the file extension."""
        scenario = self._require_scenario()
        if scenario is None:
            return
        file = pl.Path(path)
        if file.suffix.lower() not in {".png", ".svg", ".pdf"}:
            self.show_error("Please use the file extension .png, .svg or .pdf.")
            return
        try:
            width, height = EXPORT_PLOT_SIZE
            plot = make_plot(scenario, width, height)
            figure = plot.plot()
            figure.savefig(file, dpi=EXPORT_DPI, bbox_inches="tight")
        except Exception as error:
            logger.exception("Exporting the plot failed")
            self.show_error(f"Cannot export the plot: {error}")
            return
        self.status.set(f"Saved {file.name}.")

    def export_table(self, kind: str, path: str | pl.Path) -> None:
        """Write the scheduled ``tasks`` or ``milestones`` as CSV."""
        scenario = self._require_scenario()
        if scenario is None:
            return
        table = scenario.tasklist if kind == "tasks" else scenario.taskgroups
        try:
            if kind == "tasks":
                table.to_csv(path, index=False)
            else:
                table.to_csv(path, index_label=TasklistColumnLabels.TASK_GROUP_IDX)
        except OSError as error:
            self.show_error(f"Cannot write {pl.Path(path).name}: {error}")
            return
        self.status.set(f"Saved {pl.Path(path).name}.")

    def export_plot_dialog(self) -> None:
        if self._require_scenario() is None:
            return
        path = filedialog.asksaveasfilename(
            parent=self.root,
            defaultextension=".png",
            initialfile="roadmap.png",
            filetypes=PLOT_FILE_TYPES,
        )
        if path:
            self.export_plot(path)

    def export_table_dialog(self, kind: str) -> None:
        if self._require_scenario() is None:
            return
        path = filedialog.asksaveasfilename(
            parent=self.root,
            defaultextension=".csv",
            initialfile=f"{kind}.csv",
            filetypes=(("CSV", "*.csv"),),
        )
        if path:
            self.export_table(kind, path)


def main() -> None:
    """Open the window."""
    logging.basicConfig(level=logging.INFO)
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise SystemExit(f"Cannot open a window: {error}") from None
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
