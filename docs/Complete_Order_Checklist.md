# `chess_rig` — Complete Order, Material & Hardware Checklist (Purist Edition)

Everything you need to upload, buy, and bench-verify before assembling—updated with every critic fix verified (`5 mm` pocket, `10 mm` Hub & `15 mm + 3 mm` center standoffs, `03b` nut pockets over `03c` screw holes, `U1` copper pour, `R4` LED preload, `10 cm` USB-C layout, and safe RMT/USB-CDC firmware).

---

## 1. Custom PCBs — Upload to Robu / LionCircuits / JLCPCB

Upload both `.zip` Gerber archives (verified in KiCad 10: **0 ERC errors, 0 DRC errors, 0 unconnected items**, `0` unmirrored back-silkscreen warnings, zones refilled):

- [ ] **`tile_4x4` Sensor Tile** — [tile_4x4_gerbers.zip](../hardware/kicad/tile_4x4/tile_4x4_gerbers.zip)
  - **Qty:** **5 pcs** (`4` used + `1` spare) · `216 × 216 mm`, 2-layer FR4, `1.6 mm`, `1 oz` Cu
- [ ] **`controller_hub` Hub PCB (v1.2)** — [controller_hub_gerbers.zip](../hardware/kicad/controller_hub/controller_hub_gerbers.zip)
  - **Qty:** **2–5 pcs** (`1` used + spares) · `90 × 65 mm`, 2-layer FR4, `1.6 mm`, `1 oz` Cu *(`U1` 2-layer `+3V3` thermal pour + `D1` `1N4007` + `R4` `1 kΩ` preload + silkscreen pin labels)*

---

## 2. Wood, MDF & Teak — Ask ARC India to Cut It

Give the shop all **9 `.dxf` files** (`Qty: 1` each) from [hardware/cad/](../hardware/cad) plus **[workshop_sheet.pdf](../hardware/cad/workshop_sheet.pdf)** (parts list, side strips, squares to stain). The sheets are `498 × 498 mm`; with the teak edges the board is `510 × 510 × 30 mm`.

> - **Red (`CUT`)** = cut through · **Blue (`SCORE`)** = engrave about `0.2 mm` deep, only on `01` · **Green (`MITRE`)** = reference line on `06`, not a cut

