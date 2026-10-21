# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""``python -m projplan`` opens the graphical user interface."""


def run() -> None:
    try:
        from projplan.gui import main
    except ImportError as error:  # tkinter is optional on some Linux distributions
        raise SystemExit(
            f"The graphical interface needs tkinter ({error}). "
            "On Debian/Ubuntu install the package python3-tk."
        ) from None
    main()


if __name__ == "__main__":
    run()
