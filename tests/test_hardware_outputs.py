"""Verification tests for generated KiCad outputs, Gerbers, DXF CAD files, and firmware channel map."""

import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import ezdxf
from ezdxf import bbox

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import generate_cad as cad  # noqa: E402
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")


def _find_kicad_cli() -> Path | None:
    if KICAD_CLI.exists():
        return KICAD_CLI
    found = shutil.which("kicad-cli")
    return Path(found) if found else None


def test_kicad_reports_clean():
    kcli = _find_kicad_cli()
    for board in ("tile_4x4", "controller_hub"):
        bdir = ROOT / "hardware" / "kicad" / board
        sch_path = bdir / f"{board}.kicad_sch"
        pcb_path = bdir / f"{board}.kicad_pcb"
        erc_path = bdir / "erc.rpt"
        drc_path = bdir / "drc.rpt"

        # Guard against stale reports masking schema/layout edits (allow 2s tolerance for --save-board flush)
        assert erc_path.stat().st_mtime + 2.0 >= sch_path.stat().st_mtime, f"{board} erc.rpt is older than schematic"
        assert drc_path.stat().st_mtime + 2.0 >= pcb_path.stat().st_mtime, f"{board} drc.rpt is older than PCB"

        erc = erc_path.read_text(encoding="utf-8")
        drc = drc_path.read_text(encoding="utf-8")
        assert "Errors 0" in erc, f"{board} ERC has errors:\n{erc}"
        assert not re.search(r";\s*error\b", drc), f"{board} DRC has severity=error violations:\n{drc}"
        assert "Found 0 unconnected pads" in drc, f"{board} has unconnected pads:\n{drc}"

        if kcli is not None:
            with tempfile.TemporaryDirectory() as tmp:
                tdir = Path(tmp)
                erc_res = subprocess.run(
                    [str(kcli), "sch", "erc", "--severity-error", "--exit-code-violations", "-o", str(tdir / "e.rpt"), str(sch_path)],
                    capture_output=True, text=True,
                )
                assert erc_res.returncode == 0, f"{board} live ERC failed: {erc_res.stdout}\n{erc_res.stderr}"
                drc_res = subprocess.run(
                    [str(kcli), "pcb", "drc", "--schematic-parity", "--severity-error", "--exit-code-violations", "-o", str(tdir / "d.rpt"), str(pcb_path)],
                    capture_output=True, text=True,
                )
                assert drc_res.returncode == 0, f"{board} live DRC failed: {drc_res.stdout}\n{drc_res.stderr}"

        zpath = bdir / f"{board}_gerbers.zip"
        assert zpath.exists() and zpath.stat().st_size > 1000
        with zipfile.ZipFile(zpath) as zf:
            names = zf.namelist()
            assert any(n.endswith(".gtl") for n in names)
            assert any(n.endswith(".gbl") for n in names)
            assert any(n.endswith(".gm1") for n in names)
            assert any(n.endswith(".drl") for n in names)
            assert not any(n.endswith(".gbr") for n in names), f"Unexpected duplicate .gbr entries in {board}"

    # Specific critic regression checks
    tile_sch = (ROOT / "hardware" / "kicad" / "tile_4x4" / "tile_4x4.kicad_sch").read_text(encoding="utf-8")
    assert "STATUS_LED" not in tile_sch, "Stray J8 STATUS_LED found in tile schematic"
    tile_drc = (ROOT / "hardware" / "kicad" / "tile_4x4" / "drc.rpt").read_text(encoding="utf-8")
    assert "nonmirrored_text_on_back_layer" not in tile_drc, "Unmirrored B.SilkS text in tile_4x4"

    hub_pcb = (ROOT / "hardware" / "kicad" / "controller_hub" / "controller_hub.kicad_pcb").read_text(encoding="utf-8")
    assert "1N4007" in hub_pcb, "Series LED level-shift diode D1 (1N4007) missing from hub PCB"
    assert '"R4"' in hub_pcb and '"1k"' in hub_pcb, "VDD_LED preload resistor R4 (1k) missing from hub PCB"
    assert "ADS1115" in hub_pcb
    assert len(re.findall(r'\(zone\s+\(net "\+3V3"\)', hub_pcb)) >= 2, "Expected +3V3 thermal zones around U1"


