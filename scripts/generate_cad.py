"""Generate symmetric Purist Edition cutting DXFs for chess_rig.

Enclosure stack (bottom Z=0 to top Z=30.0 mm). The sheets are 498.0 x 498.0 mm; the teak sides bring the board to 510 x 510 mm:
  04  Bottom cover plate          3.0 mm MDF   (Z = 0.0 .. 3.0)   - 497x497 so it drops out between the teak sides; 9x M3x12 screws from below, Hub (90x65) + 4 center tile standoff holes
  03c Frame wall bottom layer     6.0 mm Ply   (Z = 3.0 .. 9.0)   - 442x442 cavity + USB-C slot + 9x Ø3.5mm screw clearance holes
  03b Frame wall middle nut layer 6.0 mm Ply   (Z = 9.0 .. 15.0)  - 442x442 cavity + USB-C slot + 9x M3 5.55mm hex-nut pockets
  03a Frame wall top tile ledge   6.0 mm Ply   (Z = 15.0 .. 21.0) - 422x422 opening (5.0mm tile ledge) + front LED wire notch
  02  PCB tile + LED pocket       3.0 mm MDF   (Z = 21.0 .. 24.0) - 433.5x433.5 pocket + 21mm LED + waste-center shims & USB-C blocks
  02b PCB pocket spacer layer     2.0 mm MDF   (Z = 24.0 .. 26.0) - Raises total pocket to 5.0 mm (3.4mm headroom above F.Cu!)
  01  Top playing surface         4.0 mm teak-faced ply (Z = 26.0 .. 30.0) - 8x8 54mm SCORE grid + double hairline border + 3.2mm LED hole
  05  Piece magnet spacer rings   2.0 mm MDF   (38 rings, 10.5mm center hole for 10 mm N35 magnets, 1.5 or 2 mm thick)
  06  Side strips                 6.0 mm solid teak (4x 510 x 30 mm, mitred, glued round the finished stack; USB-C opening in the right one)
"""

from __future__ import annotations

import math
from pathlib import Path
import ezdxf

ROOT = Path(__file__).resolve().parent.parent
CAD_DIR = ROOT / "hardware" / "cad"

# Thicknesses (mm). If the real sheets measure differently, change them here, then re-run this script,
# generate_workshop_sheet.py and export_3d_assembly.py. The side strips, the PDF and the wood in the 3D model follow;
# the electronics in the 3D model stay at the heights for these sizes.
T_BASE = 3.0     # 04
T_WALL = 6.0     # 03a, 03b, 03c
T_POCKET = 3.0   # 02
T_SPACER = 2.0   # 02b
T_TOP = 4.0      # 01
T_STRIP = 6.0    # 06

BOARD = 498.0
BASE_GAP = 0.5   # 04 is this much smaller on every side, so it can be lowered out between the side strips
RIM = 33.0
SQ = 54.0
GRID_MIN = RIM              # 33.0
GRID_MAX = RIM + 8 * SQ     # 465.0

LED_CX = BOARD * 0.5        # 249.0
LED_CY = 16.5               # midpoint of front rim (0..33)

# 9 perimeter M3x12 screw coordinates (front pair shifted to 165 / 333 to clear LED cradle at 249)
PERIM_HOLES = [
    (14.0, 14.0),
    (165.0, 14.0),
    (333.0, 14.0),
    (484.0, 14.0),
    (14.0, 249.0),
    (484.0, 249.0),
    (14.0, 484.0),
    (249.0, 484.0),
    (484.0, 484.0),
]

# Controller Hub v1.2 (90.0 x 65.0 mm) centered at (350, 185); holes at +/-40.0, +/-27.5
HUB_CX = 350.0
HUB_CY = 185.0
HUB_HOLES = [
    (HUB_CX - 40.0, HUB_CY - 27.5),
    (HUB_CX + 40.0, HUB_CY - 27.5),
    (HUB_CX - 40.0, HUB_CY + 27.5),
    (HUB_CX + 40.0, HUB_CY + 27.5),
]

