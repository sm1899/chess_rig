"""Generate KiCad 10 schematics, routed 2-layer PCBs, and project files for chess_rig.

Boards generated:
1. hardware/kicad/tile_4x4/tile_4x4.{kicad_pro,kicad_sch,kicad_pcb}
   - 216.0 x 216.0 mm 2-layer PCB (4x4 squares at 54.0 mm pitch)
   - 16x OH49E linear Hall sensors (TO-92 lying flat on F.Cu, printed side up)
   - 1x CD74HC4067M (SOIC-24W on B.Cu) + 1x 1x08 2.54 mm header + decoupling caps
   - 4x M3 mounting holes

2. hardware/kicad/controller_hub/controller_hub.{kicad_pro,kicad_sch,kicad_pcb}
   - 90.0 x 65.0 mm 2-layer PCB (v1.2: spaced perimeter headers + 1N4007 LED level diode)
   - SOT-223 3.3 V LDO powered from the ESP32-S3 board's 5V pin (AMS1117-3.3, or TLV1117LV33DCYR: same pins, lower dropout)
   - 1x10 flush header for standard ADS1115 16-bit I2C ADC breakout module
   - 4x 1x08 perimeter headers for the four 4x4 sensor tiles (J1..J4, outward right-angle or direct solder)
   - 1x09 perimeter header for ESP32-S3-DevKitC-1 harness (J6: +5V, GND, S0..S3, SDA, SCL, LED_SIG)
   - 1N4007 series diode (D1: +5V -> VDD_LED ~4.3V) + 330R resistor (R3) + 1x03 header (J8) for 20 mm LilyPad WS2812 LED
   - 1x04 I2C expansion header (J7) + 4.7k I2C pull-ups + bulk/filter caps
"""

from __future__ import annotations

import heapq
import json
import math
import re
import uuid
from pathlib import Path

KICAD_SYM_DIR = Path(r"C:\Program Files\KiCad\10.0\share\kicad\symbols")
KICAD_FP_DIR = Path(r"C:\Program Files\KiCad\10.0\share\kicad\footprints")
KICAD_BLANK_PRO = Path(r"C:\Program Files\KiCad\10.0\share\kicad\template\kicad.kicad_pro")
ROOT = Path(__file__).resolve().parent.parent
KICAD_OUT = ROOT / "hardware" / "kicad"

UUID_NS = uuid.UUID("7f342524-5c9e-4c72-9d64-32f28bb21c01")
_uid_counter = 0


def uid(tag: str = "item") -> str:
    global _uid_counter
    _uid_counter += 1
    return str(uuid.uuid5(UUID_NS, f"{tag}:{_uid_counter}"))


def extract_symbol_block(filename: str, sym_name: str, lib_prefix: str, flatten_from: str | None = None) -> str:
    txt = (KICAD_SYM_DIR / filename).read_text(encoding="utf-8")

    def find_raw(name: str) -> str:
        m = re.search(rf'\t\(symbol "{re.escape(name)}"', txt)
        if not m:
            raise ValueError(f"Symbol {name} not found in {filename}")
        idx = m.start()
        depth = 0
        for i, ch in enumerate(txt[idx:], idx):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return txt[idx : i + 1]
        raise ValueError(f"Unclosed symbol {name}")

    if flatten_from:
        parent_blk = find_raw(flatten_from)
        child_blk = find_raw(sym_name)
        # Replace parent's symbol name & properties from child, removing (extends ...)
        blk = parent_blk.replace(f'(symbol "{flatten_from}"', f'(symbol "{lib_prefix}:{sym_name}"', 1)
        blk = blk.replace(f'(symbol "{flatten_from}_', f'(symbol "{sym_name}_')
        for prop in ["Value", "Footprint", "Datasheet", "Description"]:
            pm = re.search(rf'(\(property "{prop}".*?\n\t\t\))', child_blk, re.S)
            if pm:
                blk = re.sub(rf'\(property "{prop}".*?\n\t\t\)', pm.group(1), blk, count=1, flags=re.S)
    else:
        blk = find_raw(sym_name)
        blk = blk.replace(f'(symbol "{sym_name}"', f'(symbol "{lib_prefix}:{sym_name}"', 1)

    return "\n".join("\t" + line if line else "" for line in blk.splitlines())


def load_footprint_raw(rel_path: str) -> str:
    return (KICAD_FP_DIR / rel_path).read_text(encoding="utf-8")


def mirror_y_in_fp(txt: str) -> str:
    """Mirror local Y coordinates and swap F.<->B. layers for placing a footprint on B.Cu."""
    out = []
    for line in txt.splitlines():
        s = re.sub(
            r'"(F|B)\.(Cu|Mask|Paste|SilkS|Fab|CrtYd)"',
            lambda m: f'"{("B" if m.group(1)=="F" else "F")}.{m.group(2)}"',
            line,
        )

        def neg_at(m):
            cmd, x, y, rest = m.group(1), m.group(2), m.group(3), m.group(4) or ""
            ny = f"{-float(y):g}"
            if rest.strip():
                ang = -float(rest.strip())
                return f"({cmd} {x} {ny} {ang:g})"
            return f"({cmd} {x} {ny})"

        s = re.sub(r'\((at|start|end|center|mid)\s+([-0-9.]+)\s+([-0-9.]+)(\s+[-0-9.]+)?\)', neg_at, s)
        s = re.sub(r'\(xy\s+([-0-9.]+)\s+([-0-9.]+)\)', lambda m: f'(xy {m.group(1)} {-float(m.group(2)):g})', s)
        out.append(s)
    joined = "\n".join(out)
    # Mirror all B.SilkS / B.Fab text inside effects blocks so back-side labels read cleanly
    def add_mirror(m):
        blk = m.group(0)
        if "(justify" in blk:
            return blk
        return blk + "\n\t\t\t(justify mirror)"
    joined = re.sub(r'\(font\s*\n\t+\(size [^)]+\)\s*\n\t+\(thickness [^)]+\)\s*\n\t+\)', add_mirror, joined)
    return joined


class PadRecord:
    def __init__(self, pnum: str, net_id: int, wx: float, wy: float, sx: float, sy: float, layers: str):
        self.pnum = pnum
        self.net_id = net_id
        self.wx = wx
        self.wy = wy
        self.sx = sx
        self.sy = sy
        self.layers = layers  # "F.Cu", "B.Cu", or "*.Cu"


def patch_pads_balanced(
    inner: str,
    x: float,
    y: float,
    rot: float,
    pad_nets: dict[str, tuple[int, str]] | None,
) -> tuple[str, dict[str, PadRecord]]:
    pad_records: dict[str, PadRecord] = {}
    rad = math.radians(rot)
    cos_r = math.cos(rad)
    sin_r = math.sin(rad)

    out_parts: list[str] = []
    pos = 0
    while True:
        idx = inner.find("(pad ", pos)
        if idx == -1:
            out_parts.append(inner[pos:])
            break
        out_parts.append(inner[pos:idx])
        depth = 0
        end = idx
        for i, ch in enumerate(inner[idx:], idx):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        body = inner[idx:end]
        p_m = re.match(r'\(pad "([^"]*)"\s+(\S+)', body)
        pnum = p_m.group(1) if p_m else ""
        ptype = p_m.group(2) if p_m else "thru_hole"
        at_m = re.search(r'\(at\s+([-0-9.]+)\s+([-0-9.]+)(?:\s+([-0-9.]+))?\)', body)
        sz_m = re.search(r'\(size\s+([-0-9.]+)\s+([-0-9.]+)\)', body)
        ly_m = re.search(r'\(layers\s+([^)]+)\)', body)
        nid = 0
        if pad_nets and pnum in pad_nets:
            nid, nname = pad_nets[pnum]
            if "(net " not in body:
                body = body[:-1].rstrip() + f'\n\t\t\t(net {nid} "{nname}")\n\t\t)'
        if at_m and sz_m:
            lx, ly = float(at_m.group(1)), float(at_m.group(2))
            sx, sy = float(sz_m.group(1)), float(sz_m.group(2))
            pad_ang = float(at_m.group(3)) if at_m.group(3) else 0.0
            total_ang = (rot + pad_ang) % 180
            if abs(total_ang - 90) < 45:
                sx, sy = sy, sx
            wx = round(x + lx * cos_r + ly * sin_r, 4)
            wy = round(y - lx * sin_r + ly * cos_r, 4)
            lstr = ly_m.group(1) if ly_m else ""
            if '"*.Cu"' in lstr or ptype == "thru_hole":
                layer_kind = "*.Cu"
            elif '"B.Cu"' in lstr:
                layer_kind = "B.Cu"
            else:
                layer_kind = "F.Cu"
            pad_records[pnum] = PadRecord(pnum, nid, wx, wy, sx, sy, layer_kind)
        out_parts.append(body)
        pos = end
    return "".join(out_parts), pad_records