def test_dxf_dimensions_and_layers():
    cad_dir = ROOT / "hardware" / "cad"
    expected_files = [
        "01_top_playing_surface_4mm_teak_ply.dxf",
        "02_pcb_pocket_layer_3mm_mdf.dxf",
        "02b_pcb_pocket_spacer_2mm_mdf.dxf",
        "03a_frame_wall_solid_6mm_ply.dxf",
        "03b_frame_wall_middle_nut_pockets_6mm_ply.dxf",
        "03c_frame_wall_bottom_screw_holes_6mm_ply.dxf",
        "04_bottom_cover_plate_3mm_mdf.dxf",
        "05_piece_spacer_rings_2mm_mdf.dxf",
        "06_side_strips_6mm_teak.dxf",
    ]
    assert sorted(p.name for p in cad_dir.glob("*.dxf")) == sorted(expected_files), "Stray or missing DXF in hardware/cad"
    for fn in expected_files:
        p = cad_dir / fn
        assert p.exists(), f"Missing DXF: {fn}"
        doc = ezdxf.readfile(p)
        assert doc.layers.get("CUT").dxf.color == 1, f"CUT must be red in {fn}"
        assert doc.layers.get("SCORE").dxf.color == 5, f"SCORE must be blue in {fn}"
        assert len(list(doc.modelspace().query("TEXT"))) == 0, f"Unexpected TEXT entity in {fn}"
        assert len(list(doc.modelspace().query("MTEXT"))) == 0, f"Unexpected MTEXT entity in {fn}"

    # 01: symmetric 18 grid lines + double hairline SCORE borders + 3.2 mm LED pinhole
    top_msp = ezdxf.readfile(cad_dir / "01_top_playing_surface_4mm_teak_ply.dxf").modelspace()
    circles = [e for e in top_msp.query("CIRCLE") if e.dxf.layer == "CUT"]
    assert any(abs(c.dxf.center.x - 249.0) < 0.01 and abs(c.dxf.center.y - 16.5) < 0.01 and abs(c.dxf.radius - 1.6) < 0.01 for c in circles)
    assert len([e for e in top_msp.query("LINE") if e.dxf.layer == "SCORE"]) >= 18
    assert len([e for e in top_msp.query("LWPOLYLINE") if e.dxf.layer == "SCORE"]) == 2

    # 02 & 02b: glued pocket layers (5 mm combined); 02 waste center holds 4 shims + 2 blocks for the USB-C socket
    pocket_msp = ezdxf.readfile(cad_dir / "02_pcb_pocket_layer_3mm_mdf.dxf").modelspace()
    assert len(list(pocket_msp.query("CIRCLE"))) == 8
    assert len(list(pocket_msp.query("LWPOLYLINE"))) == 2
    pocket_spacer_msp = ezdxf.readfile(cad_dir / "02b_pcb_pocket_spacer_2mm_mdf.dxf").modelspace()
    assert len(list(pocket_spacer_msp.query("LWPOLYLINE"))) == 0

    # 03a: 422x422 continuous 5 mm tile support ledge (38..460) + front wire-drop notch (238..260, y=26..38)
    wall_a_msp = ezdxf.readfile(cad_dir / "03a_frame_wall_solid_6mm_ply.dxf").modelspace()
    polys_a = list(wall_a_msp.query("LWPOLYLINE"))
    assert len(polys_a) == 1
    pts_a = [(round(x, 2), round(y, 2)) for x, y in polys_a[0].get_points("xy")]
    assert (38.0, 38.0) in pts_a and (460.0, 460.0) in pts_a
    assert (238.0, 26.0) in pts_a and (260.0, 26.0) in pts_a

    # 03b (middle, Z = 9..15): 9x snug anti-spin hex pockets for 5.5 mm M3 nuts, resting on 03c so tightening clamps the stack
    wall_b_msp = ezdxf.readfile(cad_dir / "03b_frame_wall_middle_nut_pockets_6mm_ply.dxf").modelspace()
    nut_pockets = list(wall_b_msp.query("LWPOLYLINE"))
    assert len(nut_pockets) == 9 and len(list(wall_b_msp.query("CIRCLE"))) == 0
    nut_centers = []
    for hexagon in nut_pockets:
        pts = list(hexagon.get_points("xy"))
        assert hexagon.closed and len(pts) == 6
        cx, cy = sum(x for x, _ in pts) / 6, sum(y for _, y in pts) / 6
        across_flats = math.dist(pts[0], (cx, cy)) * math.sqrt(3.0)
        assert abs(across_flats - 5.55) < 0.01
        nut_centers.append((round(cx, 2), round(cy, 2)))

    # 03c (bottom, Z = 3..9): 9x Ø3.5 mm clearance holes for the M3x12 screws coming up through 04
    wall_c_msp = ezdxf.readfile(cad_dir / "03c_frame_wall_bottom_screw_holes_6mm_ply.dxf").modelspace()
    wall_c_circles = list(wall_c_msp.query("CIRCLE"))
    assert len(wall_c_circles) == 9 and len(list(wall_c_msp.query("LWPOLYLINE"))) == 0
    assert all(abs(c.dxf.radius - 1.75) < 0.01 for c in wall_c_circles)
    screw_centers = [(round(c.dxf.center.x, 2), round(c.dxf.center.y, 2)) for c in wall_c_circles]
    assert sorted(screw_centers) == sorted(nut_centers), "03b nut pockets and 03c screw holes do not line up"

    # 04: 9 perimeter + 4 hub (90x65) + 4 center standoff holes = 17 circles
    bot_circles = [
        (round(c.dxf.center.x, 2), round(c.dxf.center.y, 2), round(c.dxf.radius, 2))
        for c in ezdxf.readfile(cad_dir / "04_bottom_cover_plate_3mm_mdf.dxf").modelspace().query("CIRCLE")
    ]
    assert len(bot_circles) == 17
    for pt in [(310.0, 157.5, 1.6), (390.0, 212.5, 1.6), (243.0, 243.0, 1.6), (255.0, 255.0, 1.6)]:
        assert pt in bot_circles
    for x, y in screw_centers:
        assert (x, y, 1.6) in bot_circles, f"04 has no hole under the edge screw at {x}, {y}"

    # 05: 38 spacer rings with 10.5 mm ID (r = 5.25) for 10 mm N35 magnets, 1.5 or 2 mm thick
    rings = list(ezdxf.readfile(cad_dir / "05_piece_spacer_rings_2mm_mdf.dxf").modelspace().query("CIRCLE"))
    assert len(rings) == 76
    assert sum(1 for c in rings if abs(c.dxf.radius - 5.25) < 0.01) == 38


