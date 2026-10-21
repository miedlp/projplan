# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

import json
import pathlib as pl
import time

import matplotlib.pyplot as plt
import pandas as pd
import pytest

tk = pytest.importorskip("tkinter")

from projplan.gui import App, PoolDialog, make_plot  # noqa: E402
from projplan.project import PoolSpan, PoolSpec  # noqa: E402

EXAMPLE = pl.Path(__file__).parent.parent / "example"


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    window.withdraw()
    yield window
    window.destroy()
    plt.close("all")


@pytest.fixture
def app(root, monkeypatch):
    application = App(root)
    application.errors = []
    monkeypatch.setattr(application, "show_error", application.errors.append)
    return application


def prepare(app):
    app.import_pools(EXAMPLE / "pools.json")
    app.planning_file.set(str(EXAMPLE / "mrd.csv"))
    app.backend.set("Requirement list (MRD)")
    app.timeline_start.set("2024-01-01")
    app.timeline_end.set("2029-12-31")


def table(app):
    return [app.pool_tree.item(item, "values") for item in app.pool_tree.get_children()]


def test_import_fills_the_table(app):
    prepare(app)
    assert [row[0] for row in table(app)] == ["Admin", "Proj1", "Proj2"]
    assert table(app)[1][2] == "2 spans"
    assert table(app)[0][2:5] == ("1", "1", "1")
    assert "Imported 3 pools" in app.status.get()


def test_export_and_reimport_pools(app, tmp_path):
    prepare(app)
    app.export_pools(tmp_path / "out.json")
    original = app.pools
    app.set_pools([])
    assert table(app) == []
    app.import_pools(tmp_path / "out.json")
    assert app.pools == original
    assert json.loads((tmp_path / "out.json").read_text())["version"] == 1


def test_import_errors_are_reported(app, tmp_path):
    prepare(app)
    before = list(app.pools)
    bad = tmp_path / "bad.json"
    bad.write_text('{"version": 1, "pools": [{"name": "a", "color": "red"}]}')
    app.import_pools(bad)
    app.import_pools(tmp_path / "missing.json")
    assert len(app.errors) == 2
    assert "Colour" in app.errors[0]
    assert app.pools == before  # a failed import keeps the table


def test_export_without_pools_still_works(app, tmp_path):
    app.export_pools(tmp_path / "empty.json")
    assert json.loads((tmp_path / "empty.json").read_text())["pools"] == []


def test_move_and_remove_pools(app):
    prepare(app)
    app._select(0)
    app.move_pool(1)
    assert [p.name for p in app.pools] == ["Proj1", "Admin", "Proj2"]
    app.move_pool(-1)
    app.move_pool(-1)  # already first
    assert [p.name for p in app.pools] == ["Admin", "Proj1", "Proj2"]
    app._select(2)
    app.remove_pool()
    assert [p.name for p in app.pools] == ["Admin", "Proj1"]


def test_store_pool_rejects_duplicates(app):
    prepare(app)
    app._store_pool(None, PoolSpec("admin"))
    assert len(app.pools) == 3
    assert "more than once" in app.errors[0]
    app._store_pool(0, PoolSpec("Administration", resources=2))
    assert app.pools[0].name == "Administration"


def test_generate_and_export(app, tmp_path):
    prepare(app)
    app.generate()
    assert app.errors == []
    assert app.status.get() == "Plot generated."
    assert app.scenario is not None

    app.export_plot(tmp_path / "plot.png")
    app.export_plot(tmp_path / "plot.svg")
    app.export_plot(tmp_path / "plot.pdf")
    assert (tmp_path / "plot.png").read_bytes().startswith(b"\x89PNG")
    assert b"<svg" in (tmp_path / "plot.svg").read_bytes()
    assert (tmp_path / "plot.pdf").read_bytes().startswith(b"%PDF")

    app.export_table("tasks", tmp_path / "tasks.csv")
    app.export_table("milestones", tmp_path / "milestones.csv")
    tasks = pd.read_csv(tmp_path / "tasks.csv")
    milestones = pd.read_csv(tmp_path / "milestones.csv")
    assert len(tasks) == 32
    assert "Proj2-deadline" in tasks.columns
    assert list(milestones["Groupindex"]) == [0, 1, 2, 3]
    assert app.errors == []


