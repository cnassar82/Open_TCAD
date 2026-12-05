#!/usr/bin/env python3
"""Digitize curves from raster figures in a source PDF (maintainer tool for reference data).

Reference data for the example flows come from figures in process_flows/ PDFs. Vector charts are
read exactly by tools/digitize_vector.py; raster figures (screenshots, JPEG plots) are digitized
here from a spec that records everything needed to repeat the extraction:

  {"sources": {...}, "figures": [
     {"pdf": "process_flows/RIT/AdvCmos2014_0p25um.pdf", "page": 47, "image": 7,
      "crop": [x0, y0, x1, y1],                       # optional, pixels of the extracted image
      "x_cal": [[px, value], [px, value]],            # two reference pixels per axis (from ticks)
      "y_cal": [[py, value], [py, value]],
      "y_scale": "linear" | "log10-axis",             # log10-axis: the axis shows exponents (12, 13, ...)
      "exclude": [[x0, y0, x1, y1], ...],             # legend boxes etc. (pixels)
      "curves": [{"id": ..., "label": ..., "kind": ..., "provenance": ..., "figure": ...,
                  "color": [r, g, b], "tol": 60, "x_range": [a, b], "step": 0.05,
                  "x_shift": 0.0,                     # added to x after extraction (axis values)
                  "track": [px, py], "max_jump": 12,  # follow one same-colour curve from a seed pixel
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


def extract(image, figure, curve):
    pixels = np.asarray(image).astype(float)
    distance = np.sqrt(((pixels - np.array(curve["color"], float)) ** 2).sum(axis=2))
    mask = distance <= curve.get("tol", 60)
    for x0, y0, x1, y1 in figure.get("exclude", []):
        mask[y0:y1, x0:x1] = False
    to_x, to_y = calibration(figure["x_cal"]), calibration(figure["y_cal"])
    xs, ys = [], []
    if "track" in curve:
        # Same-colour curves (a family, or ID and gm in black): follow the run of curve pixels nearest
        # the previous point, column by column, from a seed pixel on the curve.
        seed_x, seed_y = curve["track"]
        jump = curve.get("max_jump", 12)
        found = {}
        for direction in (1, -1):
            row = float(seed_y)
            column = seed_x if direction == 1 else seed_x - 1
            while 0 <= column < mask.shape[1]:
                rows = np.where(mask[:, column])[0]
                if len(rows):
                    runs = np.split(rows, np.where(np.diff(rows) > 1)[0] + 1)
                    centres = [run.mean() for run in runs]
                    best = min(centres, key=lambda centre: abs(centre - row))
                    if abs(best - row) <= jump:
                        row = best
                        found[column] = row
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
    xs, ys = xs[keep], ys[keep]
    step = curve.get("step")
    if step:
        grid = np.arange(np.ceil(xs.min() / step) * step, xs.max() + step / 2, step)
        ys = np.interp(grid, xs, ys)
        xs = grid
    if figure.get("y_scale") == "log10-axis":
        ys = 10 ** ys
    xs = xs + curve.get("x_shift", 0.0)   # e.g. depth below the silicon surface
    return [[round(float(x), 6), float(f"{y:.5g}")] for x, y in zip(xs, ys)], columns, to_x, to_y


def check_image(image, figure, curves, path, shifts=()):
    picture = image.copy()
    draw = ImageDraw.Draw(picture)
    (px0, vx0), (px1, vx1) = figure["x_cal"]
    (py0, vy0), (py1, vy1) = figure["y_cal"]
    for x, y in ((px0, None), (px1, None)):
        draw.line([(x, 0), (x, picture.height)], fill=(0, 0, 255))
    for y in (py0, py1):
        draw.line([(0, y), (picture.width, y)], fill=(0, 0, 255))
    for series, shift in zip(curves, list(shifts) + [0.0] * len(curves)):
        for x, y in series:
            x -= shift
            if figure.get("y_scale") == "log10-axis":
                y = np.log10(y)
            cx = px0 + (x - vx0) / (vx1 - vx0) * (px1 - px0)
            cy = py0 + (y - vy0) / (vy1 - vy0) * (py1 - py0)
            draw.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], outline=(0, 0, 0), width=2)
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
    output = {"sources": {**existing.get("sources", {}), **spec.get("sources", {})}, "items": items}
    args.output.write_text(json.dumps(output, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {len(produced)} digitized item(s) to {args.output}")


if __name__ == "__main__":
    main()