# Center corner mounting holes of the 4x 216x216mm tiles meeting at (249, 249)
CENTER_STANDOFF_HOLES = [
    (243.0, 243.0),
    (255.0, 243.0),
    (243.0, 255.0),
    (255.0, 255.0),
]

# USBC right-edge slot (cavity opening 28..470 -> right wall x = 470..498)
WALL_IN_MIN = 28.0
WALL_IN_MAX = 470.0
USBC_Y_MIN = 113.0
USBC_Y_MAX = 127.0

STRIP_LEN = BOARD + 2.0 * T_STRIP                              # 510.0 on the outside face, 498.0 on the inside
STRIP_H = T_BASE + 3.0 * T_WALL + T_POCKET + T_SPACER + T_TOP  # 30.0, the whole stack

F_TOP = "01_top_playing_surface_4mm_teak_ply.dxf"
F_SPACER = "02b_pcb_pocket_spacer_2mm_mdf.dxf"
F_RINGS = "05_piece_spacer_rings_2mm_mdf.dxf"
F_STRIPS = "06_side_strips_6mm_teak.dxf"


def new_doc():
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    for name, color in [("CUT", 1), ("SCORE", 5)]:  # AutoCAD colors: 1 = red (through-cut), 5 = blue (surface score)
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    return doc


def add_rect(msp, x0: float, y0: float, x1: float, y1: float, layer: str = "CUT") -> None:
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    for p, q in zip(pts, pts[1:]):
        msp.add_line(p, q, dxfattribs={"layer": layer})


def add_hex_pocket(msp, cx: float, cy: float, flat_to_flat: float = 5.75, layer: str = "CUT") -> None:
    r = flat_to_flat / math.sqrt(3.0)
    pts = [(cx + r * math.cos(i * math.pi / 3.0), cy + r * math.sin(i * math.pi / 3.0)) for i in range(6)]
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})


def add_wall_with_usbc_slot(msp, layer: str = "CUT") -> None:
    """Single closed boundary combining the 498x498 outer rim + 442x442 inner cavity + right USB-C slot."""
    pts = [
        # Outside, from the top of the USB-C slot all the way round to the bottom of it
        (WALL_IN_MAX, USBC_Y_MAX), (BOARD, USBC_Y_MAX), (BOARD, BOARD), (0.0, BOARD), (0.0, 0.0), (BOARD, 0.0), (BOARD, USBC_Y_MIN),
        # Inner cavity, back to the start
        (WALL_IN_MAX, USBC_Y_MIN), (WALL_IN_MAX, WALL_IN_MIN), (WALL_IN_MIN, WALL_IN_MIN), (WALL_IN_MIN, WALL_IN_MAX),
        (WALL_IN_MAX, WALL_IN_MAX), (WALL_IN_MAX, USBC_Y_MAX),
    ]
    for p, q in zip(pts, pts[1:]):
        msp.add_line(p, q, dxfattribs={"layer": layer})


def build_01_top() -> None:
    doc = new_doc()
    msp = doc.modelspace()
    add_rect(msp, 0.0, 0.0, BOARD, BOARD)
    msp.add_circle((LED_CX, LED_CY), 1.6, dxfattribs={"layer": "CUT"})

    # 8x8 active grid (9 lines each axis)
    for i in range(9):
        pos = GRID_MIN + i * SQ
        msp.add_line((GRID_MIN, pos), (GRID_MAX, pos), dxfattribs={"layer": "SCORE"})
        msp.add_line((pos, GRID_MIN), (pos, GRID_MAX), dxfattribs={"layer": "SCORE"})

    # Double hairline SCORE borders (+1.5 mm and +4.0 mm outside playing grid)
    for offset in (1.5, 4.0):
        b0, b1 = GRID_MIN - offset, GRID_MAX + offset
        msp.add_lwpolyline([(b0, b0), (b1, b0), (b1, b1), (b0, b1)], close=True, dxfattribs={"layer": "SCORE"})

    doc.saveas(CAD_DIR / F_TOP)