def test_export_needs_a_plot_and_a_known_format(app, tmp_path):
    app.export_plot(tmp_path / "plot.png")
    app.export_table("tasks", tmp_path / "tasks.csv")
    assert app.errors == ["Generate the plot first."] * 2
    prepare(app)
    app.generate()
    app.errors.clear()
    app.export_plot(tmp_path / "plot.exe")
    assert "extension" in app.errors[0]
    assert not (tmp_path / "plot.exe").exists()


def test_generate_reports_invalid_input(app):
    app.generate()  # nothing entered
    prepare(app)
    app.planning_file.set("/does/not/exist.csv")
    app.generate()
    app.planning_file.set(str(EXAMPLE / "mrd.csv"))
    app.max_resources.set("many")
    app.generate()
    assert len(app.errors) == 3
    assert "planning file" in app.errors[0]
    assert "does not exist" in app.errors[1]
    assert "Max. FTEs must be a number" in app.errors[2]


def test_unscheduled_tasks_are_reported(app):
    prepare(app)
    app.timeline_end.set("2024-03-31")
    app.generate()
    assert "do not fit into the timeline" in app.status.get()


def test_plot_layout_adapts_to_size_and_timeline(app):
    prepare(app)
    scenario = app.create_scenario()  # 6 years
    narrow, wide = make_plot(scenario, 10, 6), make_plot(scenario, 25, 6)
    assert narrow.tick_freq == "4QE"
    assert wide.tick_freq == "2QE"
    assert narrow.ylabel_offset > wide.ylabel_offset
    scenario.timeline_end = "2024-12-31"
    assert make_plot(scenario, 10, 6).tick_freq == "QE"


def test_pool_dialog_reads_and_validates(root):
    spec = PoolSpec(
        "Dev", "#004494", resources=2, has_tasks=True, spans=[PoolSpan(None, None, 1, 2, 1)]
    )
    dialog = PoolDialog(root, spec)
    try:
        assert dialog.read_spec() == spec
        dialog.name.set("Ops")
        dialog.color.set("#112233")
        dialog.resources.set("1,5")  # decimal comma
        dialog.allocate.set(True)
        read = dialog.read_spec()
        assert (read.name, read.color, read.resources, read.allocate_free_resources) == (
            "Ops",
            "#112233",
            1.5,
            True,
        )

        dialog.efficiency.set("fast")
        with pytest.raises(ValueError, match="Efficiency must be a number"):
            dialog.read_spec()
    finally:
        dialog.destroy()


def test_pool_dialog_spans(root, monkeypatch):
    errors = []
    monkeypatch.setattr("projplan.gui.messagebox.showerror", lambda *a, **k: errors.append(a[1]))
    dialog = PoolDialog(root)
    try:
        for variable, value in zip(
            dialog._span_vars, ["2024-01-01", "2024-06-30", "1", "3", "1"], strict=True
        ):
            variable.set(value)
        dialog._add_span()
        assert len(dialog.span_tree.get_children()) == 1
        dialog._span_vars[0].set("2024-01-01")
        dialog._span_vars[1].set("2023-01-01")  # ends before it starts
        dialog._add_span()
        assert "before it starts" in errors[-1]
        dialog.span_tree.selection_set(dialog.span_tree.get_children()[0])
        dialog._remove_span()
        assert dialog.span_tree.get_children() == ()
        dialog.name.set("Dev")
        assert dialog.read_spec().spans == []
    finally:
        dialog.destroy()


def test_pool_dialog_ok_keeps_invalid_input_open(root, monkeypatch):
    errors = []
    monkeypatch.setattr("projplan.gui.messagebox.showerror", lambda *a, **k: errors.append(a[1]))
    dialog = PoolDialog(root)
    dialog.name.set("")
    dialog._ok()
    assert dialog.result is None
    assert "needs a name" in errors[0]
    dialog.name.set("Dev")
    dialog._ok()
    assert dialog.result is not None
    assert dialog.result.name == "Dev"


# -- editing: changes must not get lost ---------------------------------------------------------


def two_span_spec():
    return PoolSpec(
        "Dev",
        "#004494",
        has_tasks=True,
        spans=[PoolSpan(None, "2024-12-31", 1, 2, 1), PoolSpan("2025-01-01", None, 1, 4, 1)],
    )


def answers(monkeypatch, **replies):
    """Replace message boxes of the GUI by canned answers, record the calls."""
    calls = []
    for name, reply in replies.items():

        def fake(*args, _name=name, _reply=reply, **kwargs):
            calls.append(_name)
            return _reply

        monkeypatch.setattr(f"projplan.gui.messagebox.{name}", fake)
    return calls


