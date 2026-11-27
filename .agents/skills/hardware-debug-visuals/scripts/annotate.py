"""Overlay verified callouts on a raster EDA export or board photo."""

import argparse
import hashlib
import io
import json
import math
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps

from pad_targets import read_json, resolve_marks, sha256


def annotate(source, spec, output, font_path, board=None, geometry=None):
    if output.suffix.lower() != ".png":
        raise ValueError("output must be a PNG")
    if output.resolve() in {p.resolve() for p in (source, spec, board, geometry) if p is not None}:
        raise ValueError("output must differ from every input file")
    if (board is None) != (geometry is None):
        raise ValueError("--board and --geometry must be used together")
    config = json.loads(spec.read_text(encoding="utf-8-sig"))
    source_data = source.read_bytes()
    with Image.open(io.BytesIO(source_data)) as original:
        rgba = ImageOps.exif_transpose(original).convert("RGBA")
    left, top, right, bottom = config.get("crop", [0, 0, *rgba.size])
    if not (0 <= left < right <= rgba.width and 0 <= top < bottom <= rgba.height):
        raise ValueError("crop must lie within the oriented source image")
    if geometry is None and any("target" in mark for mark in config["marks"]):
        raise ValueError("PCB pad targets require --board and --geometry")
    entries = config["marks"] if geometry is None else resolve_marks(
        config, read_json(geometry), sha256(board), hashlib.sha256(source_data).hexdigest(),
        rgba.size, (left, top, right, bottom))
    cropped = rgba.crop((left, top, right, bottom))
    canvas = Image.new("RGB", cropped.size, "white")
    canvas.paste(cropped, mask=cropped.getchannel("A"))
    draw = ImageDraw.Draw(canvas)
    size = config.get("font_size", 28)
    font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size=size)
    line_width = max(3, size // 7)
    padding = max(4, size // 4)
    marks = []

    for mark in entries:
        label = mark["label"]
        if not label.strip() or "\n" in label:
            raise ValueError("each mark needs a single-line label")
        color = ImageColor.getrgb(mark.get("color", "#1550A6"))
        tx, ty = mark["tip"][0] - left, mark["tip"][1] - top
        x, y = mark["tail"][0] - left, mark["tail"][1] - top
        if not (0 <= tx < canvas.width and 0 <= ty < canvas.height):
            raise ValueError(f"{label}: tip is outside the crop")
        bounds = draw.textbbox((x, y), label, font=font, anchor="mm")
        box = (bounds[0] - padding, bounds[1] - padding,
               bounds[2] + padding, bounds[3] + padding)
        if not (0 <= box[0] < box[2] < canvas.width and 0 <= box[1] < box[3] < canvas.height):
            raise ValueError(f"{label}: label box is outside the crop")
        dx, dy = tx - x, ty - y
        distance = math.hypot(dx, dy)
        if distance < line_width * 5 or box[0] <= tx <= box[2] and box[1] <= ty <= box[3]:
            raise ValueError(f"{label}: move the label away from the arrow tip")
        ux, uy = dx / distance, dy / distance
        back = (tx - ux * line_width * 4, ty - uy * line_width * 4)
        half_width = line_width * 2
        polygon = [(tx, ty), (back[0] - uy * half_width, back[1] + ux * half_width),
                   (back[0] + uy * half_width, back[1] - ux * half_width)]
        draw.line([(x, y), back], fill="white", width=line_width + 4)
        draw.line([(x, y), back], fill=color, width=line_width)
        draw.polygon(polygon, fill=color, outline="white", width=2)
        draw.point((tx, ty), fill=color)
        marks.append((x, y, box, label, color))

    for x, y, box, label, color in marks:
        draw.rounded_rectangle(box, radius=6, fill="white", outline=color, width=2)
        draw.text((x, y), label, font=font, anchor="mm", fill=color)
    canvas.save(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", help="Optional TTF/TTC file for annotation text")
    parser.add_argument("--board", type=Path, help="Board snapshot used by the geometry and capture")
    parser.add_argument("--geometry", type=Path, help="EDA-exported pad geometry JSON")
    args = parser.parse_args()
    try:
        annotate(args.source, args.spec, args.output, args.font, args.board, args.geometry)
    except (OSError, TypeError, ValueError, KeyError) as error:
        parser.error(str(error))