def build_footprint_instance(
    fp_lib_name: str,
    rel_fp_path: str,
    ref: str,
    val: str,
    x: float,
    y: float,
    rot: float = 0.0,
    layer: str = "F.Cu",
    pad_nets: dict[str, tuple[int, str]] | None = None,
    ref_offset: tuple[float, float] | None = None,
    hide_val: bool = True,
) -> tuple[str, dict[str, PadRecord]]:
    raw = load_footprint_raw(rel_fp_path)
    if layer == "B.Cu":
        raw = mirror_y_in_fp(raw)

    first_nl = raw.find("\n")
    inner = raw[first_nl + 1 : raw.rfind(")")]
    inner = re.sub(r'^\t\(version [^\n]+\n', "", inner, flags=re.M)
    inner = re.sub(r'^\t\(generator [^\n]+\n', "", inner, flags=re.M)
    inner = re.sub(r'^\t\(generator_version [^\n]+\n', "", inner, flags=re.M)
    inner = re.sub(r'^\t\(layer "[^"]+"\)\n', "", inner, flags=re.M)

    inner = re.sub(r'(\(property "Reference" )"[^"]+"', rf'\1"{ref}"', inner, count=1)
    inner = re.sub(r'(\(property "Value" )"[^"]+"', rf'\1"{val}"', inner, count=1)

    if hide_val:
        def hide_prop(m):
            blk = m.group(0)
            if "(hide yes)" not in blk:
                blk = blk.replace('(effects', '(hide yes)\n\t\t\t(effects', 1)
            return blk

        inner = re.sub(r'\(property "Value".*?\n\t\t\)', hide_prop, inner, count=1, flags=re.S)

    if ref_offset is not None:
        rx, ry = ref_offset
        inner = re.sub(
            r'(\(property "Reference" "[^"]+"\s+\(at )[-0-9.]+ [-0-9.]+([^)]*\))',
            rf'\g<1>{rx:.3f} {ry:.3f}\2',
            inner,
            count=1,
        )

    inner = re.sub(r'\(uuid "[^"]+"\)', lambda _: f'(uuid "{uid("fp_elem")}")', inner)
    inner, pad_records = patch_pads_balanced(inner, x, y, rot, pad_nets)

    at_str = f"{x:.4f} {y:.4f}" if rot == 0 else f"{x:.4f} {y:.4f} {rot:g}"
    fp_sexp = (
        f'\t(footprint "{fp_lib_name}"\n'
        f'\t\t(layer "{layer}")\n'
        f'\t\t(uuid "{uid("fp")}")\n'
        f'\t\t(at {at_str})\n'
        f'{inner}\n'
        f'\t)'
    )
    return fp_sexp, pad_records