def click(window, text):
    from tkinter import ttk

    def buttons(widget):
        for child in widget.winfo_children():
            if isinstance(child, ttk.Button):
                yield child
            yield from buttons(child)

    next(b for b in buttons(window) if b.cget("text") == text).invoke()


def test_edit_pool_through_the_real_dialog(app):
    prepare(app)
    app._select(0)  # Admin

    def user():
        dialog = next(c for c in app.root.winfo_children() if isinstance(c, PoolDialog))
        dialog.name.set("Office")
        dialog.resources.set("2.5")
        dialog.color.set("#123456")
        click(dialog, "OK")

    app.root.after(200, user)
    app.edit_pool()
    assert app.errors == []
    assert (app.pools[0].name, app.pools[0].resources, app.pools[0].color) == (
        "Office",
        2.5,
        "#123456",
    )
    assert table(app)[0][:3] == ("Office", "#123456", "2.5")
    # ... and reopening shows the new values
    dialog = PoolDialog(app.root, app.pools[0])
    try:
        assert (dialog.name.get(), dialog.resources.get()) == ("Office", "2.5")
    finally:
        dialog.destroy()


def test_edit_existing_span(root, monkeypatch):
    answers(monkeypatch, showerror=None)
    dialog = PoolDialog(root, two_span_spec())
    try:
        dialog.span_tree.selection_set(dialog.span_tree.get_children()[1])
        dialog.update()  # processes <<TreeviewSelect>>
        assert [v.get() for v in dialog._span_vars] == ["2025-01-01", "", "1", "4", "1"]
        assert not dialog.has_pending_span_input()
        dialog._span_vars[3].set("6")
        assert dialog.has_pending_span_input()
        dialog._update_span()
        assert [s.resources for s in dialog.read_spec().spans] == [2, 6]
        assert not dialog.has_pending_span_input()  # the fields are cleared
        assert dialog.span_tree.item(dialog.span_tree.get_children()[1], "values")[3] == "6"
    finally:
        dialog.destroy()


def test_constants_are_disabled_while_spans_exist(root):
    dialog = PoolDialog(root, two_span_spec())
    try:
        states = {str(entry.cget("state")) for entry in dialog._constant_entries}
        assert states == {"disabled"}
        assert "Not used" in dialog.constants_hint.get()
        dialog.span_tree.selection_set(dialog.span_tree.get_children()[0])
        dialog._remove_span()
        dialog.span_tree.selection_set(dialog.span_tree.get_children()[0])
        dialog._remove_span()
        states = {str(entry.cget("state")) for entry in dialog._constant_entries}
        assert states == {"normal"}
    finally:
        dialog.destroy()


def test_update_needs_a_selection(root, monkeypatch):
    calls = answers(monkeypatch, showinfo=None)
    dialog = PoolDialog(root, two_span_spec())
    try:
        dialog._update_span()
        assert calls == ["showinfo"]
    finally:
        dialog.destroy()


@pytest.mark.parametrize(
    ("answer", "expected_spans", "closes"),
    [(None, 2, False), (False, 2, True), (True, 3, True)],
    ids=["cancel", "ignore", "apply"],
)
def test_ok_does_not_drop_unapplied_span_input(root, monkeypatch, answer, expected_spans, closes):
    answers(monkeypatch, askyesnocancel=answer)
    dialog = PoolDialog(root, two_span_spec())
    for variable, value in zip(dialog._span_vars, ["2026-01-01", "", "1", "9", "1"], strict=True):
        variable.set(value)
    dialog._ok()
    try:
        assert (dialog.result is not None) == closes
        if dialog.result is not None:
            assert len(dialog.result.spans) == expected_spans
        else:
            assert len(dialog.read_spec().spans) == 2  # still open and untouched
    finally:
        if dialog.winfo_exists():
            dialog.destroy()


def test_ok_applies_pending_input_to_the_selected_span(root, monkeypatch):
    answers(monkeypatch, askyesnocancel=True)
    dialog = PoolDialog(root, two_span_spec())
    dialog.span_tree.selection_set(dialog.span_tree.get_children()[0])
    dialog.update()
    dialog._span_vars[3].set("3")
    dialog._ok()
    assert dialog.result is not None
    assert [s.resources for s in dialog.result.spans] == [3, 4]


