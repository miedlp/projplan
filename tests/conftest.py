# Copyright (c) 2024 Philipp Miedl
#
# SPDX-License-Identifier: EUPL-1.2

import pathlib as pl

import matplotlib
import pytest

matplotlib.use("Agg")

DATA = pl.Path(__file__).parent / "data"


@pytest.fixture
def data_dir() -> pl.Path:
    return DATA