def _add_pocket_geometry(msp) -> None:
    add_rect(msp, 0.0, 0.0, BOARD, BOARD)

    # 433.5 x 433.5 mm tile pocket (32.25..465.75) joined seamlessly to 21 mm LilyPad LED cradle at (249, 16.5)
    p0, p1 = 32.25, 465.75
    pr = 1.5
    neck_hw = 10.5
    msp.add_line((p0 + pr, p0), (LED_CX - neck_hw, p0), dxfattribs={"layer": "CUT"})
    msp.add_line((LED_CX - neck_hw, p0), (LED_CX - neck_hw, LED_CY), dxfattribs={"layer": "CUT"})
    msp.add_arc((LED_CX, LED_CY), neck_hw, 180, 360, dxfattribs={"layer": "CUT"})
    msp.add_line((LED_CX + neck_hw, LED_CY), (LED_CX + neck_hw, p0), dxfattribs={"layer": "CUT"})
    msp.add_line((LED_CX + neck_hw, p0), (p1 - pr, p0), dxfattribs={"layer": "CUT"})
    msp.add_arc((p1 - pr, p0 + pr), pr, 270, 360, dxfattribs={"layer": "CUT"})
    msp.add_line((p1, p0 + pr), (p1, p1 - pr), dxfattribs={"layer": "CUT"})
    msp.add_arc((p1 - pr, p1 - pr), pr, 0, 90, dxfattribs={"layer": "CUT"})
    msp.add_line((p1 - pr, p1), (p0 + pr, p1), dxfattribs={"layer": "CUT"})
    msp.add_arc((p0 + pr, p1 - pr), pr, 90, 180, dxfattribs={"layer": "CUT"})
    msp.add_line((p0, p1 - pr), (p0, p0 + pr), dxfattribs={"layer": "CUT"})
    msp.add_arc((p0 + pr, p0 + pr), pr, 180, 270, dxfattribs={"layer": "CUT"})


def build_02_pocket() -> None:
    doc = new_doc()
    msp = doc.modelspace()
    _add_pocket_geometry(msp)
    # Free scrap-zone cutouts inside the empty 433.5x433.5 center dropout:
    # 4x Ø12mm (Ø3.2mm ID) x 3mm MDF center-standoff shims (15mm F-F + 3mm shim on top = 18mm) + 2x 24x12mm blocks that hold the USB-C socket
    for sx in (100.0, 120.0, 140.0, 160.0):
        msp.add_circle((sx, 100.0), 6.0, dxfattribs={"layer": "CUT"})
        msp.add_circle((sx, 100.0), 1.6, dxfattribs={"layer": "CUT"})
    for bx in (100.0, 132.0):
        msp.add_lwpolyline([(bx, 124.0), (bx + 24.0, 124.0), (bx + 24.0, 136.0), (bx, 136.0)], close=True, dxfattribs={"layer": "CUT"})
    doc.saveas(CAD_DIR / "02_pcb_pocket_layer_3mm_mdf.dxf")


def build_02b_pocket_spacer() -> None:
    doc = new_doc()
    msp = doc.modelspace()
    _add_pocket_geometry(msp)
    doc.saveas(CAD_DIR / F_SPACER)


def build_03a_ledge_wall() -> None:
    doc = new_doc()
    msp = doc.modelspace()
    add_rect(msp, 0.0, 0.0, BOARD, BOARD)

    # 422 x 422 mm opening (38..460) gives 5.0 mm continuous support ledge under all 4 outer tile rims (33..465)
    # plus 22 x 12 mm front LED wire-drop notch under LilyPad pocket (x=238..260, y=26..38)
    l0, l1 = 38.0, 460.0
    notch_l, notch_r, notch_y = 238.0, 260.0, 26.0
    pts = [
        (l0, l0),
        (notch_l, l0),
        (notch_l, notch_y),
        (notch_r, notch_y),
        (notch_r, l0),
        (l1, l0),
        (l1, l1),
        (l0, l1),
    ]
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "CUT"})
    doc.saveas(CAD_DIR / "03a_frame_wall_solid_6mm_ply.dxf")