def test_ok_with_invalid_pending_input_stays_open(root, monkeypatch):
    calls = answers(monkeypatch, askyesnocancel=True, showerror=None)
    dialog = PoolDialog(root, two_span_spec())
    dialog._span_vars[3].set("lots")
    dialog._ok()
    try:
        assert dialog.result is None
        assert calls == ["askyesnocancel", "showerror"]
    finally:
        dialog.destroy()


def test_cancel_asks_before_discarding_changes(root, monkeypatch):
    calls = answers(monkeypatch, askyesno=False)
    dialog = PoolDialog(root, two_span_spec())
    try:
        dialog._cancel()  # nothing changed: closes without asking
        assert calls == []
    finally:
        pass
    dialog = PoolDialog(root, two_span_spec())
    dialog.name.set("Other")
    assert dialog.is_dirty()
    dialog._cancel()
    assert calls == ["askyesno"]
    assert dialog.winfo_exists()  # "No": stays open
    answers(monkeypatch, askyesno=True)
    dialog._cancel()
    assert dialog.result is None
    assert not dialog.winfo_exists()


def test_pending_span_input_makes_the_dialog_dirty(root):
    dialog = PoolDialog(root)
    try:
        assert not dialog.is_dirty()
        dialog._span_vars[0].set("2024-01-01")
        assert dialog.is_dirty()
    finally:
        dialog.destroy()


def test_saved_pool_updates_a_shown_plot(app):
    prepare(app)
    app.generate()
    first = app.scenario
    app._store_pool(1, PoolSpec("Proj1", "#004494", resources=9, has_tasks=True))
    assert app.scenario is not first
    assert (app.scenario.roadmap["Proj1"] == 9).all()
    assert app.status.get() == "Saved pool Proj1. Plot updated."
    app.move_pool(1)
    assert app.status.get().endswith("Plot updated.")
    app._select(0)
    app.remove_pool()
    assert app.status.get() == "Removed pool Admin. Plot updated."
    assert app.errors == []


def test_pool_changes_without_plot_do_not_draw(app):
    prepare(app)
    app._store_pool(0, PoolSpec("Admin", resources=3))
    assert app.scenario is None
    assert app.status.get() == "Saved pool Admin."


def test_failed_automatic_update_is_quiet(app):
    prepare(app)
    app.generate()
    app._select(1)
    app.remove_pool()
    app._select(1)
    app.remove_pool()  # no pool works on the tasks any more
    assert app.errors == []  # no message box while editing
    assert "The plot was not updated" in app.status.get()


# -- regression: "grab failed: window not viewable" under a real window manager ---------------


def test_dialog_survives_a_window_that_is_not_viewable_yet(root, monkeypatch):
    """The window manager maps the dialog asynchronously, so the first grabs fail."""
    attempts = []
    original = tk.Toplevel.grab_set

    def flaky_grab(self):
        attempts.append(1)
        if len(attempts) < 3:
            raise tk.TclError("grab failed: window not viewable")
        original(self)

    monkeypatch.setattr(tk.Toplevel, "grab_set", flaky_grab)
    dialog = PoolDialog(root, two_span_spec())  # must not raise
    try:
        deadline = time.monotonic() + 3
        while len(attempts) < 3 and time.monotonic() < deadline:
            root.update()
            time.sleep(0.01)
        assert len(attempts) >= 3  # it kept trying
        assert dialog.read_spec().name == "Dev"  # and is fully built
    finally:
        dialog.destroy()


def test_edit_pool_works_although_the_first_grab_fails(app, monkeypatch):
    prepare(app)
    app._select(0)
    calls = []
    original = tk.Toplevel.grab_set

    def flaky_grab(self):
        calls.append(1)
        if len(calls) == 1:
            raise tk.TclError("grab failed: window not viewable")
        original(self)

    monkeypatch.setattr(tk.Toplevel, "grab_set", flaky_grab)

    def user():
        dialog = next(c for c in app.root.winfo_children() if isinstance(c, PoolDialog))
        dialog.name.set("Office")
        click(dialog, "OK")

    app.root.after(300, user)
    app.edit_pool()
    assert app.pools[0].name == "Office"
    assert app.errors == []


def test_unexpected_callback_errors_are_shown(app):
    try:
        raise RuntimeError("boom")
    except RuntimeError as error:
        app.root.report_callback_exception(type(error), error, error.__traceback__)
    assert app.errors == ["Unexpected error: RuntimeError: boom"]
