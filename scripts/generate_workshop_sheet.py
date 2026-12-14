"""Draw hardware/cad/workshop_sheet.pdf for the cutting shop or carpenter.

Page 1: parts list. Page 2: the mitred teak side strips. Page 3: which squares to stain.
All sizes come from generate_cad.py.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Circle, Polygon, Rectangle

import generate_cad as c

OUT = c.CAD_DIR / "workshop_sheet.pdf"
TEAK, DARK, INK, MUTED = "#e3bf8c", "#6b4427", "#1d1d1d", "#555555"
SHEET = f"{c.BOARD:.0f} x {c.BOARD:.0f}"
BASE = f"{c.BOARD - 2 * c.BASE_GAP:.0f} x {c.BOARD - 2 * c.BASE_GAP:.0f}"

PARTS = [
    (c.F_TOP, "Teak-faced plywood,\nstraight grain (quarter cut)", c.T_TOP, SHEET, "Engrave the blue lines on the teak side.\nKeep this side free of burn marks."),
    ("02_pcb_pocket_layer_3mm_mdf.dxf", "MDF", c.T_POCKET, SHEET, "Keep the 4 round discs and 2 small\nblocks cut from the middle."),
    (c.F_SPACER, "MDF", c.T_SPACER, SHEET, ""),
    ("03a_frame_wall_solid_6mm_ply.dxf", "Plywood", c.T_WALL, SHEET, ""),
    ("03b_frame_wall_middle_nut_pockets_6mm_ply.dxf", "Plywood", c.T_WALL, SHEET, "The 9 hexagon holes hold M3 nuts:\n5.55 mm across the flats."),
    ("03c_frame_wall_bottom_screw_holes_6mm_ply.dxf", "Plywood", c.T_WALL, SHEET, ""),
    ("04_bottom_cover_plate_3mm_mdf.dxf", "MDF", c.T_BASE, BASE, "1 mm smaller than the other sheets\non purpose."),
    (c.F_RINGS, "MDF", c.T_SPACER, "38 rings", "31 to 43 mm across, each with\na 10.5 mm hole."),
    (c.F_STRIPS, "Solid teak, colour close\nto sheet 01", c.T_STRIP, f"{c.STRIP_LEN:.0f} x {c.STRIP_H:.0f}\n4 pieces", "Ends mitred at 45 degrees. See page 2."),
]

STACK = " + ".join(f"{t:g}" for t in (c.T_BASE, c.T_WALL, c.T_WALL, c.T_WALL, c.T_POCKET, c.T_SPACER, c.T_TOP))
NOTES = [
    ("Scale", "All files are full size (1:1) in millimetres. Cut one of each."),
    ("Line colours", "Red = cut through.  Blue (sheet 01 only) = engrave a thin line about 0.2 mm deep.\n"
                     "Green (strips only) = do not cut. It marks where the mitre ends on the inside face."),
    ("Thickness", f"Please measure every sheet before cutting and send us the real numbers. The sheets are stacked\n"
                  f"to {c.STRIP_H:g} mm ({STACK}), and the teak strips must match that height."),
    ("Finishing", "Finish the teak side of sheet 01 (page 3 shows the dark squares) and the outside face and long edges of the strips.\n"
                  "Keep bare, because it gets glued: 35 mm along all four edges on the back of sheet 01, and the inside faces and\n"
                  "mitres of the strips. One clear coat on the rest of the back helps the thin sheet stay flat."),
    ("Test piece", "First, please finish one 100 x 100 mm piece of the same teak plywood: one engraved line across the middle,\n"
                   "walnut stain on one half, clear matt coat over all of it. We will check it before you do the real parts."),
]


def new_page(title: str):
    fig = plt.figure(figsize=(11.69, 8.27))
    fig.text(0.05, 0.93, title, fontsize=18, weight="bold", color=INK, va="center")
    return fig


def dim(ax, p, q, text, offset=(0.0, 0.0), **kw) -> None:
    """Dimension arrow from p to q with its text beside the middle."""
    ax.annotate("", p, q, arrowprops=dict(arrowstyle="<->", color=INK, lw=0.9, shrinkA=0, shrinkB=0))
    ax.text((p[0] + q[0]) / 2 + offset[0], (p[1] + q[1]) / 2 + offset[1], text, color=INK, fontsize=10, ha="center", va="center", **kw)


def page_parts():
    fig = new_page("Wooden chessboard: parts to cut")
    cols = [0.05, 0.37, 0.545, 0.635, 0.725]
    y = 0.865
    for x, head in zip(cols, ("File", "Material", "Thickness", "Size (mm)", "Please note")):
        fig.text(x, y, head, fontsize=10, weight="bold", color=INK, va="center")
    y -= 0.032
    for name, material, thick, size, note in PARTS:
        fig.add_artist(plt.Line2D([0.05, 0.95], [y + 0.013] * 2, color="#c8c8c8", lw=0.7))
        for x, text in zip(cols, (name, material, f"{thick:g} mm", size, note)):
            fig.text(x, y - 0.012, text, fontsize=9, color=INK, va="center", linespacing=1.25)
        y -= 0.051
    fig.add_artist(plt.Line2D([0.05, 0.95], [y + 0.013] * 2, color="#c8c8c8", lw=0.7))
    y -= 0.022
    for head, text in NOTES:
        fig.text(0.05, y, head, fontsize=10, weight="bold", color=INK, va="top")
        fig.text(0.16, y, text, fontsize=10, color=INK, va="top", linespacing=1.4)
        y -= 0.033 + 0.024 * text.count("\n")
    return fig


def page_strips():
    t, w, n, h = c.T_STRIP, c.BOARD, c.STRIP_LEN, c.STRIP_H
    fig = new_page(f"06  Teak side strips: 4 pieces, {t:g} mm thick, {h:g} mm high")

    # Right-hand strip from outside
    ax = fig.add_axes([0.05, 0.63, 0.90, 0.24])
    ax.set_title("Right-hand strip, seen from outside. The other three are the same, without the opening.", loc="left", fontsize=11, color=INK)
    ax.add_patch(Rectangle((0, 0), n, h, fc=TEAK, ec=INK, lw=1.1))
    x0, x1, z0, z1 = c.USBC_Y_MIN + t, c.USBC_Y_MAX + t, c.T_BASE, c.T_BASE + 2 * c.T_WALL
    ax.add_patch(Rectangle((x0, z0), x1 - x0, z1 - z0, fc="white", ec=INK, lw=1.1))
    dim(ax, (0, h + 9), (n, h + 9), f"{n:g} (outside face)", (0, 6))
    dim(ax, (0, -8), (x0, -8), f"{x0:g}", (0, -6))
    dim(ax, (n + 8, 0), (n + 8, h), f"{h:g}", (9, 0))
    ax.annotate(f"Opening {x1 - x0:g} wide x {z1 - z0:g} high, {z0:g} above the bottom edge", (x1, (z0 + z1) / 2), (x1 + 35, h / 2),
                fontsize=10, color=INK, va="center", arrowprops=dict(arrowstyle="->", color=INK, lw=0.9))
    ax.text(-6, h / 2, "FRONT", rotation=90, fontsize=9, weight="bold", color=INK, ha="right", va="center")
    ax.set_xlim(-22, n + 30); ax.set_ylim(-20, h + 22)

    # Plan view
    ax2 = fig.add_axes([0.05, 0.05, 0.50, 0.52])
    ax2.set_title("All four strips round the board, seen from above", loc="left", fontsize=11, color=INK)
    outer, inner = [(-t, -t), (w + t, -t), (w + t, w + t), (-t, w + t)], [(0, 0), (w, 0), (w, w), (0, w)]
    for i in range(4):
        j = (i + 1) % 4
        ax2.add_patch(Polygon([outer[i], outer[j], inner[j], inner[i]], fc=TEAK, ec=INK, lw=0.9))
    for text, x, y, rot in (("FRONT", w / 2, 22, 0), ("BACK", w / 2, w - 22, 0), ("LEFT", 22, w / 2, 90), ("RIGHT", w - 22, w / 2, 90)):
        ax2.text(x, y, text, fontsize=10, weight="bold", color=INK, ha="center", va="center", rotation=rot)
    dim(ax2, (0, 90), (w, 90), f"{w:g} inside = the finished stack", (0, 18))
    dim(ax2, (-t, -32), (w + t, -32), f"{n:g} outside", (0, -18))
    ax2.annotate("opening", (w + t, (c.USBC_Y_MIN + c.USBC_Y_MAX) / 2), (w + 60, 190), fontsize=10, color=INK, ha="center", arrowprops=dict(arrowstyle="->", color=INK, lw=0.9))
    ax2.set_xlim(-25, w + 100); ax2.set_ylim(-65, w + 15)

    # Corner detail
    ax3 = fig.add_axes([0.62, 0.17, 0.33, 0.36])
    ax3.set_title("Corner from above, enlarged", loc="left", fontsize=11, color=INK)
    ax3.add_patch(Polygon([(0, 0), (34, 0), (34, t), (t, t)], fc=TEAK, ec=INK, lw=1.2))
    ax3.add_patch(Polygon([(0, 0), (0, 25), (t, 25), (t, t)], fc=TEAK, ec=INK, lw=1.2))
    dim(ax3, (36.5, 0), (36.5, t), f"{t:g}", (2.4, 0))
    ax3.annotate("45 degrees", (t / 2, t / 2), (15, 14), fontsize=10, color=INK, arrowprops=dict(arrowstyle="->", color=INK, lw=0.9))
    ax3.text(20, -2.2, "outside", fontsize=9, color=MUTED, ha="center", va="center")
    ax3.text(22, t + 1.6, "inside", fontsize=9, color=MUTED, ha="center", va="center")
    ax3.set_xlim(-3, 43); ax3.set_ylim(-5, 27)
    fig.text(0.62, 0.135, "If you can, cut the mitres last and fit them\nto the finished stack. Grain runs along the length.", fontsize=10, color=INK, va="top", linespacing=1.4)

    for a in (ax, ax2, ax3):
        a.set_aspect("equal"); a.axis("off")
    return fig


def page_stain():
    fig = new_page("Which squares to stain (sheet 01, teak side, seen from above)")
    ax = fig.add_axes([0.05, 0.05, 0.60, 0.83])
    ax.add_patch(Rectangle((0, 0), c.BOARD, c.BOARD, fc=TEAK, ec=INK, lw=1.2))
    for col in range(8):
        for row in range(8):
            if (col + row) % 2 == 0:
                ax.add_patch(Rectangle((c.GRID_MIN + col * c.SQ, c.GRID_MIN + row * c.SQ), c.SQ, c.SQ, fc=DARK, ec="none"))
    for off in (0.0, 1.5, 4.0):
        size = c.GRID_MAX - c.GRID_MIN + 2 * off
        ax.add_patch(Rectangle((c.GRID_MIN - off, c.GRID_MIN - off), size, size, fill=False, ec=INK, lw=0.6))
    ax.add_patch(Circle((c.LED_CX, c.LED_CY), 3.2, fc="white", ec=INK, lw=1.2))
    ax.annotate("small hole = FRONT", (c.LED_CX, c.LED_CY - 4), (c.LED_CX, -26), fontsize=11, weight="bold", color=INK, ha="center", va="center",
                arrowprops=dict(arrowstyle="->", color=INK, lw=1.0))
    ax.set_xlim(-5, c.BOARD + 5); ax.set_ylim(-38, c.BOARD + 5); ax.set_aspect("equal"); ax.axis("off")

    x = 0.68
    ax_key = fig.add_axes([x, 0.70, 0.04, 0.12]); ax_key.axis("off"); ax_key.set_xlim(0, 1); ax_key.set_ylim(0, 2.1)
    ax_key.add_patch(Rectangle((0, 1.15), 1, 0.85, fc=DARK, ec=INK, lw=0.8)); ax_key.add_patch(Rectangle((0, 0), 1, 0.85, fc=TEAK, ec=INK, lw=0.8))
    fig.text(x + 0.05, 0.790, "32 squares: dark walnut stain", fontsize=11, color=INK, va="center")
    fig.text(x + 0.05, 0.724, "32 squares and the border:\nnatural teak, no stain", fontsize=11, color=INK, va="center", linespacing=1.3)
    fig.text(x, 0.63, "With the small hole towards you,\nthe front-left corner square is dark.", fontsize=11, weight="bold", color=INK, va="top", linespacing=1.4)
    fig.text(x, 0.53, "Then a clear matt coat over the\nwhole teak side.\n\nSand lightly, by hand only:\nthe teak layer is thin.\n\nKeep the small hole open.", fontsize=11, color=INK, va="top", linespacing=1.5)
    return fig


def main() -> None:
    with PdfPages(OUT, metadata={"Title": "Wooden chessboard: workshop sheet", "CreationDate": None}) as pdf:
        for page in (page_parts(), page_strips(), page_stain()):
            pdf.savefig(page)
            plt.close(page)
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