def build_03b_middle_nut_wall() -> None:
    doc = new_doc()
    msp = doc.modelspace()
    add_wall_with_usbc_slot(msp, "CUT")
    # Hex pockets for 5.5 mm M3 nuts. The nuts rest on sheet 03c (Z = 9), so tightening pulls 04 and 03c together
    # instead of dragging the nuts out of their pockets. An M3 x 12 mm screw ends at Z = 12, past the 2.4 mm nut.
    for hx, hy in PERIM_HOLES:
        add_hex_pocket(msp, hx, hy, flat_to_flat=5.55, layer="CUT")
    doc.saveas(CAD_DIR / "03b_frame_wall_middle_nut_pockets_6mm_ply.dxf")


def build_03c_bottom_screw_wall() -> None:
    doc = new_doc()
    msp = doc.modelspace()
    add_wall_with_usbc_slot(msp, "CUT")
    # Ø3.5 mm clearance holes for the M3 x 12 mm perimeter screws coming up through 04
    for hx, hy in PERIM_HOLES:
        msp.add_circle((hx, hy), 1.75, dxfattribs={"layer": "CUT"})
    doc.saveas(CAD_DIR / "03c_frame_wall_bottom_screw_holes_6mm_ply.dxf")


def build_04_bottom_cover() -> None:
    doc = new_doc()
    msp = doc.modelspace()
    add_rect(msp, BASE_GAP, BASE_GAP, BOARD - BASE_GAP, BOARD - BASE_GAP)
    for hx, hy in PERIM_HOLES + HUB_HOLES + CENTER_STANDOFF_HOLES:
        msp.add_circle((hx, hy), 1.6, dxfattribs={"layer": "CUT"})
    doc.saveas(CAD_DIR / "04_bottom_cover_plate_3mm_mdf.dxf")


def build_05_spacer_rings() -> None:
    doc = new_doc()
    msp = doc.modelspace()
    # 38 spacer rings (10.5 mm ID for 10 mm N35 magnets, 1.5 or 2 mm thick): 18x 31mm, 14x 37mm, 4x 40mm, 2x 43mm
    specs = ([15.5] * 18) + ([18.5] * 14) + ([20.0] * 4) + ([21.5] * 2)
    cell = 46.0
    cols = 7
    for idx, outer_r in enumerate(specs):
        col = idx % cols
        row = idx // cols
        cx = 25.0 + col * cell
        cy = 25.0 + row * cell
        msp.add_circle((cx, cy), outer_r, dxfattribs={"layer": "CUT"})
        msp.add_circle((cx, cy), 5.25, dxfattribs={"layer": "CUT"})
    doc.saveas(CAD_DIR / F_RINGS)


def build_06_side_strips() -> None:
    """Four teak side strips, seen from outside with the bottom edge down.

    The ends are mitred at 45 degrees through the thickness, which a flat drawing cannot show: the green MITRE lines
    mark where the mitre reaches the inside face. workshop_sheet.pdf has the dimensioned drawing.
    """
    doc = new_doc()
    doc.layers.add("MITRE", color=3)  # 3 = green: reference line, not a cut
    msp = doc.modelspace()
    for i in range(4):
        y0 = i * (STRIP_H + 10.0)
        add_rect(msp, 0.0, y0, STRIP_LEN, y0 + STRIP_H)
        for x in (T_STRIP, STRIP_LEN - T_STRIP):
            msp.add_line((x, y0), (x, y0 + STRIP_H), dxfattribs={"layer": "MITRE"})
    # Right-hand strip (the lowest one): opening in front of the USB-C slot in 03b + 03c. Its left end is the front of the board.
    add_rect(msp, USBC_Y_MIN + T_STRIP, T_BASE, USBC_Y_MAX + T_STRIP, T_BASE + 2.0 * T_WALL)
    doc.saveas(CAD_DIR / F_STRIPS)


def main() -> None:
    CAD_DIR.mkdir(parents=True, exist_ok=True)
    build_01_top()
    build_02_pocket()
    build_02b_pocket_spacer()
    build_03a_ledge_wall()
    build_03b_middle_nut_wall()
    build_03c_bottom_screw_wall()
    build_04_bottom_cover()
    build_05_spacer_rings()
    build_06_side_strips()
    print("Generated 9 DXF files in", CAD_DIR)


if __name__ == "__main__":
    main()
