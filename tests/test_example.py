# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

import importlib.util
import pathlib as pl

import matplotlib.pyplot as plt

EXAMPLE = pl.Path(__file__).parent.parent / "example" / "roadmap.py"


def test_example_runs(tmp_path):
    spec = importlib.util.spec_from_file_location("example_roadmap", EXAMPLE)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        filepath = module.main(tmp_path)
    finally:
        plt.close("all")
    assert filepath == tmp_path / "base.png"
    assert filepath.stat().st_size > 0
