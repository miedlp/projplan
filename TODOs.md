# TODOs

Points to check after the cleanup on the branch `cleanup/modernize`.

- [ ] **Behavior changes.** Review the list in [docs/migration.md](docs/migration.md#behavior-changes)
      and confirm that the new results are what you want:
  - [ ] A finished task no longer makes the scheduler skip the next task of the day.
  - [ ] Tasks with efficiency below 1 now finish when their work is done (before: days late).
  - [ ] `default_parallelizability` is `1.0` (before: `-1.0`, which gave negative work); values of
        `0` or less are rejected.
  - [ ] A milestone only gets a deadline once all its tasks with work are scheduled.
  - [ ] GitLab backend: `undetermined` is appended instead of overwriting the last real
        milestone; milestones sort by version number (`v2` before `v10`).
- [ ] **No behavioral baseline.** The old code does not run on current pandas (`sort array is
      read-only`), so old and new output could not be compared. The tests use hand-computed
      schedules; spot-check a real scenario of yours.
- [ ] **`MrdCsv` format.** The old MRD handler could not run and expected a numbered format that no
      sample matched. `MrdCsv` now reads `example/mrd.csv` (`REQ`, `Project`, `<Pool>-Effort`,
      `Deadline Q`, `Deadline Y`, `Priority`; one task group per priority). Confirm this matches
      the intended format; numbered files are read by `CsvRaw`.
- [ ] **Example notebook.** `example/example.ipynb` was removed (it used modules that no longer
      exist) and replaced by `example/roadmap.py`. Decide whether you want a notebook again.
- [ ] **CI has not run on GitHub yet.** Push the branch and check the workflow
      ([.github/workflows/ci.yml](.github/workflows/ci.yml)); the steps were only dry-run locally.
- [ ] **Actions pinned by major tag, not by SHA.** The SHAs could not be verified offline. Pin them
      if you want that; Dependabot ([.github/dependabot.yml](.github/dependabot.yml)) keeps the
      tags updated.
- [ ] **Known limitations left as they were** (see
      [docs/architecture.md](docs/architecture.md#known-limitations)):
  - [ ] Task constraints (`<pool>-constraint`) are read but not enforced.
  - [ ] `allocate_free_resources` only changes the roadmap and plot, not the capacity the
        scheduler uses.
  - [ ] `yield_unused_resources` has no effect.
- [ ] **GUI** ([docs](docs/usage.md#graphical-user-interface)):
  - [ ] The "changes are not saved" bug was `grab_set()` raising `TclError: grab failed: window not
        viewable` on a real window manager. It is fixed (and has regression tests that simulate the
        failure), but could not be reproduced with Xvfb/openbox, which map windows too fast: please
        confirm on your desktop that editing a pool now sticks.
  - [ ] Try `python -m projplan` on your platform (tested here: Linux/X11 under a virtual display;
        not tried on Windows, macOS or Wayland).
  - [ ] The pool table edits one pool at a time in a dialog (no inline cell editing); check that
        this is acceptable.
  - [ ] Editing a pool redraws an already shown plot automatically (quietly: problems only go to
        the status line); edits of the file, timeline or *Max. FTEs* still need *Generate plot*.
        Check that this split is what you want.
  - [ ] Plot export is always 25 x 6 inches, the window preview picks tick frequency and label
        offsets automatically (`projplan.gui.make_plot`); there is no way to set these in the GUI.
  - [ ] `projplan/gui.py` and `__main__.py` are excluded from the 80 % coverage threshold (GUI tests
        run only where tkinter and a display exist, CI uses Xvfb). Their logic is in
        `projplan/project.py`.
  - [ ] JSON pool files are validated strictly (unknown keys are rejected) and have `"version": 1`;
        decide whether you want them lenient or to keep the pool table in a bigger project file.
  - [ ] The nix devshell gets tkinter via `PYTHONPATH`; on macOS the nix Tk was not tried.
