import csv
from argparse import Namespace

import numpy as np
from PIL import Image

from .generate import generate, read_pairs


def test_grid(tmp_path):
    source = tmp_path / "source.csv"
    source.write_text("pan,iban\n۰۰۰۰ ۴۸۲۷ ۱۹۳۶ ۵۰۷۲,IR001234567890123456789012\n")
    pan, iban = read_pairs(source)[0]
    assert pan == "0000482719365072"
    args = Namespace(seed=42, source=source, grids=1, out=tmp_path, size=384, model=None)
    generate(args)
    folder = tmp_path / "grid_00000"
    grid = np.asarray(Image.open(folder / "grid.png"))
    assert grid.shape == (1152, 1152, 3)
    with (folder / "expected.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 9
    for i, row in enumerate(rows):
        assert (row["pan"], row["iban"]) == [(pan, ""), ("", iban), (pan, iban)][i % 3]
        tile = np.asarray(Image.open(folder / row["filename"]))
        y, x = (i // 3) * 384, (i % 3) * 384
        assert np.array_equal(grid[y : y + 384, x : x + 384], tile)
        assert np.sum(tile[96:288].min(axis=2) < np.median(tile[:, :, 0]) * 0.73) > 30
    generate(args)
    assert np.array_equal(grid, np.asarray(Image.open(folder / "grid.png")))
