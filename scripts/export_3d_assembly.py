"""Export millimeter-accurate 3D CAD assemblies (.glb, .stl) from the real DXF + KiCad files.

Combines:
- All laser-cut wood & MDF layers extruded cleanly from hardware/cad/*.dxf (30 mm total height)
- 4x mitred teak side strips (6 mm) with the USB-C opening in the right one
- Real KiCad 3D PCBs exported via kicad-cli (4x tile_4x4.glb + controller_hub.glb v1.2)
- Headerless WeAct ESP32S3-B board (USB ports facing the right wall) + 20 mm LilyPad WS2812 LED under 3.2 mm pinhole
- USB-C right-angle plug & 10 cm extension routed cleanly through the right-wall channel (y=113..127 mm)
- 9x perimeter M3x12 screws with nuts in 03b, 4x M3x10mm Hub standoffs, 4x 18mm center standoffs, 32x 3.75" Staunton pieces
  with 2 mm MDF spacer rings & 10 mm N35 magnets

Outputs inside hardware/cad/3d/:
- chessboard_assembled.glb      (multi-material CAD assembly, opens in Windows 3D Viewer / Blender)
- chessboard_exploded.glb       (exploded mechanical stack showing internal fit & clearances)
- chessboard_enclosure_wood.stl (combined wood enclosure sheets + side strips in mm)
- cad_viewer_data.json          (lightweight WebGL mesh payload for interactive inspection, not kept in git)
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import ezdxf
import numpy as np
import shapely.geometry as sg
import shapely.ops as so
import trimesh
from trimesh.transformations import rotation_matrix, translation_matrix

from generate_cad import (
    F_SPACER, F_TOP, STRIP_H, T_BASE, T_POCKET, T_SPACER, T_STRIP, T_TOP, T_WALL, USBC_Y_MAX, USBC_Y_MIN,
)

ROOT = Path(__file__).resolve().parent.parent
DXF_DIR = ROOT / "hardware" / "cad"
OUT_DIR = DXF_DIR / "3d"
VIEWER_JSON = OUT_DIR / "cad_viewer_data.json"

# Master dimensions (mm) from scripts/generate_cad.py (Symmetric Purist Frame)
BOARD_W = 498.0
BOARD_H = 498.0
SQ = 54.0
RIM_LEFT = 33.0
RIM_FRONT = 33.0
LED_CX = 249.0
LED_CY = 16.5
Z_03C = T_BASE                    # 3.0
Z_03B = Z_03C + T_WALL            # 9.0
Z_03A = Z_03B + T_WALL            # 15.0
Z_POCKET = Z_03A + T_WALL         # 21.0, the tile PCBs rest here
Z_SPACER = Z_POCKET + T_POCKET    # 24.0
Z_UNDER_TOP = Z_SPACER + T_SPACER  # 26.0
Z_TOP = Z_UNDER_TOP + T_TOP       # 30.0, playing surface
DEVKIT_CX = 395.0  # leaves ~44 mm to the right wall so the 10 cm USB-C cable can bend
DEVKIT_CY = 120.0
HUB_CX = 350.0
HUB_CY = 185.0
ADS_SIZE = (17.5, 28.0, 2.8)         # ADS1115 module: 10-pin row runs along Y, on the header's 2.54 mm plastic strip
ADS_CENTER = (362.3, 186.1, 18.54)   # z = 17.14..19.94, tiles start at 21.0

PERIM_HOLES = [
    (14.0, 14.0), (165.0, 14.0), (333.0, 14.0), (484.0, 14.0),
    (14.0, 249.0), (484.0, 249.0),
    (14.0, 484.0), (249.0, 484.0), (484.0, 484.0),
]


def _round_pt(pt: tuple[float, float], ndigits: int = 3) -> tuple[float, float]:
    return (round(float(pt[0]), ndigits), round(float(pt[1]), ndigits))


def dxf_cut_to_polygons(dxf_path: Path, circle_res: int = 24) -> list[sg.Polygon]:
    """Reconstruct closed 2D CAD polygons (with holes) from CUT-layer DXF entities."""
    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()

    lines: list[sg.LineString] = []
    closed_polys: list[sg.Polygon] = []

    for ent in msp:
        if ent.dxf.layer != "CUT":
            continue
        t = ent.dxftype()
        if t == "LINE":
            p0 = _round_pt((ent.dxf.start.x, ent.dxf.start.y))
            p1 = _round_pt((ent.dxf.end.x, ent.dxf.end.y))
            if p0 != p1:
                lines.append(sg.LineString([p0, p1]))
        elif t == "ARC":
            cx, cy = ent.dxf.center.x, ent.dxf.center.y
            r = ent.dxf.radius
            a0 = ent.dxf.start_angle
            a1 = ent.dxf.end_angle
            if a1 <= a0:
                a1 += 360.0
            angles = np.deg2rad(np.linspace(a0, a1, max(6, circle_res // 2)))
            pts = [_round_pt((cx + r * math.cos(a), cy + r * math.sin(a))) for a in angles]
            lines.append(sg.LineString(pts))
        elif t == "CIRCLE":
            res = max(8, circle_res // 2) if ent.dxf.radius < 4.0 else circle_res
            poly = sg.Point(ent.dxf.center.x, ent.dxf.center.y).buffer(ent.dxf.radius, resolution=res)
            closed_polys.append(poly)
        elif t == "LWPOLYLINE":
            raw = [(p[0], p[1]) for p in ent.get_points("xy")]
            if len(raw) >= 3:
                if ent.closed and raw[0] != raw[-1]:
                    raw.append(raw[0])
                p = sg.Polygon(raw)
                if p.is_valid and p.area > 0.1:
                    closed_polys.append(p)

    if lines:
        merged = so.unary_union(lines)
        for poly in so.polygonize(merged):
            if poly.is_valid and poly.area > 0.1:
                shell = sg.Polygon(poly.exterior.coords)
                if shell.is_valid and shell.area > 0.1:
                    closed_polys.append(shell)

    # Sort descending by area and resolve even-odd containment (shells vs holes)
    closed_polys.sort(key=lambda p: p.area, reverse=True)
    used = [False] * len(closed_polys)
    solids: list[sg.Polygon] = []

    for i, outer in enumerate(closed_polys):
        if used[i]:
            continue
        # Only treat an outer boundary as a solid if it isn't strictly inside another unused/solid boundary
        depth = sum(
            1 for j, other in enumerate(closed_polys[:i]) if other.contains(outer.representative_point())
        )
        if depth % 2 == 1:
            continue
        holes = []
        for j in range(i + 1, len(closed_polys)):
            if used[j]:
                continue
            inner = closed_polys[j]
            if outer.contains(inner.representative_point()):
                inner_depth = sum(
                    1 for k, cand in enumerate(closed_polys[:j]) if cand.contains(inner.representative_point())
                )
                if inner_depth == depth + 1:
                    holes.append(list(inner.exterior.coords))
                    used[j] = True
        used[i] = True
        solid = sg.Polygon(list(outer.exterior.coords), holes)
        if not solid.is_valid:
            solid = solid.buffer(0)
        if isinstance(solid, sg.Polygon) and solid.area > 1.0:
            solids.append(solid)
        elif isinstance(solid, sg.MultiPolygon):
            solids.extend(list(solid.geoms))

    return solids


def extrude_dxf_layer(
    dxf_name: str,
    thickness_mm: float,
    z_bottom_mm: float,
    rgba: tuple[int, int, int, int],
    min_area: float = 15.0,
    max_area: float | None = None,
    circle_res: int = 24,
) -> trimesh.Trimesh:
    """Extrude shapes from a DXF file into one colored Trimesh in millimeter coordinates."""
    polys = dxf_cut_to_polygons(DXF_DIR / dxf_name, circle_res=circle_res)
    meshes = []
    for p in polys:
        if p.area < min_area:
            continue
        if max_area is not None and p.area > max_area:
            continue
        m = trimesh.creation.extrude_polygon(p, height=thickness_mm)
        m.apply_translation((0.0, 0.0, z_bottom_mm))
        meshes.append(m)
    combined = trimesh.util.concatenate(meshes)
    combined.visual.face_colors = np.tile(np.array(rgba, dtype=np.uint8), (len(combined.faces), 1))
    return combined


def colorize(mesh: trimesh.Trimesh, rgba: tuple[int, int, int, int]) -> trimesh.Trimesh:
    mesh.visual.face_colors = np.tile(np.array(rgba, dtype=np.uint8), (len(mesh.faces), 1))
    return mesh


def make_box(size: tuple[float, float, float], center: tuple[float, float, float], rgba: tuple[int, int, int, int]) -> trimesh.Trimesh:
    m = trimesh.creation.box(extents=size)
    m.apply_translation(center)
    return colorize(m, rgba)


def make_cyl(radius: float, height: float, center: tuple[float, float, float], rgba: tuple[int, int, int, int], sections: int = 28) -> trimesh.Trimesh:
    m = trimesh.creation.cylinder(radius=radius, height=height, sections=sections)
    m.apply_translation(center)
    return colorize(m, rgba)


def make_side_strips(rgba: tuple[int, int, int, int]) -> trimesh.Trimesh:
    """Four mitred strips round the 498 x 498 stack; the right one has the USB-C opening."""
    t, w = T_STRIP, BOARD_W
    outer = [(-t, -t), (w + t, -t), (w + t, w + t), (-t, w + t)]
    inner = [(0.0, 0.0), (w, 0.0), (w, w), (0.0, w)]
    opening = sg.box(w - 1.0, USBC_Y_MIN, w + t + 1.0, USBC_Y_MAX)
    z_open = (T_BASE, T_BASE + 2.0 * T_WALL)
    meshes = []
    for i in range(4):
        j = (i + 1) % 4
        plan = sg.Polygon([outer[i], outer[j], inner[j], inner[i]])
        slices = [(0.0, STRIP_H, plan)]
        if i == 1:  # right-hand side
            slices = [(0.0, z_open[0], plan), (*z_open, plan.difference(opening)), (z_open[1], STRIP_H, plan)]
        for z0, z1, shape in slices:
            for poly in getattr(shape, "geoms", [shape]):
                m = trimesh.creation.extrude_polygon(poly, height=z1 - z0)
                m.apply_translation((0.0, 0.0, z0))
                meshes.append(m)
    return colorize(trimesh.util.concatenate(meshes), rgba)


def make_lathe_piece(profile_rz: list[tuple[float, float]], segments: int = 24) -> trimesh.Trimesh:
    """Revolve an (r, z) Staunton piece profile cleanly around the Z axis."""
    verts = []
    faces = []
    n_rings = len(profile_rz)
    for r, z in profile_rz:
        for s in range(segments):
            ang = 2.0 * math.pi * s / segments
            verts.append([r * math.cos(ang), r * math.sin(ang), z])

    for i in range(n_rings - 1):
        for s in range(segments):
            sn = (s + 1) % segments
            a = i * segments + s
            b = i * segments + sn
            c = (i + 1) * segments + sn
            d = (i + 1) * segments + s
            faces.append([a, b, c])
            faces.append([a, c, d])

    # Bottom cap and top cap
    bot_center_idx = len(verts)
    verts.append([0.0, 0.0, profile_rz[0][1]])
    top_center_idx = len(verts)
    verts.append([0.0, 0.0, profile_rz[-1][1]])
    for s in range(segments):
        sn = (s + 1) % segments
        faces.append([bot_center_idx, sn, s])
        top_ring = (n_rings - 1) * segments
        faces.append([top_center_idx, top_ring + s, top_ring + sn])

    m = trimesh.Trimesh(vertices=np.array(verts), faces=np.array(faces), process=True)
    m.fix_normals()
    return m


# Accurate 3.75" Staunton piece silhouettes in mm (radius, height above piece base)
PIECE_PROFILES: dict[str, list[tuple[float, float]]] = {
    "P": [
        (15.5, 0.0), (15.5, 3.8), (13.8, 6.2), (10.5, 9.0),
        (7.8, 17.0), (5.8, 29.0), (8.2, 31.0), (5.5, 33.0),
        (9.2, 37.0), (9.8, 42.0), (7.5, 47.0), (3.0, 49.8),
    ],
    "R": [
        (18.5, 0.0), (18.5, 4.5), (16.5, 7.5), (13.2, 11.0),
        (10.8, 22.0), (9.6, 39.0), (12.8, 43.0), (13.2, 54.0),
        (10.8, 56.0), (9.5, 58.0),
    ],
    "N": [
        (18.5, 0.0), (18.5, 4.5), (16.5, 7.5), (13.5, 11.5),
        (11.0, 22.0), (11.5, 36.0), (14.5, 46.0), (12.0, 56.0),
        (8.5, 63.0), (4.5, 67.5),
    ],
    "B": [
        (18.5, 0.0), (18.5, 4.5), (16.5, 7.5), (13.0, 11.5),
        (8.5, 25.0), (6.5, 42.0), (10.2, 44.5), (7.0, 46.5),
        (10.8, 54.0), (9.0, 62.0), (4.8, 68.0), (3.2, 72.0),
    ],
    "Q": [
        (20.0, 0.0), (20.0, 5.0), (17.8, 8.5), (14.2, 13.0),
        (10.2, 28.0), (7.6, 52.0), (11.5, 55.5), (8.2, 58.0),
        (12.8, 69.0), (14.2, 75.5), (9.8, 79.0), (4.0, 84.5),
    ],
    "K": [
        (21.5, 0.0), (21.5, 5.5), (19.0, 9.5), (15.0, 14.5),
        (11.0, 32.0), (8.2, 58.0), (12.8, 61.5), (9.0, 64.5),
        (13.8, 78.0), (14.5, 83.0), (7.5, 86.0), (4.5, 95.0),
    ],
}


def build_knight_detail(color_rgba: tuple[int, int, int, int]) -> trimesh.Trimesh:
    """Create a recognizable Staunton Knight silhouette (pedestal + sculpted horse head/muzzle)."""
    base = make_lathe_piece([(18.5, 0.0), (18.5, 4.5), (16.5, 7.5), (13.5, 11.5), (11.2, 18.0)])
    # Extruded 2D Knight head profile centered along Y-thickness
    profile = sg.Polygon([
        (-10.5, 17.5), (10.5, 17.5),
        (11.8, 30.0), (9.5, 44.0), (4.5, 56.0), (7.0, 65.0), (1.0, 61.0),
        (-2.0, 65.5), (-4.5, 60.5), (-14.5, 50.0), (-13.5, 43.0),
        (-6.0, 44.5), (-9.5, 34.0), (-11.0, 24.0),
    ])
    head = trimesh.creation.extrude_polygon(profile, height=13.0)
    # Rotate from XY plane into vertical XZ plane and center thickness
    head.apply_transform(rotation_matrix(math.pi / 2.0, [1, 0, 0]))
    head.apply_translation((0.0, 6.5, 0.0))
    return colorize(trimesh.util.concatenate([base, head]), color_rgba)


def add_board_state_pieces() -> list[tuple[str, str, int, int]]:
    """Return initial chess position after 1. e4 (32 pieces) showing an open e2 square + moved pawn."""
    pieces: list[tuple[str, str, int, int]] = []
    back = ["R", "N", "B", "Q", "K", "B", "N", "R"]
    for col, pt in enumerate(back):
        pieces.append(("W", pt, col, 0))
        pieces.append(("B", pt, col, 7))
    for col in range(8):
        if col == 4:
            pieces.append(("W", "P", 4, 3))  # 1. e4!
        else:
            pieces.append(("W", "P", col, 1))
        pieces.append(("B", "P", col, 6))
    return pieces


def load_kicad_glb_in_cad_mm(glb_path: Path, board_offset_xy_mm: tuple[float, float], z_board_bottom_mm: float) -> list[tuple[str, trimesh.Trimesh]]:
    """Load KiCad GLB (meters, Y-up) and convert into CAD mm (Z-up) at board_offset_xy_mm.

    In KiCad GLB: X_glb in [0, W_m], Y_glb is height above the BOTTOM face of the board, Z_glb in [0, H_m] (downwards in PCB Y).
    For CAD Z-up where DXF Y goes up: we place KiCad X along CAD +X, and map Z_glb (0..H) to Y_cad = offset_y + (H - Z_glb_mm)
    Wait: since square pitch inside 216x216 is symmetric (27, 81, 135, 189), flipping Y cleanly maps PCB top->DXF top!
    """
    scene = trimesh.load(glb_path)
    out: list[tuple[str, trimesh.Trimesh]] = []
    # Extract flattened world transforms for each mesh instance
    for node_name in scene.graph.nodes_geometry:
        transform, geom_name = scene.graph[node_name]
        m = scene.geometry[geom_name].copy()
        m.apply_transform(transform)
        # Scale m -> mm
        v = m.vertices * 1000.0
        # Map glTF (x, y_up, z_kicad_down) -> CAD (x + ox, oy + (H_pcb - z), z_bottom + y_up)
        # Check PCB height from glb bounds: 216 mm for tile, 65 mm for hub v1.2
        h_pcb = 216.0 if "tile" in glb_path.name else 65.0
        new_v = np.column_stack([
            v[:, 0] + board_offset_xy_mm[0],
            board_offset_xy_mm[1] + (h_pcb - v[:, 2]),
            z_board_bottom_mm + v[:, 1],
        ])
        m.vertices = new_v
        # Flip face winding because Y sign inverted once
        m.faces = m.faces[:, [0, 2, 1]]
        m.fix_normals()
        out.append((f"{glb_path.stem}_{geom_name}", m))
    return out


def load_board(glb_name: str, board_offset_xy_mm: tuple[float, float], z_board_bottom_mm: float) -> trimesh.Trimesh:
    """Load one PCB as a single mesh, without the two stock KiCad shapes that differ from the parts being fitted.

    KiCad draws a 3.7 mm thick TO-92 (the flat 49E is about 1.5 mm, added separately) and straight header pins
    (right-angle headers are fitted, so only the 2.54 mm plastic strip is kept).
    """
    meshes = []
    for name, m in load_kicad_glb_in_cad_mm(OUT_DIR / glb_name, board_offset_xy_mm, z_board_bottom_mm):
        if "TO-92" in name:
            continue
        if "PinHeader" in name:
            v = m.vertices.copy()
            v[:, 2] = np.clip(v[:, 2], z_board_bottom_mm - 2.54, z_board_bottom_mm + 1.6 + 2.54)
            m.vertices = v
        meshes.append(m)
    return trimesh.util.concatenate(meshes)


def build_cad_scenes() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Colors (RGBA)
    TEAK = (206, 158, 102, 255)
    WALNUT = (96, 58, 34, 255)
    MDF = (182, 146, 102, 255)
    PLY = (208, 178, 132, 255)
    DARK_SCORE = (62, 36, 18, 255)
    BOXWOOD = (234, 208, 162, 255)
    SHEESHAM = (72, 42, 24, 255)
    FELT = (34, 108, 62, 255)
    MAGNET_NI = (196, 202, 212, 255)
    PCB_BLK = (24, 92, 54, 255)
    CHIP_BLK = (32, 34, 38, 255)
    GLASS = (18, 24, 30, 255)
    CYAN_UI = (56, 204, 128, 255)
    GOLD_UI = (244, 198, 64, 255)
    BRASS = (212, 172, 72, 255)
    STEEL = (176, 182, 190, 255)

    # Layer groups: (group_key, z_explode_mm, list_of_meshes) -> total 30 mm enclosure + 4 mm feet
    groups: dict[str, tuple[float, list[trimesh.Trimesh]]] = {
        "bottom_cover": (0.0, []),
        "frame_walls": (48.0, []),
        "side_strips": (74.0, []),
        "electronics": (108.0, []),
        "pocket_layer": (162.0, []),
        "top_surface": (212.0, []),
        "pieces": (272.0, []),
    }

    print("Extruding CAD wood & MDF DXF plates (30 mm stack)...")
    bottom = extrude_dxf_layer("04_bottom_cover_plate_3mm_mdf.dxf", T_BASE, 0.0, MDF)
    groups["bottom_cover"][1].append(bottom)

    wall_c = extrude_dxf_layer("03c_frame_wall_bottom_screw_holes_6mm_ply.dxf", T_WALL, Z_03C, PLY, min_area=5000.0)
    wall_b = extrude_dxf_layer("03b_frame_wall_middle_nut_pockets_6mm_ply.dxf", T_WALL, Z_03B, PLY, min_area=5000.0)
    wall_a = extrude_dxf_layer("03a_frame_wall_solid_6mm_ply.dxf", T_WALL, Z_03A, PLY, min_area=5000.0)
    groups["frame_walls"][1].extend([wall_c, wall_b, wall_a])
    strips = make_side_strips(TEAK)
    groups["side_strips"][1].append(strips)

    pocket = extrude_dxf_layer("02_pcb_pocket_layer_3mm_mdf.dxf", T_POCKET, Z_POCKET, MDF, min_area=5000.0)
    pocket_spacer = extrude_dxf_layer(F_SPACER, T_SPACER, Z_SPACER, MDF, min_area=5000.0)
    groups["pocket_layer"][1].extend([pocket, pocket_spacer])

    top_wood = extrude_dxf_layer(F_TOP, T_TOP, Z_UNDER_TOP, TEAK)
    groups["top_surface"][1].append(top_wood)

    # Stained dark walnut squares + outer score line on top playing surface (just above Z_TOP)
    for col in range(8):
        for row in range(8):
            if (col + row) % 2 == 0:  # a1 is dark (col=0, row=0)
                sq_mesh = make_box(
                    (SQ - 0.35, SQ - 0.35, 0.08),
                    (RIM_LEFT + (col + 0.5) * SQ, RIM_FRONT + (row + 0.5) * SQ, Z_TOP + 0.04),
                    WALNUT,
                )
                groups["top_surface"][1].append(sq_mesh)
    # Double hairline border groove (inner 1.5 mm + outer 4.0 mm around active grid)
    for x0, y0, x1, y1 in [
        (31.2, 31.2, 466.8, 32.0), (31.2, 466.0, 466.8, 466.8),
        (31.2, 31.2, 32.0, 466.8), (466.0, 31.2, 466.8, 466.8),
        (28.7, 28.7, 469.3, 29.3), (28.7, 468.7, 469.3, 469.3),
        (28.7, 28.7, 29.3, 469.3), (468.7, 28.7, 469.3, 469.3),
    ]:
        groups["top_surface"][1].append(
            make_box((x1 - x0, y1 - y0, 0.08), ((x0 + x1) / 2, (y0 + y1) / 2, Z_TOP + 0.04), DARK_SCORE)
        )

    # Fasteners & standoffs: 9x M3x12 button-head perimeter screws (04 -> 03c -> hex nuts in 03b, z = 9.0..11.4),
    # 4x M3 10mm F-F Hub standoffs, 4x M3 (15mm F-F + 3mm shim = 18mm) center tile standoffs, 4x >=4mm rubber feet
    for hx, hy in PERIM_HOLES:
        groups["bottom_cover"][1].append(make_cyl(1.45, 12.0, (hx, hy, 6.0), STEEL, 16))
        groups["bottom_cover"][1].append(make_cyl(2.8, 1.8, (hx, hy, -0.9), STEEL, 16))
        groups["frame_walls"][1].append(make_cyl(5.5 / math.sqrt(3.0), 2.4, (hx, hy, 10.2), STEEL, 6))
    for rx, ry in [(26.0, 26.0), (472.0, 26.0), (26.0, 472.0), (472.0, 472.0)]:
        groups["bottom_cover"][1].append(make_cyl(8.0, 4.0, (rx, ry, -2.0), CHIP_BLK, 16))
    for dx in (-40.0, 40.0):
        for dy in (-27.5, 27.5):
            groups["electronics"][1].append(make_cyl(2.6, 10.0, (HUB_CX + dx, HUB_CY + dy, 8.0), BRASS, 12))
    for sx, sy in [(243.0, 243.0), (255.0, 243.0), (243.0, 255.0), (255.0, 255.0)]:
        groups["electronics"][1].append(make_cyl(2.6, 15.0, (sx, sy, 10.5), (212, 212, 212, 255), 12))
        groups["electronics"][1].append(make_cyl(6.0, 3.0, (sx, sy, 19.5), MDF, 12))
        # M3x12 button-head screw down through the tile corner: head z = 22.6..24.25, tip z = 10.6
        groups["electronics"][1].append(make_cyl(1.45, 12.0, (sx, sy, 16.6), STEEL, 16))
        groups["electronics"][1].append(make_cyl(2.8, 1.65, (sx, sy, 23.425), STEEL, 16))

    # Load real KiCad 4x4 tile PCBs (all 4 quadrants, PCB bottom rests on 03a ledge at z=21.0 -> top copper z=22.6)
    print("Merging real KiCad 3D PCBs (4x tile_4x4 + controller_hub)...")
    tile_quadrants = [
        (RIM_LEFT, RIM_FRONT),
        (RIM_LEFT + 216.0, RIM_FRONT),
        (RIM_LEFT, RIM_FRONT + 216.0),
        (RIM_LEFT + 216.0, RIM_FRONT + 216.0),
    ]
    tile_raw = load_board("tile_4x4.glb", (0.0, 0.0), 21.0)
    for qx, qy in tile_quadrants:
        inst = tile_raw.copy()
        inst.apply_translation((qx, qy, 0.0))
        groups["electronics"][1].append(inst)

    # Flat 49E bodies (4.1 x 3.0 x 1.55 mm) lying on the tiles at the square centres: top at z = 24.15, sheet 01 starts at 26.0
    for col in range(8):
        for row in range(8):
            groups["electronics"][1].append(
                make_box((4.1, 3.0, 1.55), (RIM_LEFT + (col + 0.5) * SQ, RIM_FRONT + (row + 0.5) * SQ, 23.375), CHIP_BLK)
            )

    # Hub on 10 mm standoffs (PCB z = 13.0..14.6) + ADS1115 module soldered flush on J5
    groups["electronics"][1].append(load_board("controller_hub.glb", (HUB_CX - 45.0, HUB_CY - 32.5), 13.0))
    groups["electronics"][1].append(make_box(ADS_SIZE, ADS_CENTER, (24, 72, 168, 255)))

    # Discreet 20 mm LilyPad WS2812 PCB resting at z=21.5 + flush 3.2 mm light-pipe dot in the teak top (z=26..30)
    WARM_LED = (242, 200, 118, 255)
    groups["electronics"][1].extend([
        make_cyl(10.0, 1.0, (LED_CX, LED_CY, 21.5), (120, 42, 130, 255), 24),
        make_box((5.0, 5.0, 1.6), (LED_CX, LED_CY, 22.8), (242, 240, 232, 255)),
        make_cyl(1.55, Z_TOP + 0.1 - 23.9, (LED_CX, LED_CY, (Z_TOP + 0.1 + 23.9) / 2.0), WARM_LED, 24),
    ])
    # WeAct ESP32S3-B (62.7 x 25.4 mm, no headers), foam-taped to 04 with both USB-C ports facing the right wall
    groups["electronics"][1].extend([
        make_box((62.7, 25.4, 1.6), (DEVKIT_CX, DEVKIT_CY, 4.4), (18, 22, 28, 255)),
        make_box((7.0, 7.0, 0.9), (DEVKIT_CX - 17.4, DEVKIT_CY, 5.65), CHIP_BLK),
        make_box((8.0, 8.6, 3.2), (DEVKIT_CX + 27.35, DEVKIT_CY + 5.0, 6.8), STEEL),
        make_box((8.0, 8.6, 3.2), (DEVKIT_CX + 27.35, DEVKIT_CY - 5.0, 6.8), STEEL),
    ])

    # USB-C socket held between the two 24 x 12 x 3 mm MDF blocks from sheet 02, in the 03c+03b slot (z=3..15). It ends at the
    # plywood face, behind the opening in the teak strip, so 04 can still be lowered out with the socket on it.
    usb_blocks = [make_box((24.0, 12.0, 3.0), (485.5, 120.0, z), MDF) for z in (4.5, 12.5)]
    groups["electronics"][1].extend([
        make_box((22.0, 10.0, 5.0), (485.0, 120.0, 8.5), CHIP_BLK),
        make_box((3.0, 7.6, 3.2), (496.4, 120.0, 8.5), STEEL),
        *usb_blocks,
    ])

    # Build 32 Staunton chess pieces + 2 mm spacer rings + N35 magnets on top wood (z = Z_TOP)
    print("Building 32x 3.75\" Staunton pieces + spacer rings + N35 magnets...")
    ring_radii = {"K": 21.5, "Q": 20.0, "R": 18.5, "N": 18.5, "B": 18.5, "P": 15.5}
    lathe_cache: dict[str, trimesh.Trimesh] = {}
    for pt, prof in PIECE_PROFILES.items():
        if pt == "N":
            continue
        lathe_cache[pt] = make_lathe_piece(prof, segments=22)

    for side, pt, col, row in add_board_state_pieces():
        cx = RIM_LEFT + (col + 0.5) * SQ
        cy = RIM_FRONT + (row + 0.5) * SQ
        # Green felt base pad (0.4 mm), 2 mm spacer ring, 10x1.5 mm N35 magnet flush with the ring's underside
        felt = make_cyl(ring_radii[pt], 0.4, (cx, cy, Z_TOP + 0.2), FELT, 24)
        mag = make_cyl(5.0, 1.4, (cx, cy, Z_TOP + 1.1), MAGNET_NI, 20)
        groups["pieces"][1].extend([felt, mag])

        piece_col = BOXWOOD if side == "W" else SHEESHAM
        if pt == "N":
            pm = build_knight_detail(piece_col)
            if side == "B":
                pm.apply_transform(rotation_matrix(math.pi, [0, 0, 1]))
        else:
            pm = colorize(lathe_cache[pt].copy(), piece_col)
        pm.apply_translation((cx, cy, Z_TOP + 0.4))
        groups["pieces"][1].append(pm)

    # Export Assembled GLB + Exploded GLB (in meters per glTF standard, Y-up)
    def build_glb_scene(exploded: bool) -> trimesh.Scene:
        scene = trimesh.Scene()
        for gname, (z_off, mesh_list) in groups.items():
            dz = z_off if exploded else 0.0
            merged = trimesh.util.concatenate(mesh_list)
            # Center board at (0, 0) X/Z and convert mm Z-up -> meters Y-up
            v = merged.vertices.copy()
            v[:, 0] = (v[:, 0] - BOARD_W / 2.0) * 0.001
            y_cad = (v[:, 1] - BOARD_H / 2.0) * 0.001
            z_cad = (v[:, 2] + dz) * 0.001
            merged.vertices = np.column_stack([v[:, 0], z_cad, -y_cad])
            scene.add_geometry(merged, node_name=gname)
        return scene

    print("Writing chessboard_assembled.glb & chessboard_exploded.glb...")
    build_glb_scene(False).export(OUT_DIR / "chessboard_assembled.glb")
    build_glb_scene(True).export(OUT_DIR / "chessboard_exploded.glb")

    # Export universal STL in millimeters (all 7 wood enclosure plates + the side strips)
    wood_stl = trimesh.util.concatenate([
        bottom, wall_c, wall_b, wall_a, pocket, pocket_spacer, top_wood, strips,
    ])
    wood_stl.export(OUT_DIR / "chessboard_enclosure_wood.stl")

    # Also build lightweight WebGL CAD viewer JSON (compact low-poly DXF wood extrusions + pieces + PCBs)
    print("Exporting compact WebGL CAD viewer dataset...")
    # Keep WebGL CAD mesh light (~6k-10k tris) for instant 60fps browser rendering
    webgl_groups = {}
    for gname, (z_off, _) in groups.items():
        webgl_groups[gname] = {"explode_z": z_off, "parts": []}

    def pack_mesh(gname: str, name: str, m: trimesh.Trimesh, override_rgba=None) -> None:
        verts = np.round(m.vertices.astype(np.float32), 2).ravel().tolist()
        faces = m.faces.astype(np.int32).ravel().tolist()
        if override_rgba is not None:
            col = list(override_rgba[:3])
        elif hasattr(m.visual, "face_colors") and len(m.visual.face_colors) > 0:
            col = m.visual.face_colors[0][:3].tolist()
        else:
            col = [180, 180, 180]
        webgl_groups[gname]["parts"].append({"n": name, "v": verts, "f": faces, "c": col})

    # Re-pack lightweight wood DXFs cleanly (circle_res=10 keeps WebGL payload fast & compact)
    pack_mesh("bottom_cover", "bottom_mdf", extrude_dxf_layer("04_bottom_cover_plate_3mm_mdf.dxf", T_BASE, 0.0, MDF, circle_res=8), (182, 146, 102))
    pack_mesh("frame_walls", "wall_bottom", extrude_dxf_layer("03c_frame_wall_bottom_screw_holes_6mm_ply.dxf", T_WALL, Z_03C, PLY, min_area=5000.0, circle_res=8), (186, 152, 108))
    pack_mesh("frame_walls", "wall_nuts", extrude_dxf_layer("03b_frame_wall_middle_nut_pockets_6mm_ply.dxf", T_WALL, Z_03B, PLY, min_area=5000.0, circle_res=8), (196, 164, 118))
    pack_mesh("frame_walls", "wall_ledge", extrude_dxf_layer("03a_frame_wall_solid_6mm_ply.dxf", T_WALL, Z_03A, PLY, min_area=5000.0, circle_res=8), (208, 178, 132))
    pack_mesh("pocket_layer", "pocket_mdf", extrude_dxf_layer("02_pcb_pocket_layer_3mm_mdf.dxf", T_POCKET, Z_POCKET, MDF, min_area=5000.0, circle_res=8), (172, 136, 94))
    pack_mesh("pocket_layer", "pocket_spacer", extrude_dxf_layer(F_SPACER, T_SPACER, Z_SPACER, MDF, min_area=5000.0, circle_res=8), (188, 154, 112))
    pack_mesh("top_surface", "top_teak", extrude_dxf_layer(F_TOP, T_TOP, Z_UNDER_TOP, TEAK, circle_res=12), TEAK)
    pack_mesh("side_strips", "teak_strips", strips, TEAK)

    # Combined walnut stain squares as one mesh (raised 0.15 mm cleanly to avoid Z-fighting)
    walnut_squares = trimesh.util.concatenate([
        make_box((SQ - 0.5, SQ - 0.5, 0.16), (RIM_LEFT + (c + 0.5) * SQ, RIM_FRONT + (r + 0.5) * SQ, Z_TOP + 0.08), WALNUT)
        for c in range(8) for r in range(8) if (c + r) % 2 == 0
    ])
    pack_mesh("top_surface", "walnut_squares", walnut_squares, (92, 54, 30))
    border_bars = trimesh.util.concatenate([
        make_box((435.6, 0.8, 0.16), (249.0, 31.5, Z_TOP + 0.08), DARK_SCORE),
        make_box((435.6, 0.8, 0.16), (249.0, 466.5, Z_TOP + 0.08), DARK_SCORE),
        make_box((0.8, 435.6, 0.16), (31.5, 249.0, Z_TOP + 0.08), DARK_SCORE),
        make_box((0.8, 435.6, 0.16), (466.5, 249.0, Z_TOP + 0.08), DARK_SCORE),
        make_box((440.6, 0.6, 0.16), (249.0, 29.0, Z_TOP + 0.08), DARK_SCORE),
        make_box((440.6, 0.6, 0.16), (249.0, 469.0, Z_TOP + 0.08), DARK_SCORE),
        make_box((0.6, 440.6, 0.16), (29.0, 249.0, Z_TOP + 0.08), DARK_SCORE),
        make_box((0.6, 440.6, 0.16), (469.0, 249.0, Z_TOP + 0.08), DARK_SCORE),
    ])
    pack_mesh("top_surface", "score_trim", border_bars, (62, 36, 18))

    # Simplified crisp CAD sub-parts for 4 tiles + center standoffs + Hub v1.2 + LilyPad LED + ESP32-S3 board
    pcb_quads = trimesh.util.concatenate([
        make_box((215.6, 215.6, 1.6), (qx + 108.0, qy + 108.0, 21.8), PCB_BLK)
        for qx, qy in tile_quadrants
    ])
    pack_mesh("electronics", "tile_pcbs", pcb_quads, (22, 92, 54))

    sensors = trimesh.util.concatenate([
        make_box((4.2, 3.2, 1.4), (RIM_LEFT + (c + 0.5) * SQ, RIM_FRONT + (r + 0.5) * SQ, 23.3), CHIP_BLK)
        for c in range(8) for r in range(8)
    ])
    pack_mesh("electronics", "oh49e_sensors", sensors, (34, 36, 40))

    muxes = trimesh.util.concatenate([
        make_box((15.4, 7.5, 2.5), (qx + 108.0, qy + 108.0, 19.7), CHIP_BLK)
        for qx, qy in tile_quadrants
    ] + [
        make_box((20.4, 4.0, 6.0), (qx + 108.0, qy + 66.0, 18.0), BRASS)
        for qx, qy in tile_quadrants
    ] + [
        make_cyl(2.6, 15.0, (sx, sy, 10.5), BRASS, 10)
        for sx, sy in [(243.0, 243.0), (255.0, 243.0), (243.0, 255.0), (255.0, 255.0)]
    ])
    pack_mesh("electronics", "mux_headers_standoffs", muxes, (36, 38, 44))

    hub_pcb = make_box((90.0, 65.0, 1.6), (HUB_CX, HUB_CY, 13.8), (24, 96, 62))
    hub_ads = make_box(ADS_SIZE, ADS_CENTER, (24, 72, 168))
    pack_mesh("electronics", "controller_hub", hub_pcb, (24, 96, 62))
    pack_mesh("electronics", "ads1115_mod", hub_ads, (32, 86, 180))

    # Front 20 mm LilyPad WS2812 PCB + 3.2 mm flush pinhole + WeAct ESP32S3-B + USB-C receptacle
    pack_mesh("electronics", "status_led_pcb", make_cyl(10.0, 1.0, (LED_CX, LED_CY, 21.5), (120, 42, 130), 16), (120, 42, 130))
    pack_mesh("electronics", "status_led_pinhole", make_cyl(1.55, Z_TOP + 0.05 - 23.85, (LED_CX, LED_CY, (Z_TOP + 0.05 + 23.85) / 2.0), (242, 200, 118), 16), (242, 200, 118))
    pack_mesh("electronics", "devkit_pcb", make_box((62.7, 25.4, 1.6), (DEVKIT_CX, DEVKIT_CY, 4.4), (24, 28, 34)), (24, 28, 34))
    pack_mesh("electronics", "devkit_usb_ports", trimesh.util.concatenate([
        make_box((8.0, 8.6, 3.2), (DEVKIT_CX + 27.35, DEVKIT_CY + dy, 6.8), STEEL) for dy in (5.0, -5.0)
    ]), (186, 192, 200))
    pack_mesh("electronics", "usbc_port", make_box((22.0, 10.0, 5.0), (485.0, 120.0, 8.5), CHIP_BLK), (38, 40, 44))
    pack_mesh("electronics", "usbc_shell", make_box((3.0, 7.6, 3.2), (496.4, 120.0, 8.5), STEEL), (186, 192, 200))
    pack_mesh("electronics", "usbc_blocks", trimesh.util.concatenate(usb_blocks), MDF)

    # Light-mesh Chess pieces (10 segments for silky-fast interactive WebGL!)
    white_pieces = []
    black_pieces = []
    mags = []
    felts = []
    webgl_lathe = {
        pt: make_lathe_piece(prof, segments=10)
        for pt, prof in PIECE_PROFILES.items()
        if pt != "N"
    }
    for side, pt, col, row in add_board_state_pieces():
        cx = RIM_LEFT + (col + 0.5) * SQ
        cy = RIM_FRONT + (row + 0.5) * SQ
        felts.append(make_cyl(ring_radii[pt], 0.5, (cx, cy, Z_TOP + 0.25), FELT, 10))
        mags.append(make_cyl(5.0, 1.5, (cx, cy, Z_TOP + 1.2), MAGNET_NI, 10))
        if pt == "N":
            pm = build_knight_detail(BOXWOOD if side == "W" else SHEESHAM)
            if side == "B":
                pm.apply_transform(rotation_matrix(math.pi, [0, 0, 1]))
        else:
            pm = webgl_lathe[pt].copy()
        pm.apply_translation((cx, cy, Z_TOP + 0.5))
        (white_pieces if side == "W" else black_pieces).append(pm)

    pack_mesh("pieces", "white_pieces", trimesh.util.concatenate(white_pieces), (234, 208, 162))
    pack_mesh("pieces", "black_pieces", trimesh.util.concatenate(black_pieces), (72, 42, 24))
    pack_mesh("pieces", "piece_felt", trimesh.util.concatenate(felts), (34, 108, 62))
    pack_mesh("pieces", "piece_magnets", trimesh.util.concatenate(mags), (196, 202, 212))

    # Center coordinates around board center (249, 249, 10.5) inside packed data
    for g in webgl_groups.values():
        for p in g["parts"]:
            arr = np.array(p["v"], dtype=np.float32).reshape(-1, 3)
            arr[:, 0] -= BOARD_W / 2.0
            arr[:, 1] -= BOARD_H / 2.0
            p["v"] = np.round(arr, 1).ravel().tolist()

    VIEWER_JSON.write_text(json.dumps(webgl_groups, separators=(",", ":")), encoding="utf-8")
    print("Exported:", OUT_DIR / "chessboard_assembled.glb")
    print("Exported:", OUT_DIR / "chessboard_exploded.glb")
    print("Exported:", OUT_DIR / "chessboard_enclosure_wood.stl")
    print("Wrote WebGL JSON:", VIEWER_JSON, f"({VIEWER_JSON.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    build_cad_scenes()