def _cut_lines(msp):
    """CUT lines as a set of end-point pairs, in no particular direction."""
    return {
        frozenset({(round(e.dxf.start.x, 2), round(e.dxf.start.y, 2)), (round(e.dxf.end.x, 2), round(e.dxf.end.y, 2))})
        for e in msp.query("LINE") if e.dxf.layer == "CUT"
    }


def _rect(x0, y0, x1, y1):
    x0, y0, x1, y1 = (round(v, 2) for v in (x0, y0, x1, y1))
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return {frozenset({pts[i], pts[(i + 1) % 4]}) for i in range(4)}


def test_side_strips_fit_the_stack():
    cad_dir = ROOT / "hardware" / "cad"

    # The strips are glued to the sides, so every sheet needs square corners and the same 498 mm outline.
    # 04 is 0.5 mm smaller all round, so it still drops out between the strips.
    for p in sorted(cad_dir.glob("0[1-4]*.dxf")):
        msp = ezdxf.readfile(p).modelspace()
        lo, hi = (0.5, 497.5) if p.name.startswith("04") else (0.0, 498.0)
        ext = bbox.extents(e for e in msp if e.dxf.layer == "CUT")
        assert [round(v, 2) for v in (*ext.extmin.vec2, *ext.extmax.vec2)] == [lo, lo, hi, hi], p.name
        ends = [pt for line in _cut_lines(msp) for pt in line]
        for corner in [(lo, lo), (hi, lo), (hi, hi), (lo, hi)]:
            assert ends.count(corner) == 2, f"{p.name} has no square corner at {corner}"

    # 06: four strips, as high as all the sheets together, with the USB-C opening in the right-hand one
    stack = cad.T_BASE + 3 * cad.T_WALL + cad.T_POCKET + cad.T_SPACER + cad.T_TOP
    length = 498.0 + 2 * cad.T_STRIP
    doc = ezdxf.readfile(cad_dir / "06_side_strips_6mm_teak.dxf")
    lines = _cut_lines(doc.modelspace())
    expected = _rect(113.0 + cad.T_STRIP, cad.T_BASE, 127.0 + cad.T_STRIP, cad.T_BASE + 2 * cad.T_WALL)
    for i in range(4):
        expected |= _rect(0.0, i * (stack + 10.0), length, i * (stack + 10.0) + stack)
    assert lines == expected, "06 does not match the thicknesses in generate_cad.py: run it again"
    assert doc.layers.get("MITRE").dxf.color == 3, "MITRE must be green, it is not a cut"
    assert len(doc.modelspace().query('LINE[layer=="MITRE"]')) == 8

    assert (cad_dir / "workshop_sheet.pdf").read_bytes().startswith(b"%PDF")