- [ ] **Shop:** [ARC India](https://www.e-arc.in/product/laser-cutting/), Gottigere, Bangalore. Ask for laser cutting, not CNC wood carving. [SajWorld](https://www.indiamart.com/proddetail/wood-laser-cutting-services-2857657052530.html) can do the thin MDF only.
- [ ] **Before cutting:** get the real thickness of every sheet, approve a finished test piece, and check that the rings in `05` (`43/40/37/31 mm`) match the bases of your pieces. [Section 2 of the guide](BOM_and_Assembly.md#2-cutting-the-wood-arc-india-bangalore) says how to change the drawings if something differs.
- [ ] [01_top_playing_surface_4mm_teak_ply.dxf](../hardware/cad/01_top_playing_surface_4mm_teak_ply.dxf) — **Qty: 1** (`4 mm` teak-faced plywood, straight grain)
- [ ] [02_pcb_pocket_layer_3mm_mdf.dxf](../hardware/cad/02_pcb_pocket_layer_3mm_mdf.dxf) — **Qty: 1** (`3 mm` MDF — keep the `4× Ø12/3.2 mm` standoff shims + `2× 24×12 mm` USB-C blocks cut from its middle)
- [ ] [02b_pcb_pocket_spacer_2mm_mdf.dxf](../hardware/cad/02b_pcb_pocket_spacer_2mm_mdf.dxf) — **Qty: 1** (`2 mm` MDF — stacks with `02` for a **`5 mm` pocket = `3.4 mm` clearance above `F.Cu`**)
- [ ] [03a_frame_wall_solid_6mm_ply.dxf](../hardware/cad/03a_frame_wall_solid_6mm_ply.dxf) — **Qty: 1** (`6 mm` plywood — `422 × 422 mm` opening, `5.0 mm` tile ledge + `22 × 12 mm` front LED wire notch)
- [ ] [03b_frame_wall_middle_nut_pockets_6mm_ply.dxf](../hardware/cad/03b_frame_wall_middle_nut_pockets_6mm_ply.dxf) — **Qty: 1** (`6 mm` plywood — middle wall, `442 × 442 mm` cavity + `14 mm` USB-C slot + **`9× 5.55 mm` snug M3 hex-nut pockets**)
- [ ] [03c_frame_wall_bottom_screw_holes_6mm_ply.dxf](../hardware/cad/03c_frame_wall_bottom_screw_holes_6mm_ply.dxf) — **Qty: 1** (`6 mm` plywood — bottom wall, `442 × 442 mm` + USB-C slot + **`9× Ø3.5 mm` perimeter screw holes**)
- [ ] [04_bottom_cover_plate_3mm_mdf.dxf](../hardware/cad/04_bottom_cover_plate_3mm_mdf.dxf) — **Qty: 1** (`3 mm` MDF, `497 × 497 mm` so it drops out between the teak strips — `9` perim + `4` Hub (`90×65`) + `4` center tile standoff holes)
- [ ] [05_piece_spacer_rings_2mm_mdf.dxf](../hardware/cad/05_piece_spacer_rings_2mm_mdf.dxf) — **Qty: 1** (`2 mm` MDF — 38 piece magnet rings, `10.5 mm` ID, for `1.5` or `2 mm` thick magnets)
- [ ] [06_side_strips_6mm_teak.dxf](../hardware/cad/06_side_strips_6mm_teak.dxf) — **Qty: 1** (`6 mm` solid teak — 4 strips `510 × 30 mm`, ends mitred at `45°`, USB-C opening in one; a carpenter can make these if the cutting shop can't)

---

## 3. Electronics Components (All Stocked Items Listed in [products.txt](../products.txt))

- [ ] **1× WeAct `ESP32S3-B` N16R8 (`62.7 × 25.4 mm`, WITHOUT headers soldered)** *(`GPIO 4–10` brought out, onboard RGB on `GPIO 48`; backup is a generic headerless `N16R8` board, where you need to check both)*
- [ ] **70× `49E` / `OH49E` Linear Hall Sensors** (`TO-92S` bare 3-leg; `64` used + `6` spare)
- [ ] **5× `CD74HC4067M` (`SOIC-24W` wide body)** (`4` used + `1` spare)
- [ ] **1× `ADS1115` 16-bit I2C ADC Module** *(verify `VDD, GND, SCL, SDA, ADDR, ALRT, A0–A3` order)*
- [ ] **2–3× `TLV1117LV33DCYR` 3.3 V Regulator (`SOT-223` SMD)** (`U1` on Hub) *(same pins as `AMS1117-3.3`, which also works)*
- [ ] **1–2× `20 mm` LilyPad `WS2812` RGB LED Module** *(check width `<= 21 mm`)*
- [ ] **2–5× `1N4007` Diode (`DO-41` THT)** (`D1` on Hub)
- [ ] **SMD Passives (`0805`/`1206`):** `25× 100 nF (0805)`, `5× 10 µF (1206)`, `5× 4.7 kΩ (0805)`, `5× 330 Ω (0805)`, **`5× 1 kΩ (0805)` (`R4` LED preload)** *(a second `10 µF` goes in `C2`; buy `5× 22 µF (1206)` only if you fit an `AMS1117-3.3`)*

---

## 4. Headers, `40 cm` Cables & Power

- [ ] **1× Straight `1×40` `2.54 mm` Male Pin Header** — cut `1×10` for **flush-soldering `ADS1115` onto `J5`**, short pins up *(NO female socket!)*
- [ ] **3× Right-Angle (`90°`) `1×40` `2.54 mm` Male Pin Headers** (or one pack of 5) — `80` pins required across `4× J1` tiles + outward `J1..J4, J6..J8` Hub
- [ ] **2× Packs of 40-pin `40 cm` Female-to-Female Dupont Ribbon (`80` wires)** *(Tile 0/2 need `~25–30+ cm` reach)*
- [ ] **1× `10 cm` USB-C `90°` Male-to-Female Extension (DFRobot `FIT0953`)** — mount the ESP32 board at `X≈395, Y≈120` with its ports facing the right wall, connect to native **`USB`** port, and glue the socket between the 2 MDF blocks from `02`
- [ ] **1× `5 V / 1 A+` USB-A Charger + `1 m` USB-A to USB-C Data/Power Cable** *(not C-to-C through the extension; its plug must be slimmer than the `14 × 12 mm` opening in the teak; total draw exceeds `500 mA` USB 2.0 laptop port)*
- [ ] **2 mm Heat-Shrink Tubing**

---

## 5. Fasteners, Standoffs, Bumper Feet & Wood Finish

- [ ] **1× Pack (25×) `M3 × 12 mm` Button-Head Screws + `M3` Flat Washers** (`9` close `04 -> 03c -> nut in 03b` + `4` bolt tile centers into `18 mm` standoffs, where there is only `3.4 mm` of room, so no socket caps)
- [ ] **2× Packs (20–24×) `M3 × 6 mm` Screws With Nuts** (`4` Hub top + `4` Hub bottom + `4` center standoff bottom + spares; `9` of the nuts go into `03b` and must measure `5.5 mm` across flats)
- [ ] **1× Pack `M3 × 10 mm` Female-to-Female Brass Standoffs** (`4` for Hub v1.2 — zero internal collision with opposing `M3 × 6` screws)
- [ ] **1× Pack `M3 × 15 mm` Female-to-Female Nylon Standoffs** (`4`, each with one of `02`'s free `3.0 mm` MDF shims on top = `18.0 mm` center tile support)
- [ ] **4× Silicone/Rubber Bumper Feet (`>= 4 mm` tall)** *(clears the screw heads under the base)*
- [ ] **Heavy-Duty Double-Sided Foam Tape** + **Fevicol SH** + **5-Min Clear Epoxy / Fevi Kwik Gel**
- [ ] **3.75" Wooden Staunton Set (`34` pcs)** + **1 pack of 50 `10 × 1.5 mm` N35 Magnets** (`34` used) + **A4 Self-Adhesive Green Felt**
- [ ] **Gluing the teak edges:** `320 grit` sandpaper, painter's tape or a strap, acetone
- [ ] **Teak finish, only if the shop doesn't do it:** walnut stain, epoxy insulator, PU sealer and matt PU from one maker, craft knife, lint-free cloths *(or take `01` and `06` to a furniture polisher)*

---

## 6. Mandatory Bench Pre-Checks & Build Order

1. **Bench Checks Before Assembly:** Verify LilyPad `<= 21 mm`, magnets are `10 mm` across and no more than `2 mm` thick, nuts measure `5.5 mm` across flats, the three `6 mm` sheets total `18 mm`, the USB-C socket and its two MDF blocks stack to `12 mm` or less, the cable's plug fits through the `14 × 12 mm` opening in the teak, `ADS1115` header order matches `J5`, the ESP32 board is headerless, and test **1× `49E`** at `3.0–3.3 V` with **1× White N35 magnet North-down** over the printed face (`whitePositiveDelta = false`) + check regulator `U1` warmth under `~0.5 A` load.
2. **Finish the Teak (`01` and `06`) First; Assemble & Test Before Gluing `01`!** Wood-glue `03b` onto `03c`, epoxy the `9` nuts into `03b`, then add `03a + 02 + 02b` (keep `04` unglued) and sand the sides level. Mount the Hub, ESP32 board, center standoffs and USB-C socket on `04`, screw `04` to the frame, and plug in every cable. Then lower all 4 tiles into `02+02b` from above with **every `R0C0` corner facing back-left (`a8`)**, plugging each ribbon in as you go, and bolt the center holes (`M3 × 12 mm`). Lay `01` on top without glue, flash `firmware/`, switch on with the board empty, and verify all 64 squares **before** gluing anything on top. Then glue on `01`, and the four teak strips last. Every step is in [BOM_and_Assembly.md](BOM_and_Assembly.md).