class GridRouter:
    """2-layer Manhattan A* PCB router on a uniform 0.5 mm grid."""

    def __init__(self, width_mm: float, height_mm: float, step_mm: float = 0.5):
        self.step = step_mm
        self.nx = int(round(width_mm / step_mm)) + 1
        self.ny = int(round(height_mm / step_mm)) + 1
        # owner[layer][ix][iy] = net_id (-1 = blocked/edge, 0 = free, >0 = net_id)
        self.owner = [
            [[0] * self.ny for _ in range(self.nx)],
            [[0] * self.ny for _ in range(self.nx)],
        ]
        self.cell_width = [
            [[0.0] * self.ny for _ in range(self.nx)],
            [[0.0] * self.ny for _ in range(self.nx)],
        ]
        self.via_owner = [[0] * self.ny for _ in range(self.nx)]
        # Keep 1.0 mm border margin
        margin_cells = int(math.ceil(1.0 / step_mm))
        for l in (0, 1):
            for ix in range(self.nx):
                for iy in range(self.ny):
                    if ix < margin_cells or ix >= self.nx - margin_cells or iy < margin_cells or iy >= self.ny - margin_cells:
                        self.owner[l][ix][iy] = -1
                        self.via_owner[ix][iy] = -1

        self.pads: list[PadRecord] = []
        self.segments: list[str] = []
        self.vias: list[str] = []

    def to_grid(self, x: float, y: float) -> tuple[int, int]:
        ix = max(0, min(self.nx - 1, int(round(x / self.step))))
        iy = max(0, min(self.ny - 1, int(round(y / self.step))))
        return ix, iy

    def to_mm(self, ix: int, iy: int) -> tuple[float, float]:
        return round(ix * self.step, 4), round(iy * self.step, 4)

    def register_pads(self, pads: list[PadRecord]) -> None:
        self.pads.extend(pads)

    def _pad_blocked(self, l: int, ix: int, iy: int, net_id: int, for_via: bool = False, width: float = 0.25) -> bool:
        x, y = self.to_mm(ix, iy)
        lname = "F.Cu" if l == 0 else "B.Cu"
        extra = 0.62 if for_via else (0.48 if width > 0.28 else 0.38)
        for p in self.pads:
            if p.net_id == net_id and not for_via:
                continue
            if p.net_id == net_id and for_via:
                if abs(x - p.wx) <= p.sx * 0.5 + 0.50 and abs(y - p.wy) <= p.sy * 0.5 + 0.50:
                    return True
                continue
            pad_extra = 0.50 if (p.net_id == 2 and p.layers == "*.Cu") else extra
            if for_via or p.layers == "*.Cu" or p.layers == lname:
                if abs(x - p.wx) <= p.sx * 0.5 + pad_extra and abs(y - p.wy) <= p.sy * 0.5 + pad_extra:
                    return True
        return False

    def _cell_ok(self, l: int, ix: int, iy: int, net_id: int, width: float = 0.25) -> bool:
        if ix < 0 or ix >= self.nx or iy < 0 or iy >= self.ny:
            return False
        o = self.owner[l][ix][iy]
        if o == -1 or (o != 0 and o != net_id):
            return False
        # Never pass within 0.5 mm (8-neighbor) of any via belonging to another net
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx_, ny_ = ix + dx, iy + dy
                if 0 <= nx_ < self.nx and 0 <= ny_ < self.ny:
                    vo = self.via_owner[nx_][ny_]
                    if vo == -1 or (vo != 0 and vo != net_id):
                        return False
        # Require extra 0.5 mm buffer only if this track or neighbor track is wider than 0.28 mm
        need_buf = width > 0.28
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nx_, ny_ = ix + dx, iy + dy
            if 0 <= nx_ < self.nx and 0 <= ny_ < self.ny:
                no = self.owner[l][nx_][ny_]
                if no == -1 or (no != 0 and no != net_id and (need_buf or self.cell_width[l][nx_][ny_] > 0.28)):
                    return False
        return not self._pad_blocked(l, ix, iy, net_id, for_via=False, width=width)

    def _via_ok(self, ix: int, iy: int, net_id: int) -> bool:
        if ix < 0 or ix >= self.nx or iy < 0 or iy >= self.ny:
            return False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx_, ny_ = ix + dx, iy + dy
                if 0 <= nx_ < self.nx and 0 <= ny_ < self.ny:
                    vo = self.via_owner[nx_][ny_]
                    if vo != 0:
                        return False
                    for l in (0, 1):
                        o = self.owner[l][nx_][ny_]
                        if o == -1 or (o != 0 and o != net_id):
                            return False
        return not self._pad_blocked(0, ix, iy, net_id, for_via=True)

    def add_manual_segment(self, x1: float, y1: float, x2: float, y2: float, width: float, layer: str, net_id: int) -> None:
        self.segments.append(pcb_segment(x1, y1, x2, y2, width, layer, net_id))
        l = 0 if layer == "F.Cu" else 1
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(math.ceil(dist / (self.step * 0.5))))
        for i in range(steps + 1):
            t = i / steps
            ix, iy = self.to_grid(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
            self.owner[l][ix][iy] = net_id
            self.cell_width[l][ix][iy] = max(self.cell_width[l][ix][iy], width)

    def add_manual_via(self, x: float, y: float, net_id: int) -> None:
        self.vias.append(pcb_via(x, y, net_id))
        ix, iy = self.to_grid(x, y)
        self.via_owner[ix][iy] = net_id
        self.owner[0][ix][iy] = net_id
        self.owner[1][ix][iy] = net_id

    def route_point_to_point(
        self,
        net_id: int,
        p1: tuple[float, float, int],  # (x, y, layer_0_or_1_or_neg1_for_tht)
        p2: tuple[float, float, int],
        width: float = 0.25,
        prefer_layer: int = 1,
    ) -> None:
        x1, y1, l1 = p1
        x2, y2, l2 = p2
        gx1, gy1 = self.to_grid(x1, y1)
        gx2, gy2 = self.to_grid(x2, y2)

        start_layers = [0, 1] if l1 == -1 else [l1]
        goal_layers = [0, 1] if l2 == -1 else [l2]

        # A* over (layer, ix, iy, dir_idx) where dir_idx tracks bend penalty
        pq: list[tuple[float, int, int, int, int]] = []
        best: dict[tuple[int, int, int], float] = {}
        parent: dict[tuple[int, int, int], tuple[int, int, int] | None] = {}

        for sl in start_layers:
            st = (sl, gx1, gy1)
            h = abs(gx2 - gx1) + abs(gy2 - gy1)
            heapq.heappush(pq, (h, 0, sl, gx1, gy1))
            best[st] = 0.0
            parent[st] = None

        found: tuple[int, int, int] | None = None
        goal_set = {(gl, gx2, gy2) for gl in goal_layers}

        while pq:
            f, g, l, ix, iy = heapq.heappop(pq)
            st = (l, ix, iy)
            if st in goal_set:
                found = st
                break
            if g > best.get(st, 1e18) + 1e-6:
                continue

            # 4-way moves
            for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                nx_, ny_ = ix + dx, iy + dy
                nst = (l, nx_, ny_)
                if nst not in goal_set and not self._cell_ok(l, nx_, ny_, net_id, width):
                    continue
                layer_pen = 0.0 if l == prefer_layer else 0.15
                # Mild turn penalty if direction changes
                p_st = parent.get(st)
                turn_pen = 0.0
                if p_st is not None and p_st[0] == l:
                    if (ix - p_st[1], iy - p_st[2]) != (dx, dy):
                        turn_pen = 0.4
                ng = g + 1.0 + layer_pen + turn_pen
                if ng < best.get(nst, 1e18):
                    best[nst] = ng
                    parent[nst] = st
                    h = abs(gx2 - nx_) + abs(gy2 - ny_)
                    heapq.heappush(pq, (ng + h, ng, l, nx_, ny_))

            # Via layer switch (skip right on start/goal pad!)
            if st != (l, gx1, gy1) and st not in goal_set and self._via_ok(ix, iy, net_id):
                nl = 1 - l
                nst = (nl, ix, iy)
                ng = g + 8.0
                if ng < best.get(nst, 1e18):
                    best[nst] = ng
                    parent[nst] = st
                    h = abs(gx2 - ix) + abs(gy2 - iy)
                    heapq.heappush(pq, (ng + h, ng, nl, ix, iy))

        if found is None:
            raise RuntimeError(f"Routing failed for net {net_id} from {p1} to {p2}")

        path: list[tuple[int, int, int]] = []
        cur: tuple[int, int, int] | None = found
        while cur is not None:
            path.append(cur)
            cur = parent[cur]
        path.reverse()

        # Emit start pad-to-grid stub if off-grid
        sx_g, sy_g = self.to_mm(path[0][1], path[0][2])
        sl_start = "F.Cu" if path[0][0] == 0 else "B.Cu"
        if abs(sx_g - x1) > 1e-4 or abs(sy_g - y1) > 1e-4:
            self.segments.append(pcb_segment(x1, y1, sx_g, sy_g, width, sl_start, net_id))

        # Compress collinear grid segments & emit vias
        i = 0
        while i < len(path) - 1:
            l_cur, ix0, iy0 = path[i]
            l_next, ix1, iy1 = path[i + 1]
            self.owner[l_cur][ix0][iy0] = net_id
            self.cell_width[l_cur][ix0][iy0] = max(self.cell_width[l_cur][ix0][iy0], width)
            if l_cur != l_next:
                vx, vy = self.to_mm(ix0, iy0)
                self.add_manual_via(vx, vy, net_id)
                i += 1
                continue
            dx, dy = ix1 - ix0, iy1 - iy0
            j = i + 1
            while j < len(path) - 1 and path[j + 1][0] == l_cur and (path[j + 1][1] - path[j][1], path[j + 1][2] - path[j][2]) == (dx, dy):
                self.owner[l_cur][path[j][1]][path[j][2]] = net_id
                self.cell_width[l_cur][path[j][1]][path[j][2]] = max(self.cell_width[l_cur][path[j][1]][path[j][2]], width)
                j += 1
            self.owner[l_cur][path[j][1]][path[j][2]] = net_id
            self.cell_width[l_cur][path[j][1]][path[j][2]] = max(self.cell_width[l_cur][path[j][1]][path[j][2]], width)
            ax, ay = self.to_mm(ix0, iy0)
            bx, by = self.to_mm(path[j][1], path[j][2])
            self.segments.append(pcb_segment(ax, ay, bx, by, width, "F.Cu" if l_cur == 0 else "B.Cu", net_id))
            i = j

        ex_g, ey_g = self.to_mm(path[-1][1], path[-1][2])
        el_end = "F.Cu" if path[-1][0] == 0 else "B.Cu"
        if abs(ex_g - x2) > 1e-4 or abs(ey_g - y2) > 1e-4:
            self.segments.append(pcb_segment(ex_g, ey_g, x2, y2, width, el_end, net_id))

    def route_chain(self, net_id: int, pts: list[tuple[float, float, int]], width: float = 0.25, prefer_layer: int = 1) -> None:
        for a, b in zip(pts[:-1], pts[1:]):
            self.route_point_to_point(net_id, a, b, width=width, prefer_layer=prefer_layer)


def make_kicad_pro(project_name: str, top_sheet_uuid: str, sheet_title: str) -> str:
    # KiCad's own blank project. KiCad uses its standard value for everything that is not set here.
    pro = json.loads(KICAD_BLANK_PRO.read_text(encoding="utf-8"))
    pro["meta"]["filename"] = f"{project_name}.kicad_pro"
    design = pro["board"]["design_settings"]
    design["rules"] = {
        "min_clearance": 0.2,
        "min_copper_edge_clearance": 0.3,
        "min_resolved_spokes": 1,
        "min_text_height": 1.0,
        "min_text_thickness": 0.14,
        "min_track_width": 0.2,
        "min_via_annular_width": 0.15,
        "min_via_diameter": 0.6,
    }
    # Treat silkscreen warnings gently and avoid false solder-mask-bridge errors on tight 0.65/1.27mm pitches
    design["rule_severities"] = {"solder_mask_bridge": "warning"}
    pro["net_settings"] = {
        "classes": [{
            "name": "Default", "priority": 2147483647, "tuning_profile": "",
            "clearance": 0.2, "track_width": 0.25, "via_diameter": 0.6, "via_drill": 0.3,
            "microvia_diameter": 0.3, "microvia_drill": 0.1,
            "diff_pair_width": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
            "wire_width": 6, "bus_width": 12, "line_style": 0,
            "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
        }],
        "meta": {"version": 5},
    }
    pro["schematic"] = {
        "top_level_sheets": [
            {"filename": f"{project_name}.kicad_sch", "name": sheet_title, "uuid": top_sheet_uuid}
        ],
    }
    pro["sheets"] = [[top_sheet_uuid, sheet_title]]
    return json.dumps(pro, indent=2)


def sch_symbol_instance(
    lib_id: str,
    ref: str,
    val: str,
    footprint: str,
    x: float,
    y: float,
    rot: float,
    pin_nums: list[str],
    sheet_uuid: str,
    hide_ref: bool = False,
) -> str:
    hide_str = "\n\t\t\t(hide yes)" if hide_ref else ""
    pins_txt = "\n".join(f'\t\t(pin "{p}"\n\t\t\t(uuid "{uid("sch_pin")}")\n\t\t)' for p in pin_nums)
    return (
        f'\t(symbol\n'
        f'\t\t(lib_id "{lib_id}")\n'
        f'\t\t(at {x:.2f} {y:.2f} {rot:g})\n'
        f'\t\t(unit 1)\n'
        f'\t\t(exclude_from_sim no)\n'
        f'\t\t(in_bom yes)\n'
        f'\t\t(on_board yes)\n'
        f'\t\t(dnp no)\n'
        f'\t\t(uuid "{uid("sch_sym")}")\n'
        f'\t\t(property "Reference" "{ref}"\n'
        f'\t\t\t(at {x:.2f} {y - 2.54:.2f} 0){hide_str}\n'
        f'\t\t\t(effects (font (size 1.27 1.27)))\n'
        f'\t\t)\n'
        f'\t\t(property "Value" "{val}"\n'
        f'\t\t\t(at {x:.2f} {y + 2.54:.2f} 0)\n'
        f'\t\t\t(effects (font (size 1.27 1.27)))\n'
        f'\t\t)\n'
        f'\t\t(property "Footprint" "{footprint}"\n'
        f'\t\t\t(at {x:.2f} {y:.2f} 0)\n'
        f'\t\t\t(hide yes)\n'
        f'\t\t\t(effects (font (size 1.27 1.27)))\n'
        f'\t\t)\n'
        f'\t\t(property "Datasheet" ""\n'
        f'\t\t\t(at {x:.2f} {y:.2f} 0)\n'
        f'\t\t\t(hide yes)\n'
        f'\t\t\t(effects (font (size 1.27 1.27)))\n'
        f'\t\t)\n'
        f'{pins_txt}\n'
        f'\t\t(instances\n'
        f'\t\t\t(project ""\n'
        f'\t\t\t\t(path "/{sheet_uuid}"\n'
        f'\t\t\t\t\t(reference "{ref}")\n'
        f'\t\t\t\t\t(unit 1)\n'
        f'\t\t\t\t)\n'
        f'\t\t\t)\n'
        f'\t\t)\n'
        f'\t)'
    )


def sch_wire(x1: float, y1: float, x2: float, y2: float) -> str:
    return (
        f'\t(wire\n'
        f'\t\t(pts (xy {x1:.2f} {y1:.2f}) (xy {x2:.2f} {y2:.2f}))\n'
        f'\t\t(stroke (width 0) (type default))\n'
        f'\t\t(uuid "{uid("wire")}")\n'
        f'\t)'
    )


def sch_label(name: str, x: float, y: float, rot: float = 0) -> str:
    return (
        f'\t(label "{name}"\n'
        f'\t\t(at {x:.2f} {y:.2f} {rot:g})\n'
        f'\t\t(effects (font (size 1.27 1.27)) (justify left bottom))\n'
        f'\t\t(uuid "{uid("lbl")}")\n'
        f'\t)'
    )


def sch_no_connect(x: float, y: float) -> str:
    return f'\t(no_connect (at {x:.2f} {y:.2f}) (uuid "{uid("nc")}"))'


def pcb_segment(x1: float, y1: float, x2: float, y2: float, width: float, layer: str, net: int) -> str:
    if abs(x1 - x2) < 1e-5 and abs(y1 - y2) < 1e-5:
        return ""
    return (
        f'\t(segment\n'
        f'\t\t(start {x1:.4f} {y1:.4f})\n'
        f'\t\t(end {x2:.4f} {y2:.4f})\n'
        f'\t\t(width {width:.3f})\n'
        f'\t\t(layer "{layer}")\n'
        f'\t\t(net {net})\n'
        f'\t\t(uuid "{uid("seg")}")\n'
        f'\t)'
    )


def pcb_via(x: float, y: float, net: int, size: float = 0.7, drill: float = 0.35) -> str:
    return (
        f'\t(via\n'
        f'\t\t(at {x:.4f} {y:.4f})\n'
        f'\t\t(size {size:.3f})\n'
        f'\t\t(drill {drill:.3f})\n'
        f'\t\t(layers "F.Cu" "B.Cu")\n'
        f'\t\t(net {net})\n'
        f'\t\t(uuid "{uid("via")}")\n'
        f'\t)'
    )


def pcb_rect_outline(x0: float, y0: float, x1: float, y1: float) -> str:
    return (
        f'\t(gr_rect\n'
        f'\t\t(start {x0:.3f} {y0:.3f})\n'
        f'\t\t(end {x1:.3f} {y1:.3f})\n'
        f'\t\t(stroke (width 0.1) (type solid))\n'
        f'\t\t(fill no)\n'
        f'\t\t(layer "Edge.Cuts")\n'
        f'\t\t(uuid "{uid("edge")}")\n'
        f'\t)'
    )


def pcb_text(txt: str, x: float, y: float, layer: str = "F.SilkS", size: float = 1.5, rot: float = 0) -> str:
    mirror = "\n\t\t\t\t(justify mirror)" if layer.startswith("B.") else ""
    return (
        f'\t(gr_text "{txt}"\n'
        f'\t\t(at {x:.3f} {y:.3f} {rot:g})\n'
        f'\t\t(layer "{layer}")\n'
        f'\t\t(uuid "{uid("txt")}")\n'
        f'\t\t(effects\n'
        f'\t\t\t(font (size {size:.2f} {size:.2f}) (thickness {max(0.15, size * 0.15):.2f})){mirror}\n'
        f'\t\t)\n'
        f'\t)'
    )


def pcb_zone(net_id: int, net_name: str, layer: str, x0: float, y0: float, x1: float, y1: float, priority: int = 0) -> str:
    return (
        f'\t(zone\n'
        f'\t\t(net {net_id})\n'
        f'\t\t(net_name "{net_name}")\n'
        f'\t\t(layer "{layer}")\n'
        f'\t\t(uuid "{uid("zone")}")\n'
        f'\t\t(hatch edge 0.5)\n'
        f'\t\t(priority {priority})\n'
        f'\t\t(connect_pads (clearance 0.25))\n'
        f'\t\t(min_thickness 0.2)\n'
        f'\t\t(filled_areas_thickness no)\n'
        f'\t\t(fill yes (thermal_gap 0.22) (thermal_bridge_width 0.25))\n'
        f'\t\t(polygon\n'
        f'\t\t\t(pts\n'
        f'\t\t\t\t(xy {x0:.3f} {y0:.3f}) (xy {x1:.3f} {y0:.3f}) (xy {x1:.3f} {y1:.3f}) (xy {x0:.3f} {y1:.3f})\n'
        f'\t\t\t)\n'
        f'\t\t)\n'
        f'\t)'
    )


def pcb_header(nets: list[tuple[int, str]]) -> str:
    net_lines = "\n".join(f'\t(net {nid} "{nname}")' for nid, nname in nets)
    return (
        '(kicad_pcb\n'
        '\t(version 20260206)\n'
        '\t(generator "pcbnew")\n'
        '\t(generator_version "10.0")\n'
        '\t(general (thickness 1.6) (legacy_teardrops no))\n'
        '\t(paper "A3")\n'
        '\t(layers\n'
        '\t\t(0 "F.Cu" signal)\n'
        '\t\t(2 "B.Cu" signal)\n'
        '\t\t(9 "F.Adhes" user "F.Adhesive")\n'
        '\t\t(11 "B.Adhes" user "B.Adhesive")\n'
        '\t\t(13 "F.Paste" user)\n'
        '\t\t(15 "B.Paste" user)\n'
        '\t\t(5 "F.SilkS" user "F.Silkscreen")\n'
        '\t\t(7 "B.SilkS" user "B.Silkscreen")\n'
        '\t\t(1 "F.Mask" user)\n'
        '\t\t(3 "B.Mask" user)\n'
        '\t\t(17 "Dwgs.User" user "User.Drawings")\n'
        '\t\t(19 "Cmts.User" user "User.Comments")\n'
        '\t\t(21 "Eco1.User" user "User.Eco1")\n'
        '\t\t(23 "Eco2.User" user "User.Eco2")\n'
        '\t\t(25 "Edge.Cuts" user)\n'
        '\t\t(27 "Margin" user)\n'
        '\t\t(31 "F.CrtYd" user "F.Courtyard")\n'
        '\t\t(29 "B.CrtYd" user "B.Courtyard")\n'
        '\t\t(35 "F.Fab" user)\n'
        '\t\t(33 "B.Fab" user)\n'
        '\t)\n'
        '\t(setup\n'
        '\t\t(pad_to_mask_clearance 0)\n'
        '\t\t(allow_soldermask_bridges_in_footprints no)\n'
        '\t\t(tenting (front yes) (back yes))\n'
        '\t\t(pcbplotparams (layerselection 0x00000000_00000000_55555555_575555ff) (plot_on_all_layers_selection 0x00000000_00000000_00000000_00000000) (disableapertmacros no) (usegerberextensions yes) (usegerberattributes yes) (usegerberadvancedattributes yes) (creategerberjobfile yes) (mode 1) (useauxorigin no) (dxfpolygonmode yes) (dxfimperialunits yes) (dxfusepcbnewfont yes) (psnegative no) (psa4output no) (plot_black_and_white yes) (sketchpadsonfab no) (plotpadnumbers no) (hidednponfab no) (sketchdnponfab yes) (crossoutdnponfab yes) (subtractmaskfromsilk no) (outputformat 1) (mirror no) (drillshape 1) (scaleselection 1) (outputdirectory "gerbers/"))\n'
        '\t)\n'
        f'{net_lines}'
    )


def pad_pt(pr: PadRecord) -> tuple[float, float, int]:
    l = -1 if pr.layers == "*.Cu" else (0 if pr.layers == "F.Cu" else 1)
    return (pr.wx, pr.wy, l)


def generate_tile_4x4() -> None:
    out_dir = KICAD_OUT / "tile_4x4"
    out_dir.mkdir(parents=True, exist_ok=True)
    sheet_uuid = uid("tile_sheet")

    sq_map = [
        (0, 1, 0, 9), (0, 0, 1, 8), (1, 1, 2, 7), (1, 0, 3, 6),
        (2, 1, 4, 5), (2, 0, 5, 4), (3, 1, 6, 3), (3, 0, 7, 2),
        (0, 2, 15, 16), (0, 3, 14, 17), (1, 2, 13, 18), (1, 3, 12, 19),
        (2, 2, 11, 20), (2, 3, 10, 21), (3, 2, 9, 22), (3, 3, 8, 23),
    ]

    # --- Schematic ---
    lib_syms = "\n".join([
        extract_symbol_block("Sensor_Magnetic.kicad_sym", "A1301xUA", "Sensor_Magnetic"),
        extract_symbol_block("74xx.kicad_sym", "CD74HC4067M", "74xx"),
        extract_symbol_block("Device.kicad_sym", "C", "Device"),
        extract_symbol_block("Connector_Generic.kicad_sym", "Conn_01x08", "Connector_Generic"),
        extract_symbol_block("Mechanical.kicad_sym", "MountingHole_Pad", "Mechanical"),
        extract_symbol_block("power.kicad_sym", "GND", "power"),
        extract_symbol_block("power.kicad_sym", "+3V3", "power"),
        extract_symbol_block("power.kicad_sym", "PWR_FLAG", "power"),
    ])

    sch_items: list[str] = []
    pwr_idx = 1
    for idx, (r, c, ch, _) in enumerate(sq_map, start=1):
        sx = round((40 + c * 50) / 2.54) * 2.54
        sy = round((40 + r * 40) / 2.54) * 2.54
        sch_items.append(
            sch_symbol_instance(
                "Sensor_Magnetic:A1301xUA", f"U{idx}", "OH49E",
                "Package_TO_SOT_THT:TO-92_Inline_W4.0mm_Horizontal_FlatSideUp",
                sx, sy, 0, ["1", "2", "3"], sheet_uuid,
            )
        )
        sch_items.append(sch_symbol_instance("power:+3V3", f"#PWR{pwr_idx:03d}", "+3V3", "", sx - 2.54, sy - 10.16, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", sx - 2.54, sy + 10.16, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        sch_items.append(sch_wire(sx + 7.62, sy, sx + 12.70, sy))
        sch_items.append(sch_label(f"CH{ch}", sx + 12.70, sy, 0))

    ux, uy = 279.40, 101.60
    sch_items.append(
        sch_symbol_instance(
            "74xx:CD74HC4067M", "U17", "CD74HC4067M",
            "Package_SO:SOIC-24W_7.5x15.4mm_P1.27mm",
            ux, uy, 0, [str(i) for i in range(1, 25)], sheet_uuid,
        )
    )
    sch_items.append(sch_symbol_instance("power:+3V3", f"#PWR{pwr_idx:03d}", "+3V3", "", ux, uy - 25.4, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
    sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", ux, uy + 27.94, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
    sch_items.append(sch_wire(ux - 17.78, uy - 12.70, ux - 12.70, uy - 12.70))
    sch_items.append(sch_label("SIG", ux - 17.78, uy - 12.70, 0))
    for pname, py in [("S0", -2.54), ("S1", 0.0), ("S2", 2.54), ("S3", 5.08)]:
        sch_items.append(sch_wire(ux - 17.78, uy + py, ux - 12.70, uy + py))
        sch_items.append(sch_label(pname, ux - 17.78, uy + py, 0))
    sch_items.append(sch_wire(ux - 17.78, uy + 15.24, ux - 12.70, uy + 15.24))
    sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", ux - 17.78, uy + 15.24, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
    right_pin_y = {
        0: -17.78, 1: -15.24, 2: -12.70, 3: -10.16, 4: -7.62, 5: -5.08, 6: -2.54, 7: 0.0,
        8: 2.54, 9: 5.08, 10: 7.62, 11: 10.16, 12: 12.70, 13: 15.24, 14: 17.78, 15: 20.32,
    }
    for ch, dy in right_pin_y.items():
        sch_items.append(sch_wire(ux + 12.70, uy + dy, ux + 20.32, uy + dy))
        sch_items.append(sch_label(f"CH{ch}", ux + 20.32, uy + dy, 0))

    jx, jy = 330.20, 101.60
    sch_items.append(
        sch_symbol_instance(
            "Connector_Generic:Conn_01x08", "J1", "TILE_CONN",
            "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical",
            jx, jy, 0, [str(i) for i in range(1, 9)], sheet_uuid,
        )
    )
    for dy, name, kind in [(-7.62, "+3V3", "pwr"), (-5.08, "GND", "gnd"), (-2.54, "S0", "lbl"), (0.0, "S1", "lbl"), (2.54, "S2", "lbl"), (5.08, "S3", "lbl"), (7.62, "SIG", "lbl"), (10.16, "GND", "gnd")]:
        px, py = jx - 5.08, jy + dy
        sch_items.append(sch_wire(px - 7.62, py, px, py))
        if kind == "pwr":
            sch_items.append(sch_symbol_instance("power:+3V3", f"#PWR{pwr_idx:03d}", "+3V3", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        elif kind == "gnd":
            sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        else:
            sch_items.append(sch_label(name, px - 7.62, py, 0))

    for ci in range(1, 5):
        cx_s, cy_s = 254.0 + (ci - 1) * 15.24, 165.10
        sch_items.append(sch_symbol_instance("Device:C", f"C{ci}", "100nF", "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder", cx_s, cy_s, 0, ["1", "2"], sheet_uuid))
        sch_items.append(sch_symbol_instance("power:+3V3", f"#PWR{pwr_idx:03d}", "+3V3", "", cx_s, cy_s - 3.81, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", cx_s, cy_s + 3.81, 0, ["1"], sheet_uuid, True)); pwr_idx += 1

    sch_items.append(sch_symbol_instance("power:PWR_FLAG", "#FLG001", "PWR_FLAG", "", jx - 12.70, jy - 7.62, 0, ["1"], sheet_uuid, True))
    sch_items.append(sch_symbol_instance("power:PWR_FLAG", "#FLG002", "PWR_FLAG", "", jx - 12.70, jy - 5.08, 0, ["1"], sheet_uuid, True))

    for hi in range(1, 5):
        hx_s, hy_s = 254.0 + (hi - 1) * 12.70, 190.50
        sch_items.append(sch_symbol_instance("Mechanical:MountingHole_Pad", f"H{hi}", "M3", "MountingHole:MountingHole_3.2mm_M3_Pad", hx_s, hy_s, 0, ["1"], sheet_uuid))
        sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", hx_s, hy_s + 2.54, 0, ["1"], sheet_uuid, True)); pwr_idx += 1

    sch_txt = (
        '(kicad_sch\n\t(version 20260101)\n\t(generator "eeschema")\n\t(generator_version "10.0")\n'
        f'\t(uuid "{sheet_uuid}")\n\t(paper "A3")\n'
        '\t(title_block (title "chess_rig 4x4 Hall Sensor Tile (54 mm pitch)") (rev "1.0"))\n'
        f'\t(lib_symbols\n{lib_syms}\n\t)\n'
        + "\n".join(sch_items)
        + '\n\t(sheet_instances (path "/" (page "1")))\n\t(embedded_fonts no)\n)\n'
    )
    (out_dir / "tile_4x4.kicad_sch").write_text(sch_txt, encoding="utf-8")
    (out_dir / "tile_4x4.kicad_pro").write_text(make_kicad_pro("tile_4x4", sheet_uuid, "tile_4x4"), encoding="utf-8")

    # --- PCB (216 x 216 mm) ---
    nets = [(0, ""), (1, "+3V3"), (2, "GND"), (3, "S0"), (4, "S1"), (5, "S2"), (6, "S3"), (7, "SIG")]
    ch_net_id = {ch: 8 + ch for ch in range(16)}
    for ch in range(16):
        nets.append((ch_net_id[ch], f"CH{ch}"))

    fps: list[str] = []
    texts: list[str] = []
    router = GridRouter(216.0, 216.0, step_mm=0.5)

    sensor_pads: dict[tuple[int, int], dict[str, PadRecord]] = {}
    for idx, (r, c, ch, _) in enumerate(sq_map, start=1):
        cx, cy = 27.0 + c * 54.0, 27.0 + r * 54.0
        fx, fy = cx - 1.27, cy + 6.4
        fp_str, pcoords = build_footprint_instance(
            "Package_TO_SOT_THT:TO-92_Inline_W4.0mm_Horizontal_FlatSideUp",
            r"Package_TO_SOT_THT.pretty\TO-92_Inline_W4.0mm_Horizontal_FlatSideUp.kicad_mod",
            f"U{idx}", "OH49E", fx, fy, 0.0, "F.Cu",
            {"1": (1, "+3V3"), "2": (2, "GND"), "3": (ch_net_id[ch], f"CH{ch}")},
            ref_offset=(1.27, -11.5),
        )
        fps.append(fp_str)
        sensor_pads[(r, c)] = pcoords
        router.register_pads(list(pcoords.values()))
        texts.append(pcb_text(f"R{r}C{c}", cx, cy - 12.0, "F.SilkS", 1.2))

    # U17 (CD74HC4067M on B.Cu) at (108.0, 108.0)
    u17_nets = {"1": (7, "SIG"), "10": (3, "S0"), "11": (4, "S1"), "12": (2, "GND"), "13": (6, "S3"), "14": (5, "S2"), "15": (2, "GND"), "24": (1, "+3V3")}
    for _, _, ch, mpin in sq_map:
        u17_nets[str(mpin)] = (ch_net_id[ch], f"CH{ch}")
    u17_str, u17_pads = build_footprint_instance(
        "Package_SO:SOIC-24W_7.5x15.4mm_P1.27mm",
        r"Package_SO.pretty\SOIC-24W_7.5x15.4mm_P1.27mm.kicad_mod",
        "U17", "CD74HC4067M", 108.0, 108.0, 0.0, "B.Cu", u17_nets, ref_offset=(0.0, 11.0),
    )
    fps.append(u17_str)
    router.register_pads(list(u17_pads.values()))

    # J1 (1x08) at (108.0, 146.0) on B.Cu (mirrored Y runs pins upward to 128.22, well clear of U17 & C1)
    j1_nets = {"1": (1, "+3V3"), "2": (2, "GND"), "3": (3, "S0"), "4": (4, "S1"), "5": (5, "S2"), "6": (6, "S3"), "7": (7, "SIG"), "8": (2, "GND")}
    j1_str, j1_pads = build_footprint_instance(
        "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical",
        r"Connector_PinHeader_2.54mm.pretty\PinHeader_1x08_P2.54mm_Vertical.kicad_mod",
        "J1", "TILE_CONN", 108.0, 146.0, 0.0, "B.Cu", j1_nets, ref_offset=(0.0, 2.5),
    )
    fps.append(j1_str)
    router.register_pads(list(j1_pads.values()))
    for pnum, lbl in [("1", "3V3"), ("2", "GND"), ("3", "S0"), ("4", "S1"), ("5", "S2"), ("6", "S3"), ("7", "SIG"), ("8", "GND")]:
        texts.append(pcb_text(lbl, j1_pads[pnum].wx + 3.2, j1_pads[pnum].wy, "B.SilkS", 0.9))

    # C1..C4 decoupling caps spaced cleanly clear of U17 escape corridors on B.Cu (100 nF)
    cap_specs = [(108.0, 122.0, 0.0), (88.0, 90.0, 0.0), (128.0, 90.0, 0.0), (108.0, 90.0, 0.0)]
    cap_pads_list = []
    for ci, (cx_c, cy_c, rot_c) in enumerate(cap_specs, start=1):
        c_str, cpads = build_footprint_instance(
            "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder",
            r"Capacitor_SMD.pretty\C_0805_2012Metric_Pad1.18x1.45mm_HandSolder.kicad_mod",
            f"C{ci}", "100nF", cx_c, cy_c, rot_c, "B.Cu",
            {"1": (1, "+3V3"), "2": (2, "GND")}, ref_offset=(0.0, 1.8),
        )
        fps.append(c_str)
        router.register_pads(list(cpads.values()))
        cap_pads_list.append(cpads)

    for hi, (hx, hy) in enumerate([(6.0, 6.0), (210.0, 6.0), (6.0, 210.0), (210.0, 210.0)], start=1):
        mh_str, mpads = build_footprint_instance(
            "MountingHole:MountingHole_3.2mm_M3_Pad",
            r"MountingHole.pretty\MountingHole_3.2mm_M3_Pad.kicad_mod",
            f"H{hi}", "M3", hx, hy, 0.0, "F.Cu", {"1": (2, "GND")}, ref_offset=(0.0, -4.2),
        )
        fps.append(mh_str)
        router.register_pads(list(mpads.values()))

    # 3-way staggered horizontal escape stubs for U17 (SOIC-24W) on B.Cu
    u17_anchors: dict[str, tuple[float, float, int]] = {}
    for pnum_i in range(1, 25):
        pstr = str(pnum_i)
        pr = u17_pads[pstr]
        nid = pr.net_id
        if nid == 2:  # GND / ~E: tie directly to via
            dx = -2.0 if pnum_i <= 12 else 2.0
            vx, vy = round((pr.wx + dx) * 2) / 2, round(pr.wy * 2) / 2
            router.add_manual_segment(pr.wx, pr.wy, vx, vy, 0.25, "B.Cu", 2)
            router.add_manual_via(vx, vy, 2)
            continue
        if pnum_i <= 12:
            ax = [101.0, 99.5, 98.0][(pnum_i - 1) % 3]
        else:
            ax = [115.0, 116.5, 118.0][(pnum_i - 13) % 3]
        ay = round(pr.wy * 2) / 2
        router.add_manual_segment(pr.wx, pr.wy, ax, ay, 0.25, "B.Cu", nid)
        u17_anchors[pstr] = (ax, ay, 1)

    for cp in cap_pads_list:
        g = cp["2"]
        vx, vy = round(g.wx * 2) / 2, round((g.wy - 2.0) * 2) / 2
        router.add_manual_segment(g.wx, g.wy, vx, vy, 0.3, "B.Cu", 2)
        router.add_manual_via(vx, vy, 2)

    # Route signals out of U17 FIRST (before wide power buses), shortest-first!
    router.route_point_to_point(7, u17_anchors["1"], pad_pt(j1_pads["7"]), width=0.25, prefer_layer=1)
    for up, jp, nid in [("10", "3", 3), ("11", "4", 4), ("14", "5", 5), ("13", "6", 6)]:
        router.route_point_to_point(nid, u17_anchors[up], pad_pt(j1_pads[jp]), width=0.25, prefer_layer=0)

    ordered_sq = sorted(sq_map, key=lambda t: abs(t[0] - 1.5) + abs(t[1] - 1.5))
    for r, c, ch, mpin in ordered_sq:
        router.route_point_to_point(ch_net_id[ch], u17_anchors[str(mpin)], pad_pt(sensor_pads[(r, c)]["3"]), width=0.25, prefer_layer=1)

    # +3V3 power trunk on F.Cu across all 4 rows + caps + U17.24 + J1.1
    vcc_pts: list[tuple[float, float, int]] = [pad_pt(j1_pads["1"])]
    for r in range(4):
        row_pts = [pad_pt(sensor_pads[(r, c)]["1"]) for c in (range(4) if r % 2 == 0 else range(3, -1, -1))]
        vcc_pts.extend(row_pts)
    router.route_chain(1, vcc_pts, width=0.45, prefer_layer=0)
    router.route_point_to_point(1, u17_anchors["24"], pad_pt(j1_pads["1"]), width=0.25, prefer_layer=0)
    for cp in cap_pads_list:
        router.route_point_to_point(1, pad_pt(cp["1"]), pad_pt(j1_pads["1"]), width=0.3, prefer_layer=0)

    texts.append(pcb_text("chess_rig 4x4 Tile (54mm) v1.0", 54.0, 5.0, "F.SilkS", 2.0))
    texts.append(pcb_text("49E: PRINTED SIDE UP", 162.0, 5.0, "F.SilkS", 1.8))
    texts.append(pcb_text("B.Cu: CD74HC4067 + J1", 108.0, 155.0, "B.SilkS", 1.5))

    zones = [
        pcb_zone(2, "GND", "F.Cu", 0.5, 0.5, 215.5, 215.5),
        pcb_zone(2, "GND", "B.Cu", 0.5, 0.5, 215.5, 215.5),
    ]

    pcb_txt = "\n".join([
        pcb_header(nets),
        pcb_rect_outline(0.0, 0.0, 216.0, 216.0),
        *fps,
        *texts,
        *router.segments,
        *router.vias,
        *zones,
        ")",
    ])
    (out_dir / "tile_4x4.kicad_pcb").write_text(pcb_txt, encoding="utf-8")


def generate_controller_hub() -> None:
    out_dir = KICAD_OUT / "controller_hub"
    out_dir.mkdir(parents=True, exist_ok=True)
    sheet_uuid = uid("hub_sheet")

    lib_syms = "\n".join([
        extract_symbol_block("Regulator_Linear.kicad_sym", "AMS1117-3.3", "Regulator_Linear", flatten_from="AP1117-15"),
        extract_symbol_block("Device.kicad_sym", "C", "Device"),
        extract_symbol_block("Device.kicad_sym", "R", "Device"),
        extract_symbol_block("Diode.kicad_sym", "1N4007", "Diode", flatten_from="1N4001"),
        extract_symbol_block("Connector_Generic.kicad_sym", "Conn_01x09", "Connector_Generic"),
        extract_symbol_block("Connector_Generic.kicad_sym", "Conn_01x08", "Connector_Generic"),
        extract_symbol_block("Connector_Generic.kicad_sym", "Conn_01x10", "Connector_Generic"),
        extract_symbol_block("Connector_Generic.kicad_sym", "Conn_01x04", "Connector_Generic"),
        extract_symbol_block("Connector_Generic.kicad_sym", "Conn_01x03", "Connector_Generic"),
        extract_symbol_block("Mechanical.kicad_sym", "MountingHole_Pad", "Mechanical"),
        extract_symbol_block("power.kicad_sym", "GND", "power"),
        extract_symbol_block("power.kicad_sym", "+3V3", "power"),
        extract_symbol_block("power.kicad_sym", "+5V", "power"),
        extract_symbol_block("power.kicad_sym", "PWR_FLAG", "power"),
    ])

    sch_items: list[str] = []
    pwr_idx = 1

    ux, uy = 80.01, 50.80
    sch_items.append(
        sch_symbol_instance(
            "Regulator_Linear:AMS1117-3.3", "U1", "AMS1117-3.3",
            "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
            ux, uy, 0, ["1", "2", "3"], sheet_uuid,
        )
    )
    sch_items.append(sch_symbol_instance("power:+5V", f"#PWR{pwr_idx:03d}", "+5V", "", ux - 7.62, uy, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
    sch_items.append(sch_symbol_instance("power:+3V3", f"#PWR{pwr_idx:03d}", "+3V3", "", ux + 7.62, uy, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
    sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", ux, uy + 7.62, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
    sch_items.append(sch_symbol_instance("power:PWR_FLAG", "#FLG001", "PWR_FLAG", "", ux - 7.62, uy, 0, ["1"], sheet_uuid, True))
    sch_items.append(sch_symbol_instance("power:PWR_FLAG", "#FLG002", "PWR_FLAG", "", ux, uy + 7.62, 0, ["1"], sheet_uuid, True))

    for ci, (val, fp, rail, cx_s) in enumerate([
        ("10uF", "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder", "+5V", 60.96),
        ("22uF", "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder", "+3V3", 101.60),
        ("100nF", "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder", "+3V3", 116.84),
    ], start=1):
        cy_s = 76.20
        sch_items.append(sch_symbol_instance("Device:C", f"C{ci}", val, fp, cx_s, cy_s, 0, ["1", "2"], sheet_uuid))
        sch_items.append(sch_symbol_instance(f"power:{rail}", f"#PWR{pwr_idx:03d}", rail, "", cx_s, cy_s - 3.81, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", cx_s, cy_s + 3.81, 0, ["1"], sheet_uuid, True)); pwr_idx += 1

    for ri, (sig, val, rail, rx_s) in enumerate([
        ("SDA", "4.7k", "+3V3", 137.16),
        ("SCL", "4.7k", "+3V3", 152.40),
    ], start=1):
        ry_s = 76.20
        sch_items.append(sch_symbol_instance("Device:R", f"R{ri}", val, "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder", rx_s, ry_s, 0, ["1", "2"], sheet_uuid))
        sch_items.append(sch_symbol_instance(f"power:{rail}", f"#PWR{pwr_idx:03d}", rail, "", rx_s, ry_s - 3.81, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        sch_items.append(sch_label(sig, rx_s, ry_s + 3.81, 0))

    # R3: 330 ohm series data resistor + D1 (1N4007) 0.7V drop so 3.3V GPIO drives WS2812 safely
    r3x, r3y = 167.64, 76.20
    sch_items.append(sch_symbol_instance("Device:R", "R3", "330", "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder", r3x, r3y, 0, ["1", "2"], sheet_uuid))
    sch_items.append(sch_label("LED_SIG", r3x, r3y - 3.81, 0))
    sch_items.append(sch_label("LED_OUT", r3x, r3y + 3.81, 0))

    d1x, d1y = 195.58, 76.20
    sch_items.append(sch_symbol_instance("Diode:1N4007", "D1", "1N4007", "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal", d1x, d1y, 0, ["1", "2"], sheet_uuid))
    sch_items.append(sch_wire(d1x + 3.81, d1y, d1x + 11.43, d1y))
    sch_items.append(sch_symbol_instance("power:+5V", f"#PWR{pwr_idx:03d}", "+5V", "", d1x + 11.43, d1y, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
    sch_items.append(sch_wire(d1x - 11.43, d1y, d1x - 3.81, d1y))
    sch_items.append(sch_label("VDD_LED", d1x - 11.43, d1y, 0))

    # R4: 1k preload resistor on VDD_LED -> GND so D1 draws >= 4 mA even when WS2812 is dim (~0.65V steady drop)
    r4x, r4y = 228.60, 76.20
    sch_items.append(sch_symbol_instance("Device:R", "R4", "1k", "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder", r4x, r4y, 0, ["1", "2"], sheet_uuid))
    sch_items.append(sch_label("VDD_LED", r4x, r4y - 3.81, 0))
    sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", r4x, r4y + 3.81, 0, ["1"], sheet_uuid, True)); pwr_idx += 1

    j6x, j6y = 60.96, 121.92
    sch_items.append(sch_symbol_instance("Connector_Generic:Conn_01x09", "J6", "ESP32_DEVKIT", "Connector_PinHeader_2.54mm:PinHeader_1x09_P2.54mm_Vertical", j6x, j6y, 0, [str(i) for i in range(1, 10)], sheet_uuid))
    for dy, name, kind in [(-10.16, "+5V", "5v"), (-7.62, "GND", "gnd"), (-5.08, "S0", "lbl"), (-2.54, "S1", "lbl"), (0.0, "S2", "lbl"), (2.54, "S3", "lbl"), (5.08, "SDA", "lbl"), (7.62, "SCL", "lbl"), (10.16, "LED_SIG", "lbl")]:
        px, py = j6x - 5.08, j6y + dy
        sch_items.append(sch_wire(px - 7.62, py, px, py))
        if kind == "5v":
            sch_items.append(sch_symbol_instance("power:+5V", f"#PWR{pwr_idx:03d}", "+5V", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        elif kind == "gnd":
            sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        else:
            sch_items.append(sch_label(name, px - 7.62, py, 0))

    j5x, j5y = 116.84, 121.92
    sch_items.append(sch_symbol_instance("Connector_Generic:Conn_01x10", "J5", "ADS1115_MOD", "Connector_PinHeader_2.54mm:PinHeader_1x10_P2.54mm_Vertical", j5x, j5y, 0, [str(i) for i in range(1, 11)], sheet_uuid))
    for dy, name, kind in [(-10.16, "+3V3", "3v"), (-7.62, "GND", "gnd"), (-5.08, "SCL", "lbl"), (-2.54, "SDA", "lbl"), (0.0, "GND", "gnd"), (2.54, "ALRT", "nc"), (5.08, "SIG0", "lbl"), (7.62, "SIG1", "lbl"), (10.16, "SIG2", "lbl"), (12.70, "SIG3", "lbl")]:
        px, py = j5x - 5.08, j5y + dy
        if kind == "nc":
            sch_items.append(sch_no_connect(px, py))
        else:
            sch_items.append(sch_wire(px - 7.62, py, px, py))
            if kind == "3v":
                sch_items.append(sch_symbol_instance("power:+3V3", f"#PWR{pwr_idx:03d}", "+3V3", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
            elif kind == "gnd":
                sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
            else:
                sch_items.append(sch_label(name, px - 7.62, py, 0))

    for ti in range(4):
        tx, ty = 172.72 + ti * 33.02, 121.92
        sch_items.append(sch_symbol_instance("Connector_Generic:Conn_01x08", f"J{ti+1}", f"TILE_{ti}", "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical", tx, ty, 0, [str(i) for i in range(1, 9)], sheet_uuid))
        for dy, name, kind in [(-7.62, "+3V3", "3v"), (-5.08, "GND", "gnd"), (-2.54, "S0", "lbl"), (0.0, "S1", "lbl"), (2.54, "S2", "lbl"), (5.08, "S3", "lbl"), (7.62, f"SIG{ti}", "lbl"), (10.16, "GND", "gnd")]:
            px, py = tx - 5.08, ty + dy
            sch_items.append(sch_wire(px - 7.62, py, px, py))
            if kind == "3v":
                sch_items.append(sch_symbol_instance("power:+3V3", f"#PWR{pwr_idx:03d}", "+3V3", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
            elif kind == "gnd":
                sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
            else:
                sch_items.append(sch_label(name, px - 7.62, py, 0))

    j7x, j7y = 172.72, 48.26
    sch_items.append(sch_symbol_instance("Connector_Generic:Conn_01x04", "J7", "I2C_EXP", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", j7x, j7y, 0, ["1", "2", "3", "4"], sheet_uuid))
    for dy, name, kind in [(-2.54, "+3V3", "3v"), (0.0, "GND", "gnd"), (2.54, "SDA", "lbl"), (5.08, "SCL", "lbl")]:
        px, py = j7x - 5.08, j7y + dy
        sch_items.append(sch_wire(px - 7.62, py, px, py))
        if kind == "3v":
            sch_items.append(sch_symbol_instance("power:+3V3", f"#PWR{pwr_idx:03d}", "+3V3", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        elif kind == "gnd":
            sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        else:
            sch_items.append(sch_label(name, px - 7.62, py, 0))

    j8x, j8y = 213.36, 48.26
    sch_items.append(sch_symbol_instance("Connector_Generic:Conn_01x03", "J8", "STATUS_LED", "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", j8x, j8y, 0, ["1", "2", "3"], sheet_uuid))
    for dy, name, kind in [(-2.54, "VDD_LED", "lbl"), (0.0, "LED_OUT", "lbl"), (2.54, "GND", "gnd")]:
        px, py = j8x - 5.08, j8y + dy
        sch_items.append(sch_wire(px - 7.62, py, px, py))
        if kind == "gnd":
            sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", px - 7.62, py, 0, ["1"], sheet_uuid, True)); pwr_idx += 1
        else:
            sch_items.append(sch_label(name, px - 7.62, py, 0))

    for hi in range(1, 5):
        hx_s, hy_s = 60.96 + (hi - 1) * 12.70, 165.10
        sch_items.append(sch_symbol_instance("Mechanical:MountingHole_Pad", f"H{hi}", "M3", "MountingHole:MountingHole_3.2mm_M3_Pad", hx_s, hy_s, 0, ["1"], sheet_uuid))
        sch_items.append(sch_symbol_instance("power:GND", f"#PWR{pwr_idx:03d}", "GND", "", hx_s, hy_s + 2.54, 0, ["1"], sheet_uuid, True)); pwr_idx += 1

    sch_txt = (
        '(kicad_sch\n\t(version 20260101)\n\t(generator "eeschema")\n\t(generator_version "10.0")\n'
        f'\t(uuid "{sheet_uuid}")\n\t(paper "A3")\n'
        '\t(title_block (title "chess_rig Controller Hub v1.2 (DevKitC + ADS1115 + 1N4007 LED)") (rev "1.2"))\n'
        f'\t(lib_symbols\n{lib_syms}\n\t)\n'
        + "\n".join(sch_items)
        + '\n\t(sheet_instances (path "/" (page "1")))\n\t(embedded_fonts no)\n)\n'
    )
    (out_dir / "controller_hub.kicad_sch").write_text(sch_txt, encoding="utf-8")
    (out_dir / "controller_hub.kicad_pro").write_text(make_kicad_pro("controller_hub", sheet_uuid, "controller_hub"), encoding="utf-8")

    # --- PCB (90.0 x 65.0 mm; outward perimeter headers so low-profile box never collides) ---
    nets = [
        (0, ""), (1, "+3V3"), (2, "GND"), (3, "+5V"),
        (4, "S0"), (5, "S1"), (6, "S2"), (7, "S3"),
        (8, "SDA"), (9, "SCL"),
        (10, "SIG0"), (11, "SIG1"), (12, "SIG2"), (13, "SIG3"),
        (14, "LED_SIG"), (15, "LED_OUT"), (16, "VDD_LED"),
    ]
    fps: list[str] = []
    texts: list[str] = []
    router = GridRouter(90.0, 65.0, step_mm=0.5)

    for hi, (hx, hy) in enumerate([(5.0, 5.0), (85.0, 5.0), (5.0, 60.0), (85.0, 60.0)], start=1):
        s, mpads = build_footprint_instance(
            "MountingHole:MountingHole_3.2mm_M3_Pad",
            r"MountingHole.pretty\MountingHole_3.2mm_M3_Pad.kicad_mod",
            f"H{hi}", "M3", hx, hy, 0.0, "F.Cu", {"1": (2, "GND")}, (0.0, -4.0),
        )
        fps.append(s)
        router.register_pads(list(mpads.values()))

    s, j6_pads = build_footprint_instance(
        "Connector_PinHeader_2.54mm:PinHeader_1x09_P2.54mm_Vertical",
        r"Connector_PinHeader_2.54mm.pretty\PinHeader_1x09_P2.54mm_Vertical.kicad_mod",
        "J6", "ESP32_DEVKIT", 6.0, 20.0, 0.0, "F.Cu",
        {"1": (3, "+5V"), "2": (2, "GND"), "3": (4, "S0"), "4": (5, "S1"), "5": (6, "S2"), "6": (7, "S3"), "7": (8, "SDA"), "8": (9, "SCL"), "9": (14, "LED_SIG")},
        (3.5, 0.0),
    )
    fps.append(s); router.register_pads(list(j6_pads.values()))

    s, u1_pads = build_footprint_instance(
        "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
        r"Package_TO_SOT_SMD.pretty\SOT-223-3_TabPin2.kicad_mod",
        "U1", "AMS1117-3.3", 24.0, 18.0, 0.0, "F.Cu",
        {"1": (2, "GND"), "2": (1, "+3V3"), "3": (3, "+5V")}, (0.0, -5.2),
    )
    fps.append(s); router.register_pads(list(u1_pads.values()))

    s, c1_pads = build_footprint_instance(
        "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder",
        r"Capacitor_SMD.pretty\C_1206_3216Metric_Pad1.33x1.80mm_HandSolder.kicad_mod",
        "C1", "10uF", 18.0, 28.0, 0.0, "F.Cu", {"1": (3, "+5V"), "2": (2, "GND")}, (0.0, -2.0),
    )
    fps.append(s); router.register_pads(list(c1_pads.values()))

    s, c2_pads = build_footprint_instance(
        "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder",
        r"Capacitor_SMD.pretty\C_1206_3216Metric_Pad1.33x1.80mm_HandSolder.kicad_mod",
        "C2", "22uF", 31.0, 28.0, 0.0, "F.Cu", {"1": (1, "+3V3"), "2": (2, "GND")}, (0.0, -2.0),
    )
    fps.append(s); router.register_pads(list(c2_pads.values()))

    s, c3_pads = build_footprint_instance(
        "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder",
        r"Capacitor_SMD.pretty\C_0805_2012Metric_Pad1.18x1.45mm_HandSolder.kicad_mod",
        "C3", "100nF", 39.0, 14.0, 0.0, "F.Cu", {"1": (1, "+3V3"), "2": (2, "GND")}, (0.0, -1.8),
    )
    fps.append(s); router.register_pads(list(c3_pads.values()))

    s, r1_pads = build_footprint_instance(
        "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder",
        r"Resistor_SMD.pretty\R_0805_2012Metric_Pad1.20x1.40mm_HandSolder.kicad_mod",
        "R1", "4.7k", 34.0, 42.0, 0.0, "F.Cu", {"1": (1, "+3V3"), "2": (8, "SDA")}, (0.0, -1.8),
    )
    fps.append(s); router.register_pads(list(r1_pads.values()))

    s, r2_pads = build_footprint_instance(
        "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder",
        r"Resistor_SMD.pretty\R_0805_2012Metric_Pad1.20x1.40mm_HandSolder.kicad_mod",
        "R2", "4.7k", 34.0, 47.0, 0.0, "F.Cu", {"1": (1, "+3V3"), "2": (9, "SCL")}, (0.0, -1.8),
    )
    fps.append(s); router.register_pads(list(r2_pads.values()))

    s, j7_pads = build_footprint_instance(
        "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
        r"Connector_PinHeader_2.54mm.pretty\PinHeader_1x04_P2.54mm_Vertical.kicad_mod",
        "J7", "I2C_EXP", 84.0, 38.0, 0.0, "F.Cu",
        {"1": (1, "+3V3"), "2": (2, "GND"), "3": (8, "SDA"), "4": (9, "SCL")}, (-3.5, 0.0),
    )
    fps.append(s); router.register_pads(list(j7_pads.values()))

    s, r3_pads = build_footprint_instance(
        "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder",
        r"Resistor_SMD.pretty\R_0805_2012Metric_Pad1.20x1.40mm_HandSolder.kicad_mod",
        "R3", "330", 66.0, 23.0, 0.0, "F.Cu", {"1": (14, "LED_SIG"), "2": (15, "LED_OUT")}, (0.0, -1.8),
    )
    fps.append(s); router.register_pads(list(r3_pads.values()))

    s, r4_pads = build_footprint_instance(
        "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder",
        r"Resistor_SMD.pretty\R_0805_2012Metric_Pad1.20x1.40mm_HandSolder.kicad_mod",
        "R4", "1k", 75.0, 32.0, 0.0, "F.Cu", {"1": (16, "VDD_LED"), "2": (2, "GND")}, (0.0, 1.8),
    )
    fps.append(s); router.register_pads(list(r4_pads.values()))

    s, d1_pads = build_footprint_instance(
        "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal",
        r"Diode_THT.pretty\D_DO-41_SOD81_P10.16mm_Horizontal.kicad_mod",
        "D1", "1N4007", 74.0, 26.0, 90.0, "F.Cu", {"1": (16, "VDD_LED"), "2": (3, "+5V")}, (-3.0, -5.0),
    )
    fps.append(s); router.register_pads(list(d1_pads.values()))

    s, j8_pads = build_footprint_instance(
        "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
        r"Connector_PinHeader_2.54mm.pretty\PinHeader_1x03_P2.54mm_Vertical.kicad_mod",
        "J8", "STATUS_LED", 84.0, 18.0, 0.0, "F.Cu",
        {"1": (16, "VDD_LED"), "2": (15, "LED_OUT"), "3": (2, "GND")}, (-3.5, 0.0),
    )
    fps.append(s); router.register_pads(list(j8_pads.values()))

    s, j5_pads = build_footprint_instance(
        "Connector_PinHeader_2.54mm:PinHeader_1x10_P2.54mm_Vertical",
        r"Connector_PinHeader_2.54mm.pretty\PinHeader_1x10_P2.54mm_Vertical.kicad_mod",
        "J5", "ADS1115_MOD", 50.0, 20.0, 0.0, "F.Cu",
        {"1": (1, "+3V3"), "2": (2, "GND"), "3": (9, "SCL"), "4": (8, "SDA"), "5": (2, "GND"), "7": (10, "SIG0"), "8": (11, "SIG1"), "9": (12, "SIG2"), "10": (13, "SIG3")},
        (-3.0, -2.5),
    )
    fps.append(s); router.register_pads(list(j5_pads.values()))

    # Tile headers spaced along top (J1, J2) and bottom (J3, J4) perimeters for outward right-angle headers / direct solder
    tile_header_pos = [
        (18.0, 7.0, 90.0, (0.0, -3.5)),
        (54.0, 7.0, 90.0, (0.0, -3.5)),
        (18.0, 58.0, 90.0, (0.0, -3.5)),
        (54.0, 58.0, 90.0, (0.0, -3.5)),
    ]
    tile_pads = []
    for ti, (tx_p, ty_p, trot, tlbl) in enumerate(tile_header_pos):
        s, tpads = build_footprint_instance(
            "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical",
            r"Connector_PinHeader_2.54mm.pretty\PinHeader_1x08_P2.54mm_Vertical.kicad_mod",
            f"J{ti+1}", f"TILE_{ti}", tx_p, ty_p, trot, "F.Cu",
            {"1": (1, "+3V3"), "2": (2, "GND"), "3": (4, "S0"), "4": (5, "S1"), "5": (6, "S2"), "6": (7, "S3"), "7": (10 + ti, f"SIG{ti}"), "8": (2, "GND")},
            tlbl,
        )
        fps.append(s); router.register_pads(list(tpads.values()))
        tile_pads.append(tpads)

    # Bridge U1 (AMS1117-3.3) left pin 2 (-3.15, 0) to tab pin 2 (+3.15, 0) directly + thermal vias for +3V3 pour
    router.add_manual_segment(20.85, 18.0, 27.15, 18.0, 0.5, "F.Cu", 1)
    for vx, vy in [(23.0, 13.5), (26.0, 13.5), (29.5, 13.5), (29.5, 22.0)]:
        router.add_manual_via(vx, vy, 1)

    # GND vias for SMD GND pads & stitching near perimeter header GND pins
    for gp, dx, dy in [(u1_pads["1"], -2.5, 0.0), (c1_pads["2"], 0.0, 2.0), (c2_pads["2"], 0.0, 2.0), (c3_pads["2"], 2.0, 0.0), (r4_pads["2"], 2.0, 0.0)]:
        vx, vy = round((gp.wx + dx) * 2) / 2, round((gp.wy + dy) * 2) / 2
        router.add_manual_segment(gp.wx, gp.wy, vx, vy, 0.4, "F.Cu", 2)
        router.add_manual_via(vx, vy, 2)
    for ti in range(4):
        gp = tile_pads[ti]["8"]
        dy = -3.0 if ti < 2 else 3.0
        vx, vy = round(gp.wx * 2) / 2, round((gp.wy + dy) * 2) / 2
        router.add_manual_segment(gp.wx, gp.wy, vx, vy, 0.4, "F.Cu", 2)
        router.add_manual_via(vx, vy, 2)

    # Route signals cleanly via A*: planar F.Cu analog/I2C/LED first, then B.Cu S0..S3 & +3V3 trunks
    router.route_chain(3, [pad_pt(j6_pads["1"]), pad_pt(c1_pads["1"]), pad_pt(u1_pads["3"])], width=0.5, prefer_layer=0)
    router.route_point_to_point(3, pad_pt(u1_pads["3"]), pad_pt(d1_pads["2"]), width=0.4, prefer_layer=0)
    router.route_point_to_point(16, pad_pt(d1_pads["1"]), pad_pt(j8_pads["1"]), width=0.4, prefer_layer=0)
    router.route_point_to_point(16, pad_pt(d1_pads["1"]), pad_pt(r4_pads["1"]), width=0.25, prefer_layer=0)
    router.route_point_to_point(14, pad_pt(j6_pads["9"]), pad_pt(r3_pads["1"]), width=0.25, prefer_layer=0)
    router.route_point_to_point(15, pad_pt(r3_pads["2"]), pad_pt(j8_pads["2"]), width=0.25, prefer_layer=0)

    for ti in range(4):
        router.route_point_to_point(10 + ti, pad_pt(tile_pads[ti]["7"]), pad_pt(j5_pads[str(7 + ti)]), width=0.25, prefer_layer=0)

    router.route_chain(8, [pad_pt(j6_pads["7"]), pad_pt(r1_pads["2"]), pad_pt(j5_pads["4"]), pad_pt(j7_pads["3"])], width=0.25, prefer_layer=0)
    router.route_chain(9, [pad_pt(j6_pads["8"]), pad_pt(r2_pads["2"]), pad_pt(j5_pads["3"]), pad_pt(j7_pads["4"])], width=0.25, prefer_layer=0)

    # Route +3V3 taps to all 4 tile headers and core passives before S0..S3 so THT pin 1 never gets boxed in
    router.route_chain(1, [
        pad_pt(u1_pads["2"]), pad_pt(c2_pads["1"]), pad_pt(c3_pads["1"]), pad_pt(r1_pads["1"]), pad_pt(r2_pads["1"]),
        pad_pt(j5_pads["1"]), pad_pt(j7_pads["1"]),
    ], width=0.35, prefer_layer=0)
    router.route_point_to_point(1, pad_pt(u1_pads["2"]), pad_pt(tile_pads[0]["1"]), width=0.35, prefer_layer=0)
    router.route_point_to_point(1, pad_pt(j5_pads["1"]), pad_pt(tile_pads[1]["1"]), width=0.35, prefer_layer=0)
    router.route_point_to_point(1, pad_pt(c2_pads["1"]), pad_pt(tile_pads[2]["1"]), width=0.35, prefer_layer=0)
    router.route_point_to_point(1, pad_pt(j7_pads["1"]), pad_pt(tile_pads[3]["1"]), width=0.35, prefer_layer=0)

    for j6p, jp, nid in [("6", "6", 7), ("5", "5", 6), ("4", "4", 5), ("3", "3", 4)]:
        pts = [pad_pt(j6_pads[j6p]), pad_pt(tile_pads[0][jp]), pad_pt(tile_pads[1][jp]), pad_pt(tile_pads[3][jp]), pad_pt(tile_pads[2][jp])]
        router.route_chain(nid, pts, width=0.25, prefer_layer=1)

    texts.append(pcb_text("chess_rig Hub v1.2", 45.0, 2.5, "F.SilkS", 1.4))
    texts.append(pcb_text("J6: 5V G S0-3 SDA SCL LED", 22.0, 52.0, "F.SilkS", 1.0))
    texts.append(pcb_text("ADS1115 FLUSH (1:3V3)", 58.0, 14.0, "F.SilkS", 1.0))
    texts.append(pcb_text("J8 1:VDD 2:DI 3:G", 77.0, 12.0, "F.SilkS", 1.0))
    texts.append(pcb_text("1:3V3", 18.0, 11.0, "F.SilkS", 1.0))
    texts.append(pcb_text("1:3V3", 54.0, 11.0, "F.SilkS", 1.0))
    texts.append(pcb_text("1:3V3", 18.0, 54.0, "F.SilkS", 1.0))
    texts.append(pcb_text("1:3V3", 54.0, 54.0, "F.SilkS", 1.0))

    zones = [
        pcb_zone(1, "+3V3", "F.Cu", 19.0, 11.0, 33.5, 24.5, priority=1),
        pcb_zone(1, "+3V3", "B.Cu", 19.0, 11.0, 33.5, 24.5, priority=1),
        pcb_zone(2, "GND", "F.Cu", 0.5, 0.5, 89.5, 64.5, priority=0),
        pcb_zone(2, "GND", "B.Cu", 0.5, 0.5, 89.5, 64.5, priority=0),
    ]

    pcb_txt = "\n".join([
        pcb_header(nets),
        pcb_rect_outline(0.0, 0.0, 90.0, 65.0),
        *fps,
        *texts,
        *router.segments,
        *router.vias,
        *zones,
        ")",
    ])
    (out_dir / "controller_hub.kicad_pcb").write_text(pcb_txt, encoding="utf-8")


if __name__ == "__main__":
    generate_tile_4x4()
    generate_controller_hub()
    print("Generated KiCad 10 projects in", KICAD_OUT)
