"""Export side-specific pad geometry with KiCad's bundled Python (KiCad 10)."""

import argparse
import hashlib
import json
from pathlib import Path

import pcbnew


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def mm(point):
    return [pcbnew.ToMM(point.x), pcbnew.ToMM(point.y)]


def points(chain):
    return [mm(chain.CPoint(j)) for j in range(chain.PointCount())]


def regions(poly):
    return [{"outline": points(poly.COutline(i)),
             "holes": [points(poly.CHole(i, j)) for j in range(poly.HoleCount(i))]}
            for i in range(poly.OutlineCount())]


def outline(pad, layer, clearance):
    polygon = pcbnew.SHAPE_POLY_SET()
    pad.TransformShapeToPolygon(polygon, layer, clearance, 5000, pcbnew.ERROR_INSIDE)
    return regions(polygon)


def export(board_path, side):
    fingerprint = sha256(board_path)
    board = pcbnew.LoadBoard(str(board_path))
    copper, mask = ((pcbnew.F_Cu, pcbnew.F_Mask) if side == "top" else (pcbnew.B_Cu, pcbnew.B_Mask))
    pads = []
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if not pad.IsOnLayer(copper) or pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                continue
            hole = pcbnew.SHAPE_POLY_SET()
            pad.TransformHoleToPolygon(hole, 0, 5000, pcbnew.ERROR_OUTSIDE)
            pads.append({"id": pad.m_Uuid.AsString(), "ref": footprint.GetReference(),
                         "pad": pad.GetNumber(), "net": pad.GetNetname(),
                         "center_mm": mm(pad.GetPosition()), "copper": outline(pad, copper, 0),
                         "opening": outline(pad, mask, pad.GetSolderMaskExpansion(mask))
                         if pad.IsOnLayer(mask) else [], "drill": regions(hole)})
    if sha256(board_path) != fingerprint:
        raise ValueError("board changed during pad extraction")
    return {"version": 1, "board_sha256": fingerprint, "side": side, "pads": pads}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--side", choices=("top", "bottom"), required=True)
    args = parser.parse_args()
    try:
        if args.board.suffix.lower() != ".kicad_pcb" or args.output.suffix.lower() != ".json":
            raise ValueError("use a .kicad_pcb input and a .json output")
        if args.board.resolve() == args.output.resolve():
            raise ValueError("output must differ from the board")
        data = export(args.board, args.side)
        args.output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except (OSError, RuntimeError, ValueError) as error:
        parser.error(str(error))
