"""Resolve PCB callouts against same-revision pad and image geometry."""

import hashlib
import json
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def point(value):
    x, y = value
    if not all(isinstance(n, (float, int)) and math.isfinite(n) for n in (x, y)):
        raise ValueError("coordinates must be finite numbers")
    return x, y


def image_projection(capture, bounds):
    anchors = [(point(a["board_mm"]), point(a["image_px"])) for a in capture["anchors"]]
    if len(anchors) < 4 or len({a[0] for a in anchors}) != len(anchors):
        raise ValueError("use at least four distinct landmarks, including an independent check")
    if not all(0 <= p[0] < bounds[0] and 0 <= p[1] < bounds[1] for _, p in anchors):
        raise ValueError("capture landmarks must lie inside the uncropped image")
    ((x0, y0), (u0, v0)), ((x1, y1), (u1, v1)), ((x2, y2), (u2, v2)) = anchors[:3]
    dx1, dy1 = x1 - x0, y1 - y0
    dx2, dy2 = x2 - x0, y2 - y0
    determinant = dx1 * dy2 - dx2 * dy1
    if abs(determinant) <= 0.05 * math.hypot(dx1, dy1) * math.hypot(dx2, dy2):
        raise ValueError("first three board landmarks must form a well-spaced triangle")
    a = ((u1 - u0) * dy2 - (u2 - u0) * dy1) / determinant
    b = (dx1 * (u2 - u0) - dx2 * (u1 - u0)) / determinant
    c = ((v1 - v0) * dy2 - (v2 - v0) * dy1) / determinant
    d = (dx1 * (v2 - v0) - dx2 * (v1 - v0)) / determinant
    parity = a * d - b * c
    if abs(parity) < 1e-9 or (parity < 0) != capture["view"]["mirrored"]:
        raise ValueError("capture transform disagrees with the declared mirror state")

    def project(p):
        x, y = point(p)
        return u0 + a * (x - x0) + b * (y - y0), v0 + c * (x - x0) + d * (y - y0)

    if any(math.dist(project(world), pixel) > 2 for world, pixel in anchors[3:]):
        raise ValueError("capture transform missed an independent landmark by more than 2 px")
    return project


def projected_regions(regions, project):
    return [([project(p) for p in region["outline"]],
             [[project(p) for p in hole] for hole in region.get("holes", [])]) for region in regions]


def region_bounds(regions):
    points = [p for outline, _ in regions for p in outline]
    if not points:
        return None
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def paint_regions(regions, window):
    left, top, right, bottom = window
    plane = Image.new("L", (right - left, bottom - top))
    for outline, holes in regions:
        if len(outline) < 3 or any(len(hole) < 3 for hole in holes):
            raise ValueError("pad outlines and holes must be polygons")
        region = Image.new("L", plane.size)
        draw = ImageDraw.Draw(region)
        draw.polygon([(x - left, y - top) for x, y in outline], fill=255)
        for hole in holes:
            draw.polygon([(x - left, y - top) for x, y in hole], fill=0)
        plane = ImageChops.lighter(plane, region)
    return plane


def pad_tip(pad, mark, neighbours, project, crop):
    copper, box = neighbours[pad["id"]]
    if box is None:
        raise ValueError("target has no copper on the requested board side")
    left = max(math.floor(box[0]) - 3, crop[0])
    top = max(math.floor(box[1]) - 3, crop[1])
    right = min(math.ceil(box[2]) + 4, crop[2])
    bottom = min(math.ceil(box[3]) + 4, crop[3])
    if right - left < 5 or bottom - top < 5:
        raise ValueError("target is outside the crop or too small; export a closer view")
    window = (left, top, right, bottom)
    contact = ImageChops.darker(paint_regions(copper, window),
                               paint_regions(projected_regions(pad["opening"], project), window))
    excluded = paint_regions(projected_regions(pad["drill"], project), window)
    for pad_id, (other_copper, bounds) in neighbours.items():
        if pad_id != pad["id"] and bounds and left <= bounds[2] and bounds[0] < right and top <= bounds[3] and bounds[1] < bottom:
            excluded = ImageChops.lighter(excluded, paint_regions(other_copper, window))
    allowed = ImageChops.subtract(contact, excluded)
    ImageDraw.Draw(allowed).rectangle((0, 0, allowed.width - 1, allowed.height - 1), outline=0)
    allowed = allowed.filter(ImageFilter.MinFilter(5))

    if "tip" in mark:
        x, y = point(mark["tip"])
        if not (type(x) is int and type(y) is int and left <= x < right and top <= y < bottom
                and allowed.getpixel((x - left, y - top))):
            raise ValueError("specified arrow tip misses the exposed target copper or is too near an edge")
        return x, y

    center_x, center_y = project(pad["center_mm"])
    bounds = allowed.getbbox()
    if bounds is None:
        raise ValueError("no isolated exposed copper for the arrow; check the view or export a closer crop")
    pixels = allowed.load()
    x, y = min(((x + left, y + top) for y in range(bounds[1], bounds[3])
                for x in range(bounds[0], bounds[2]) if pixels[x, y]),
               key=lambda p: (p[0] - center_x)**2 + (p[1] - center_y)**2)
    return x, y


def resolve_marks(config, geometry, board_hash, image_hash, size, crop):
    capture = config["capture"]
    if geometry["version"] != 1:
        raise ValueError("unsupported pad geometry format")
    if board_hash != geometry["board_sha256"] or board_hash != capture["board_sha256"]:
        raise ValueError("capture and pad geometry must match the supplied board fingerprint")
    if image_hash != capture["image_sha256"]:
        raise ValueError("base image fingerprint does not match the calibrated capture")
    view = config["view"]
    if (view != capture["view"] or view["side"] != geometry["side"] or
            view["side"] not in {"top", "bottom"} or type(view["mirrored"]) is not bool):
        raise ValueError("requested board side or mirror state does not match the capture")
    project = image_projection(capture, size)
    pads = geometry["pads"]
    if len({p["id"] for p in pads}) != len(pads):
        raise ValueError("pad geometry contains duplicate IDs")
    neighbours = {}
    for pad in pads:
        copper = projected_regions(pad["copper"], project)
        neighbours[pad["id"]] = copper, region_bounds(copper)

    resolved = []
    for mark in config["marks"]:
        target = mark["target"]
        ref, number, expected_net = target["ref"], target["pad"], target["net"]
        key = f"{ref}-{number}"
        matches = [p for p in pads if p["ref"] == ref and p["pad"] == number
                   and ("id" not in target or p["id"] == target["id"])]
        if len(matches) != 1:
            raise ValueError(f"{key}: no unique pad on this side; confirm identity or provide its ID")
        pad = matches[0]
        if not expected_net or pad["net"] != expected_net:
            raise ValueError(f"{key}: expected net {expected_net!r}, board has {pad['net']!r}")
        try:
            tip = pad_tip(pad, mark, neighbours, project, crop)
        except ValueError as error:
            raise ValueError(f"{key}: {error}") from error
        label = " ".join(filter(None, (mark.get("number"), key, pad["net"], mark.get("note"))))
        resolved.append({**mark, "tip": tip, "label": label})
    return resolved