def test_guide_links_resolve():
    for md in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
        links = [t for t in re.findall(r"\]\(([^)\s]+)\)", md.read_text(encoding="utf-8")) if not t.startswith(("http", "#"))]
        assert links, f"{md.name} links to no project files"
        for target in links:
            assert not target.startswith("file:"), f"{md.name} has a link that only works on one PC: {target}"
            assert (md.parent / target.split("#")[0]).exists(), f"{md.name} links to a missing file: {target}"


def test_tile_channel_map_parity_with_firmware():
    # Parse kTileChannelMap in board_scanner.h and verify it matches generate_pcbs.py sq_map + magnet polarity
    hdr = (ROOT / "firmware" / "src" / "board_scanner.h").read_text(encoding="utf-8")
    assert re.search(r"whitePositiveDelta\s*=\s*false\s*;", hdr), "OH49E North-down requires whitePositiveDelta = false"
    main_cpp = (ROOT / "firmware" / "src" / "main.cpp").read_text(encoding="utf-8")
    assert "setTxTimeoutMs(0)" in main_cpp, "Missing non-blocking USB-CDC TX timeout for 5V adapter boot"
    assert "Adafruit_NeoPixel" in main_cpp, "Use separate Adafruit_NeoPixel instances instead of conflicting neopixelWrite"
    assert "awaitingInitialSetup" in main_cpp, "Missing initial empty-to-setup quiet transition guard"
    eng_cpp = (ROOT / "firmware" / "src" / "chess_engine.cpp").read_text(encoding="utf-8")
    assert "kPlacedFirst" in eng_cpp, "Missing King-then-Rook castling intermediate tolerance"
    m = re.search(r"kTileChannelMap\[4\]\[4\]\s*=\s*\{(.*?)\};", hdr, re.S)
    assert m, "kTileChannelMap not found"
    body = re.sub(r"//.*", "", m.group(1))
    nums = [int(x) for x in re.findall(r"\b\d+\b", body)]
    assert len(nums) == 16 and sorted(nums) == list(range(16))
    # Expected from generate_pcbs.py:
    expected = [
        1, 0, 15, 14,
        3, 2, 13, 12,
        5, 4, 11, 10,
        7, 6, 9, 8,
    ]
    assert nums == expected
