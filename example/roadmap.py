# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

"""Plot a roadmap for the requirement list ``mrd.csv``.

Run with ``python example/roadmap.py [output-directory]``; the default output
directory is ``example/figures``.
"""

import logging
import pathlib as pl
import sys

from projplan.filehandlers import MrdCsv
from projplan.plotting import RoadmapPlot
from projplan.resources import ResourcePool
from projplan.scenario import Scenario

HERE = pl.Path(__file__).parent


def build_scenario() -> Scenario:
    """Two projects, the second one gets more people from 2025 on."""
    pools = [
        ResourcePool("Admin", init_params=1.0, color="#dadada"),
        ResourcePool(
            "Proj1",
            init_params=[
                (None, "2025-12-31", 1.0, 1.0, 1.0),
                ("2026-01-01", None, 1.0, 3.0, 1.0),
            ],
            color="#004494",
        ),
        ResourcePool(
            "Proj2",
            init_params=[
                (None, "2024-12-31", 1.0, 2.0, 1.0),
                ("2025-01-01", None, 1.0, 4.0, 1.0),
            ],
            color="#6ab023",
        ),
    ]
    return Scenario(
        "Base",
        planning_file_path=HERE / "mrd.csv",
        planning_file_backend=MrdCsv,
        resource_pools=pools,
        resource_pools_with_tasks=["Proj2", "Proj1"],
        timeline_start="2024-01-01",
        timeline_end="2030-12-31",
    )


def main(output_dir: pl.Path) -> pl.Path:
    scenario = build_scenario()
    scenario.schedule_tasks()
    plot = RoadmapPlot(
        scenario,
        path=output_dir,
        start_date="2024-01-01",
        end_date="2029-12-31",
        plot_width=20,
        plot_height=6,
        stacked_milestones=4,
        tick_freq="2QE",
        ylabel_offset=70,
    )
    plot.plot(save=True)
    return plot.filepath


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(main(pl.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "figures"))
