"""Holes in the data are left empty instead of being interpolated across.

The auto mask's reach scaled with the cell's own distance to the two
nearest lines, so the nearest reading was always within it and nothing
enclosed by data was ever left empty (found in the 2026-11-14 review; the
rule - holes wider than 2.4 line spacings - was chosen with the user the
day after). See gridding._GAP_FILL_SPACINGS.
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import pytest

from magcore import gridding
from magcore.gridding import grid_confidence, grid_points

SPACING = 50.0


def _lines(xs, y0=0.0, y1=1000.0, step=5.0, first_id=0):
    """North-south lines at the given eastings; returns x, y, line_id."""
    y = np.arange(y0, y1 + step, step)
    x = np.concatenate([np.full(len(y), float(lx)) for lx in xs])
    yy = np.tile(y, len(xs))
    lid = np.repeat(np.arange(first_id, first_id + len(xs)), len(y))
    return x, yy, lid


def _field(x, y):
    return 0.05 * x + 40.0 * np.sin(x / 180.0) * np.cos(y / 220.0)


def _grid(x, y, lid, cell=10.0, spacing=SPACING):
    g = grid_points(x, y, _field(x, y), cell, method="linear", line_id=lid, typical_line_spacing_m=spacing)
    E, N = np.meshgrid(g.easting, g.northing)
    conf = grid_confidence(x, y, E, N, cell, None, lid, spacing, g.tree_dist, g.max_distance_grid, g.hull_mask)
    return g, E, N, conf


def _without_cap(fn):
    saved = gridding._GAP_FILL_SPACINGS
    gridding._GAP_FILL_SPACINGS = np.inf
    try:
        return fn()
    finally:
        gridding._GAP_FILL_SPACINGS = saved


def test_a_hole_wider_than_the_rule_is_emptied_from_its_middle():
    x, y, lid = _lines(np.arange(0.0, 1000.0 + 1, SPACING))
    hole = (np.abs(x - 500.0) < 160.0) & (np.abs(y - 500.0) < 160.0)        # 300 m square cut out: six line spacings
    x, y, lid = x[~hole], y[~hole], lid[~hole]
    g, E, N, conf = _grid(x, y, lid)

    empty = np.isnan(g.values)
    inside = (np.abs(E - 500.0) < 160.0) & (np.abs(N - 500.0) < 160.0)
    assert empty[inside].any() and not empty[~inside].any()                 # only in the hole
    reach = gridding._INTERIOR_FILL_FRACTION * gridding._GAP_FILL_SPACINGS * SPACING     # 60 m from the nearest reading
    assert g.tree_dist[empty].min() > reach - 10.0                          # (one cell of slack)
    assert g.tree_dist[~empty].max() < reach + 10.0
    assert empty[(np.abs(E - 500.0) < 30.0) & (np.abs(N - 500.0) < 30.0)].all()   # the middle
    # the trust map agrees with the values cell for cell, and falls to nothing at the hole's edge
    assert np.array_equal(np.isnan(conf), empty)
    rim = inside & ~empty
    assert np.nanmin(conf[rim]) < 0.1

    # it used to be filled right across
    before = _without_cap(lambda: grid_points(x, y, _field(x, y), 10.0, method="linear", line_id=lid, typical_line_spacing_m=SPACING))
    assert not np.isnan(before.values).any()


def test_one_missing_line_is_still_filled_but_marked_as_barely_supported():
    xs = np.delete(np.arange(0.0, 1000.0 + 1, SPACING), 10)                 # the line at 500 m was not flown
    g, E, N, conf = _grid(*_lines(xs))
    assert not np.isnan(g.values).any()
    middle_of_gap = np.abs(E - 500.0) < 6.0
    normal_midway = np.abs(E - 225.0) < 6.0
    assert np.nanmax(conf[middle_of_gap]) < 0.25                            # 1 - 50/60; it was 0.58, like any other gap
    assert np.nanmin(conf[normal_midway]) > 0.5


def test_a_block_flown_at_a_wider_spacing_is_not_mistaken_for_a_hole():
    fine = _lines(np.arange(0.0, 500.0 + 1, 25.0))
    coarse = _lines(np.arange(600.0, 1400.0 + 1, 100.0), first_id=100)      # four times the spacing, next to it
    x, y, lid = (np.concatenate([a, b]) for a, b in zip(fine, coarse))
    g, E, N, _ = _grid(x, y, lid, spacing=25.0)                             # the survey's "typical" spacing is the fine one
    assert not np.isnan(g.values).any()


def test_a_line_flown_twice_does_not_make_the_ground_beside_it_look_dense():
    xs = np.sort(np.append(np.arange(0.0, 1000.0 + 1, SPACING), 508.0))      # the 500 m line again, 8 m off
    g, _, _, _ = _grid(*_lines(xs))
    assert not np.isnan(g.values).any()


def test_a_notch_open_to_the_outside_is_left_as_it_was():
    """An L-shaped survey: the missing quarter is the display boundary's
    to cut, and the transforms pad from it. Nothing about it changes."""
    west = _lines(np.arange(0.0, 500.0 + 1, SPACING))
    east = _lines(np.arange(550.0, 1000.0 + 1, SPACING), y1=450.0, first_id=50)
    x, y, lid = (np.concatenate([a, b]) for a, b in zip(west, east))
    now = grid_points(x, y, _field(x, y), 10.0, method="linear", line_id=lid, typical_line_spacing_m=SPACING)
    before = _without_cap(lambda: grid_points(x, y, _field(x, y), 10.0, method="linear", line_id=lid, typical_line_spacing_m=SPACING))
    assert np.array_equal(np.isnan(now.values), np.isnan(before.values))
    assert np.isfinite(now.values[(now.easting[None, :] > 600) & (now.northing[:, None] > 600) & now.hull_mask]).any()   # the notch is filled


def test_the_rule_is_the_same_at_any_cell_size():
    x, y, lid = _lines(np.arange(0.0, 1000.0 + 1, SPACING))
    hole = (np.abs(x - 500.0) < 160.0) & (np.abs(y - 500.0) < 160.0)
    x, y, lid = x[~hole], y[~hole], lid[~hole]
    areas = {}
    for cell in (20.0, 10.0, 5.0):
        g = grid_points(x, y, _field(x, y), cell, method="linear", line_id=lid, typical_line_spacing_m=SPACING)
        areas[cell] = float(np.isnan(g.values).sum() * cell**2)
    # the readings are missing over 400 m x 320 m (between the lines at 300 and 700 m, and from
    # 340 to 660 m along them); 60 m in from every side is still filled
    assert all(a == pytest.approx(280.0 * 200.0, rel=0.05) for a in areas.values()), areas
