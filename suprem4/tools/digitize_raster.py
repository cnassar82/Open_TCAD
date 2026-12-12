#!/usr/bin/env python3
"""Digitize curves from raster figures in a source PDF (maintainer tool for reference data).

Reference data for the example flows come from figures in process_flows/ PDFs. Vector charts are
read exactly by tools/digitize_vector.py; raster figures (screenshots, JPEG plots) are digitized
here from a spec that records everything needed to repeat the extraction:

  {"sources": {...}, "figures": [
     {"pdf": "process_flows/RIT/advanced-cmos/AdvCmos2014_0p25um.pdf", "page": 47, "image": 7,
      "rotate": -90,                                  # optional, degrees counter-clockwise, before the crop
                                                      # (a landscape plot printed sideways on the page)
      "crop": [x0, y0, x1, y1],                       # optional, pixels of the extracted (rotated) image
      "x_cal": [[px, value], [px, value]],            # two reference pixels per axis (from ticks)
      "y_cal": [[py, value], [py, value]],
      "y_scale": "linear" | "log10-axis",             # log10-axis: the axis shows exponents (12, 13, ...)
      "exclude": [[x0, y0, x1, y1], ...],             # legend boxes etc. (pixels)
      "remove_lines": 0.5,                            # erase straight horizontal and vertical runs longer
                                                      # than this fraction of the image (gridlines on
                                                      # one-colour scans, where curves and grid share a colour)
      "line_width": 3,                                # ... at most this thick: a curve on a gridline stays
      "axes": "swapped",                              # x is read from rows and y from columns (a plot with
                                                      # the x variable running down the page)
      "curves": [{"id": ..., "label": ..., "kind": ..., "provenance": ..., "figure": ...,
                  "color": [r, g, b], "tol": 60, "x_range": [a, b], "step": 0.05,
                  "x_shift": 0.0,                     # added to x after extraction (axis values)
                  "track": [px, py], "max_jump": 12,  # follow one same-colour curve from a seed pixel
                  "momentum": true,                   # ... predicting the next row from the recent slope
                  "min_run": 4,                       # ... over runs at least this many pixels tall
                                                      # (skips the stubs a removed gridline leaves)
                  "glyph": {"w": [17, 20], "h": [21, 23], "area": [265, 310]},
                                                      # printer plots: the centres of the plotted characters
                                                      # (connected pixel groups of this size) are the points
                  "y_drop": [lo, hi],                 # discard points whose y lies in [lo, hi] (clipped marks)
                  "max_gap": 0.02,                    # with step: no resampled points across gaps in the
                                                      # tracked data wider than this (x units)
                  "conditions": {...}}]}]}

The page's embedded images are extracted with pdfimages (poppler-utils) and "image" is the index
of the file pdfimages writes for that page alone. For each curve, pixels within `tol` (RGB
distance) of `color` are collected, the median row of each column becomes a point, and the
points are resampled to `step` in x. The output reference file keeps the spec's sources and
writes one item per curve, so reports cite the page and figure.

    digitize_raster.py SPEC.json -o reference.json [--check DIR]

--check writes, for each figure, the image with the extracted points drawn on it (DIR/<id>.png),
for a visual check before the data are used.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]


def page_image(pdf, page, index):
    tool = shutil.which("pdfimages")
    if not tool:
        raise SystemExit("pdfimages (poppler-utils) is needed to extract the figure images.")
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run([tool, "-f", str(page), "-l", str(page), "-j", str(ROOT / pdf), f"{folder}/img"],
                       check=True, capture_output=True)
        files = sorted(Path(folder).iterdir())
        if not 0 <= index < len(files):
            raise SystemExit(f"{pdf} p.{page}: image {index} not found ({len(files)} images)")
        with Image.open(files[index]) as image:
            return image.convert("RGB")


def calibration(points):
    (p0, v0), (p1, v1) = points
    scale = (v1 - v0) / (p1 - p0)
    return lambda p: v0 + (np.asarray(p, float) - p0) * scale


def run_lengths(mask):
    """For every pixel of a boolean image, the length of the run of set pixels through it along axis 0."""
    lengths = np.zeros(mask.shape, int)
    for column in range(mask.shape[1]):
        padded = np.concatenate(([0], mask[:, column].astype(np.int8), [0]))
        edges = np.flatnonzero(np.diff(padded))
        for start, stop in zip(edges[::2], edges[1::2]):
            lengths[start:stop, column] = stop - start
    return lengths


def remove_lines(mask, fraction, width=3, gap=4):
    """Clear straight horizontal and vertical runs longer than fraction of the image (gridlines), where the
    line is at most `width` pixels thick: a thicker stack of pixels (a curve lying on a gridline) stays.
    Breaks of up to `gap` pixels in a scanned line are bridged when measuring a run."""
    from scipy import ndimage

    thickness = {1: run_lengths(mask), 0: run_lengths(mask.T).T}   # across horizontal / vertical lines
    bridged = {1: ndimage.binary_closing(mask, structure=np.ones((1, gap + 1), bool)),
               0: ndimage.binary_closing(mask, structure=np.ones((gap + 1, 1), bool))}
    cleared = mask.copy()
    for axis, length in ((1, mask.shape[1]), (0, mask.shape[0])):
        view = bridged[axis] if axis == 1 else bridged[axis].T
        target = cleared if axis == 1 else cleared.T
        thick = thickness[axis] if axis == 1 else thickness[axis].T
        for index, line in enumerate(view):
            padded = np.concatenate(([0], line.astype(np.int8), [0]))
            edges = np.flatnonzero(np.diff(padded))
            for start, stop in zip(edges[::2], edges[1::2]):
                if stop - start >= fraction * length:
                    thin = thick[index, start:stop] <= width   # zero (unset) pixels stay unset
                    target[index, start:stop][thin] = False
    return cleared


def glyph_points(mask, glyph):
    """Centres (row, column) of connected pixel groups whose bounding box and area match a glyph."""
    from scipy import ndimage

    labels, _ = ndimage.label(mask)
    points = []
    for number, window in enumerate(ndimage.find_objects(labels), start=1):
        part = labels[window] == number
        height, width = part.shape
        if (glyph["w"][0] <= width <= glyph["w"][1] and glyph["h"][0] <= height <= glyph["h"][1]
                and glyph["area"][0] <= part.sum() <= glyph["area"][1]):
            row, column = ndimage.center_of_mass(part)
            points.append((row + window[0].start, column + window[1].start))
    return points


def extract(image, figure, curve):
    pixels = np.asarray(image).astype(float)
    distance = np.sqrt(((pixels - np.array(curve["color"], float)) ** 2).sum(axis=2))
    mask = distance <= curve.get("tol", 60)
    if figure.get("remove_lines"):
        mask = remove_lines(mask, figure["remove_lines"], figure.get("line_width", 3))
    for x0, y0, x1, y1 in figure.get("exclude", []):
        mask[y0:y1, x0:x1] = False
    to_x, to_y = calibration(figure["x_cal"]), calibration(figure["y_cal"])
    xs, ys = [], []
    columns = np.array([], int)
    if "glyph" in curve:
        swapped = figure.get("axes") == "swapped"
        for row, column in glyph_points(mask, curve["glyph"]):
            xs.append(float(to_x(row if swapped else column)))
            ys.append(float(to_y(column if swapped else row)))
        order = np.argsort(xs)
        xs, ys = list(np.array(xs)[order]), list(np.array(ys)[order])
    elif "track" in curve:
        # Same-colour curves (a family, or ID and gm in black): follow the run of curve pixels nearest
        # the previous point, column by column, from a seed pixel on the curve.
        seed_x, seed_y = curve["track"]
        jump = curve.get("max_jump", 12)
        found = {}
        for direction in (1, -1):
            row = float(seed_y)
            history = [(seed_x, row)]
            column = seed_x if direction == 1 else seed_x - 1
            while 0 <= column < mask.shape[1]:
                expected = row
                (c0, r0), (c1, r1) = history[max(0, len(history) - 11)], history[-1]
                if curve.get("momentum") and c1 != c0:
                    # follow the recent slope (10 columns back): at a crossing or a tie the curve
                    # continues the way it was going
                    expected = r1 + (r1 - r0) / (c1 - c0) * (column - c1)
                rows = np.where(mask[:, column])[0]
                runs = np.split(rows, np.where(np.diff(rows) > 1)[0] + 1) if len(rows) else []
                runs = [run for run in runs if len(run) >= curve.get("min_run", 1)]
                if runs:
                    centres = [run.mean() for run in runs]
                    best = min(centres, key=lambda centre: abs(centre - expected))
                    if abs(best - expected) <= jump:
                        row = best
                        found[column] = row
                        history.append((column, row))
                column += direction
        columns = np.array(sorted(found))
        for column in columns:
            xs.append(float(to_x(column)))
            ys.append(float(to_y(found[column])))
    else:
        columns = np.where(mask.any(axis=0))[0]
        for column in columns:
            rows = np.where(mask[:, column])[0]
            xs.append(float(to_x(column)))
            ys.append(float(to_y(np.median(rows))))
    if not len(xs):
        raise SystemExit(f"{curve['id']}: no pixels of color {curve['color']} (tol {curve.get('tol', 60)})")
    xs, ys = np.array(xs), np.array(ys)
    lo, hi = curve.get("x_range", [xs.min(), xs.max()])
    keep = (xs >= lo) & (xs <= hi)
    if "y_drop" in curve:
        keep &= ~((ys >= curve["y_drop"][0]) & (ys <= curve["y_drop"][1]))
    xs, ys = xs[keep], ys[keep]
    step = curve.get("step")
    if step:
        grid = np.arange(np.ceil(xs.min() / step) * step, xs.max() + step / 2, step)
        values = np.interp(grid, xs, ys)
        if "max_gap" in curve:   # no points across a gap in the data wider than max_gap (x units)
            nearest = np.abs(grid[:, None] - xs[None, :]).min(axis=1)
            grid, values = grid[nearest <= curve["max_gap"]], values[nearest <= curve["max_gap"]]
        xs, ys = grid, values
    if figure.get("y_scale") == "log10-axis":
        ys = 10 ** ys
    xs = xs + curve.get("x_shift", 0.0)   # e.g. depth below the silicon surface
    return [[round(float(x), 6), float(f"{y:.5g}")] for x, y in zip(xs, ys)], columns, to_x, to_y


def check_image(image, figure, curves, path, shifts=()):
    picture = image.copy()
    draw = ImageDraw.Draw(picture)
    (px0, vx0), (px1, vx1) = figure["x_cal"]
    (py0, vy0), (py1, vy1) = figure["y_cal"]
    vertical, horizontal = ((py0, py1), (px0, px1)) if figure.get("axes") == "swapped" else ((px0, px1), (py0, py1))
    for x in vertical:
        draw.line([(x, 0), (x, picture.height)], fill=(0, 0, 255))
    for y in horizontal:
        draw.line([(0, y), (picture.width, y)], fill=(0, 0, 255))
    for series, shift in zip(curves, list(shifts) + [0.0] * len(curves)):
        for x, y in series:
            x -= shift
            if figure.get("y_scale") == "log10-axis":
                y = np.log10(y)
            cx = px0 + (x - vx0) / (vx1 - vx0) * (px1 - px0)
            cy = py0 + (y - vy0) / (vy1 - vy0) * (py1 - py0)
            if figure.get("axes") == "swapped":
                cx, cy = cy, cx
            r = max(3, picture.width // 300)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(220, 0, 0), width=max(2, r // 3))
    picture.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--check", type=Path, help="write images with the extracted points")
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text())
    existing = json.loads(args.output.read_text()) if args.output.is_file() else {}
    produced = {}
    for figure in spec["figures"]:
        image = page_image(figure["pdf"], figure["page"], figure["image"])
        if figure.get("rotate"):
            image = image.rotate(figure["rotate"], expand=True)
        if figure.get("crop"):
            image = image.crop(tuple(figure["crop"]))
        series_list = []
        for curve in figure["curves"]:
            series, *_ = extract(image, figure, curve)
            series_list.append(series)
            item = {key: curve[key] for key in ("id", "kind", "provenance", "label", "conditions") if key in curve}
            item["source"] = {"pdf": figure["source"], "page": figure["page"], "figure": curve.get("figure", "")}
            item["units"] = curve.get("units", figure.get("units", {}))
            item["digitized"] = f"raster, {args.spec.name}"
            item["series"] = series
            produced[curve["id"]] = item
        if args.check:
            args.check.mkdir(parents=True, exist_ok=True)
            check_image(image, figure, series_list, args.check / f"p{figure['page']}_{figure['image']}.png",
                        [curve.get("x_shift", 0.0) for curve in figure["curves"]])
    # keep hand-entered items (scalars, vector data) of an existing reference file, replace digitized ones
    items = [item for item in existing.get("items", []) if item["id"] not in produced] + list(produced.values())
    output = {**existing, "sources": {**existing.get("sources", {}), **spec.get("sources", {})}, "items": items}
    args.output.write_text(json.dumps(output, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {len(produced)} digitized item(s) to {args.output}")


if __name__ == "__main__":
    main()
