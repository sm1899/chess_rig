# chess_rig — Complete India BOM, Fabrication & Desk Assembly Guide (Purist Edition)

A tournament-sized wooden smart chessboard: **54 mm squares**, **510 × 510 × 30 mm** overall, with a teak-faced top, solid teak edges and a **39 mm border on all 4 sides**. It uses **64× `49E` / `OH49E` linear Hall sensors**, **`10 mm` N35 piece magnets** (Occupancy + White/Black color detection), a **WeAct `ESP32S3-B` N16R8 board (without headers)**, and **1 discreet `3.2 mm` front-rim pinhole status LED** driven by a `20 mm` LilyPad `WS2812` module (zero screens, zero buzzers).

**Status, December 2026:** checked on the computer only, not built yet. Expect small changes once the real wood sheets have been measured.

---

## 1. PCB Fabrication (Robu / LionCircuits / JLCPCB)

Upload both pre-exported Gerber `.zip` files (verified cleanly in KiCad 10 with **0 ERC errors, 0 DRC errors, 0 unconnected items**, zones refilled):

1. **`tile_4x4` Sensor Tile** (`216 × 216 mm`, 2-layer FR4, `1.6 mm`, `1 oz` Cu):
   - File: [tile_4x4_gerbers.zip](../hardware/kicad/tile_4x4/tile_4x4_gerbers.zip)
   - Order quantity: **5 pcs** (`4` used for the 8×8 grid + `1` spare) · **~₹1,600 – ₹3,200**
2. **`controller_hub` Hub PCB (v1.2)** (`90 × 65 mm`, 2-layer FR4, `1.6 mm`, `1 oz` Cu):
   - File: [controller_hub_gerbers.zip](../hardware/kicad/controller_hub/controller_hub_gerbers.zip)
   - Features 2-layer `+3V3` thermal copper pour + vias around the 3.3 V regulator `U1` (`TLV1117LV33` or `AMS1117-3.3`, same pins), spaced outward perimeter headers, `1N4007` diode `D1`, and `1 kΩ` preload resistor `R4`.
   - Order quantity: **2–5 pcs** (`1` used + spares) · **~₹450 – ₹850**

---

## 2. Cutting the Wood (ARC India, Bangalore)

Give the shop all **9 `.dxf` files** in [hardware/cad/](../hardware/cad) (**one of each**, full size, in mm) and **[workshop_sheet.pdf](../hardware/cad/workshop_sheet.pdf)**, which has the parts list, the drawing of the side strips and the squares to stain.

- **First choice: [ARC India](https://www.e-arc.in/product/laser-cutting/), Gottigere.** Its page lists laser cutting and engraving of MDF, plywood and wood up to `20 mm` thick, sheets up to `8 × 4 ft`, and single pieces. Ask for laser cutting: its CNC wood carving is priced by the square inch.
- **Thin sheets only: [SajWorld](https://www.indiamart.com/proddetail/wood-laser-cutting-services-2857657052530.html).** It lists MDF up to `3–4 mm`, so it can't cut the `6 mm` walls.
- **Teak strips (`06`):** if the cutting shop won't make them, a carpenter can, from page 2 of the PDF. [South Indian Timbers](https://dir.indiamart.com/bengaluru/wooden-beading.html) lists teak beading in custom sizes.

| File | Material & Thickness | Qty | Purpose |
|---|---|---|---|
| [01_top_playing_surface_4mm_teak_ply.dxf](../hardware/cad/01_top_playing_surface_4mm_teak_ply.dxf) | **4 mm teak-faced plywood**, straight grain (quarter cut) | 1 | Playing surface (engraved `0.2 mm` grid + double hairline border + `Ø3.2 mm` LED pinhole) |
| [02_pcb_pocket_layer_3mm_mdf.dxf](../hardware/cad/02_pcb_pocket_layer_3mm_mdf.dxf) | **3 mm MDF** | 1 | Lower pocket layer. Keep the small parts cut from its middle: `4× Ø12/3.2 mm` standoff shims + `2× 24×12 mm` blocks that hold the USB-C socket |
| [02b_pcb_pocket_spacer_2mm_mdf.dxf](../hardware/cad/02b_pcb_pocket_spacer_2mm_mdf.dxf) | **2 mm MDF** | 1 | Stacked on `02` for a **`5 mm` pocket (`3.4 mm` headroom above tile `F.Cu`** for `49E` sensors, `J1` pins & center screws) |
| [03a_frame_wall_solid_6mm_ply.dxf](../hardware/cad/03a_frame_wall_solid_6mm_ply.dxf) | **6 mm plywood** | 1 | Top wall ring (`422 × 422 mm` opening = continuous `5.0 mm` tile ledge + `22 × 12 mm` front LED wire notch) |
| [03b_frame_wall_middle_nut_pockets_6mm_ply.dxf](../hardware/cad/03b_frame_wall_middle_nut_pockets_6mm_ply.dxf) | **6 mm plywood** | 1 | Middle wall ring (`442 × 442 mm` opening + USB-C slot + **`9× 5.55 mm` M3 hex-nut pockets**; the nuts rest on `03c`) |
| [03c_frame_wall_bottom_screw_holes_6mm_ply.dxf](../hardware/cad/03c_frame_wall_bottom_screw_holes_6mm_ply.dxf) | **6 mm plywood** | 1 | Bottom wall ring (`442 × 442 mm` opening + USB-C slot + **`9× Ø3.5 mm` perimeter screw holes**) |
| [04_bottom_cover_plate_3mm_mdf.dxf](../hardware/cad/04_bottom_cover_plate_3mm_mdf.dxf) | **3 mm MDF** | 1 | Removable base (`9` perimeter + `4` Hub (`90×65`) + `4` center tile standoff holes). At `497 × 497 mm` it is `1 mm` smaller than the other sheets, so it drops out between the teak strips |
| [05_piece_spacer_rings_2mm_mdf.dxf](../hardware/cad/05_piece_spacer_rings_2mm_mdf.dxf) | **2 mm MDF** | 1 | 38 piece spacer rings (`43/40/37/31 mm` OD, `10.5 mm` ID for `10 mm` N35 magnets, `1.5` or `2 mm` thick) |
| [06_side_strips_6mm_teak.dxf](../hardware/cad/06_side_strips_6mm_teak.dxf) | **6 mm solid teak** | 1 (4 strips) | Teak edges, `510 × 30 mm` each, ends mitred at `45°`, USB-C opening in the right-hand strip |

*(Line colours: **`CUT`** = red, cut through. **`SCORE`** = blue, engrave about `0.2 mm` deep, only on `01`. **`MITRE`** = green, only on `06`: a reference line, not a cut.)*

**Before anything is cut:**

1. **Ask the shop to measure its sheets.** Real sheets are often a little thicker or thinner than their label, and the teak strips must be as high as the whole stack. If the numbers differ, change them at the top of [generate_cad.py](../scripts/generate_cad.py), then make the files again:

   ```
   pip install ezdxf matplotlib numpy scipy shapely trimesh mapbox_earcut
   python scripts/generate_cad.py
   python scripts/generate_workshop_sheet.py
   python scripts/export_3d_assembly.py
   ```

2. **Measure the bases of your chess pieces.** The rings in `05` are made for `43 mm` (2 kings), `40 mm` (4 queens), `37 mm` (14 rooks, knights and bishops) and `31 mm` (18 pawns), spares included. If your set differs, change the sizes in `build_05_spacer_rings()` in the same script.

---

## 3. Electronics & Mechanical BOM (India — Stocked Links in [products.txt](../products.txt))

| Qty | Part | Spec / Package | Notes |
|---|---|---|---|
| 1 | **WeAct `ESP32S3-B` (WITHOUT headers soldered)** | `N16R8`, `62.7 × 25.4 mm` | Foam-taped to `04` at `X≈395, Y≈120`, both USB-C ports facing the right wall. Backup: generic headerless `N16R8` board |
| 1–2 | **`20 mm` LilyPad `WS2812` RGB LED** | `<= 21 mm` diameter | Under front `Ø3.2 mm` pinhole in `02` |
| 2–5 | **`1N4007` Diode (`DO-41`) + `5× 1 kΩ (0805)`** | `D1` + `R4` preload | Keeps `VDD_LED <= 4.35 V` even at dim LED brightness |
| 5 | **`330 Ω` Resistor (`0805`)** | `R3` LED data series | Buy 5 pcs |
| 70 | **`49E` / `OH49E` Linear Hall Sensor** | Bare `TO-92S` 3-pin | 64 used + 6 spare (bench-check `3.0–3.3 V` min `Vcc` + body height `~1.5 mm`) |
| 5 | **`CD74HC4067M`** | **`SOIC-24W`** (`1.27 mm`) | 4 used + 1 spare |
| 1 | **`ADS1115` 16-bit I2C ADC Module** | 10-pin (`0x48`) | **Flush male header ONLY on `J5`** (no female socket!) |
| 2–3 | **`TLV1117LV33DCYR` 3.3 V regulator** (`U1`) | `SOT-223` | Same pins as `AMS1117-3.3`, which also works. The TLV part still gives `3.3 V` from a `~4 V` input; the AMS part needs `~4.5 V` |
| 25 / 5 / 5 | **`100 nF (0805)`, `10 µF (1206)`, `4.7 kΩ (0805)`** | Ceramics & I2C pull-ups | With the `TLV1117LV33`, fit a second `10 µF` at `C2` (marked `22uF`). Buy `22 µF (1206)` only if you fit an `AMS1117-3.3` |
| 3 / 1 | **Right-Angle (`1×40`) + Straight (`1×40`) Male Headers** | `2.54 mm` pitch | Right-angle: 80 pins used, so 3 strips or one pack of 5; straight `1×10` for `J5` |
| 2× 40 | **`40 cm` F-F Dupont Ribbon Cables** | `80` wires total | Tile `0`/`2` require `25–30+ cm` reach (`20 cm` is too short!) |
| 1 | **`10 cm` L-Shaped USB-C M-F Extension** | Socket up to `14 mm` wide and `6 mm` high | Plugs into the ESP32 board's **`USB`** port (NOT `UART`). Its socket is glued between the two MDF blocks from `02` |
| 1 | **`5 V / 1 A+` USB-A Charger + USB-A to USB-C Cable** | `1 m` Data/Power cable | Use an A-to-C cable through the extension, not C-to-C. Its plug must be slimmer than `14 × 12 mm`, because it goes through the teak edge. Total draw (`~0.5–0.7 A`) exceeds old `500 mA` USB 2.0 laptop ports |
| 13 + 12 | **`M3 × 12 mm` Button-Head + `M3 × 6 mm` Screws** | + M3 washers | `M3×12`: `9` perimeter + `4` center top (only `3.4 mm` of room there, so button heads, no socket caps); `M3×6`: `4` Hub top + `4` Hub bottom + `4` center bottom |
| 9 | **`M3` Hex Nuts** | `5.5 mm` across flats | Sit in `03b`'s pockets. The nuts packed with the `M3×6` screws will do |
| 4 + 4 | **`M3 × 10 mm` Brass F-F + `M3 × 15 mm` Nylon F-F Standoffs** | Stack + `3 mm` MDF shims | Hub `10 mm F-F` (`7.4 < 10 mm`); Center `15 mm + 3 mm shim on top = 18.0 mm` |
| 4 | **Silicone/Rubber Bumper Feet (`>= 4 mm` tall)** | Self-adhesive pads | Clears the screw heads under the base |
| 50 | **`10 × 1.5 mm` N35 Disc Magnets** | `10.5 mm` ring ID | One pack of 50, 34 used (White North-down, Black South-down). `2 mm` thick ones fit the rings too |
| 1 set | **3.75" Staunton Pieces + Green Felt** | ~43 mm King base | Check the base sizes against the rings before cutting `05` |
| — | **Glue & Finish** | Fevicol SH, clear 5-min epoxy | Plus painter's tape, `320 grit` sandpaper and acetone for the teak strips. Walnut stain and matt PU only if you finish the teak yourself (section 5, step 1) |

---

## 4. ESP32-S3 Board ↔ `controller_hub` (`J6`) Wiring

*(On the WeAct board, `5V`, `GND` and `GPIO 4–10` are all along one long edge. Plug the USB-C extension into the native port marked **`USB`**, not `UART`, so `ARDUINO_USB_CDC_ON_BOOT=1` works cleanly. On any other board, check that `GPIO 4–10` are brought out and that its `5V` pin really carries about 5 V on USB power.)*

| Hub `J6` Pin | Signal | ESP32-S3 Board Pin |
|---|---|---|
| `J6.1` / `J6.2` | `+5V` / `GND` | **`5V`** / **`GND`** (3.3 V regulator `U1` + LilyPad via `D1` `1N4007` + `R4` `1 kΩ`) |
| `J6.3..6` | `S0..S3` | **`GPIO 4, 5, 6, 7`** |
| `J6.7..8` | `SDA`, `SCL` | **`GPIO 8, 9`** |
| `J6.9` | `LED_SIG` | **`GPIO 10`** *(via `R3 330 Ω` -> `J8.2`)* |

---

## 5. Desk Assembly Sequence (CRITICAL Order — Bench-Test Before Gluing Top!)

1. **Finish the Teak Parts First (`01` and `06`):**
   - **If the shop does it:** give it page 3 of [workshop_sheet.pdf](../hardware/cad/workshop_sheet.pdf), and approve a finished test piece before it starts on the real parts.
   - **If you do it yourself:** try every step on the test piece or an offcut first. A furniture polisher is often the easier way, because PU needs a spray gun and is sold in `1 litre` packs.
   - Sand `01` lightly by hand, along the grain, with `320 grit` only. The teak layer on plywood is very thin ([about 0.25–0.55 mm](https://www.duroply.in/teak-decorative-plywood/)).
   - Teak is oily, so use one maker's products from start to finish. With Asian Paints WoodTech ([stain sheet](https://www.asianpaints.com/content/dam/asian_paints/products/wf-pis/woodtech-wood-stains-interior-may-24.pdf), [PU sheet](https://www.asianpaints.com/content/dam/asian_paints/restricted/woodtech-pu-interior.pdf)) the order is: Epoxy Insulator to seal in the oil, walnut stain, PU sealer, then `2` coats of matt PU. An ordinary oil-based varnish [can stay sticky on bare teak](https://www.finewoodworking.com/project-guides/finishing/finishing-oily-woods) and needs a coat of dewaxed shellac under it.
   - Tape off the `32` light squares along the engraved lines. With the LED hole at the front, the front-left square (`a1`) is dark. Wipe on the stain with a nearly dry cloth in thin coats, and don't sand it.
   - Plug the LED hole with a toothpick, then spray the clear coats. A brush can drag the stain into the light squares.
   - Keep the glue areas bare: the outer `35 mm` on the back of `01`, and the inner faces and mitred ends of the strips. Give the rest of the back one clear coat too, because a thin sheet finished on one side only may bow.
2. **Glue Lower Enclosure Shell (`03c + 03b + 03a + 02 + 02b`, WITHOUT `01` Yet!):**
   - Measure the three `6 mm` sheets first: stacked, they should total `18 mm`. If they are thinner, sand the four round MDF shims from `02` by the same amount. If they are thicker, make up the difference with M3 washers (about `0.5 mm` each) on top of the shims.
   - From the bottom up, the walls go **`03c` (screw holes) -> `03b` (nut pockets) -> `03a` (tile ledge)**.
   - Fevicol-glue `03b` onto `03c`. While the glue is wet, drop the `9× M3` nuts into `03b`'s hex pockets with a little epoxy, so they rest on `03c`, and run an `M3 × 12 mm` screw up through `03c` into each one. The screws line the two sheets up and clamp them. Wax the threads first, and take the screws out once it has cured.
   - Glue on **`03a` -> `02` -> `02b`** and keep **`04` unglued**. Check that the USB-C slots in `03b` and `03c` line up on the right side (`y = 113..127 mm`).
   - When the glue is dry, sand the four sides until the sheets are level with each other, so the teak strips will sit flat. Do it now, before any electronics go in.
3. **Solder & Pre-Check PCBs (`4× tile_4x4` + `controller_hub` v1.2):**
   - On `tile_4x4`: solder `U17` + `C1..C4` on `B.Cu`, `90°` `1×8` male header on `J1` (same side), and lay the `49E` sensors flat on the top with the **printed side up** (`<= 2.5 mm` above PCB top — fits inside `3.4 mm` pocket headroom!). Trim the `J1` pins on the top and the `49E` leads underneath to `<= 1.0 mm`.
   - On `controller_hub` v1.2: solder `U1`, `C1..C3`, `R1..R4` (`R4 = 1 kΩ`), `D1` (`1N4007` **cathode stripe `K` at Pad 1**, pointing down toward `+` lower edge `(74, 26)`), and outward `90°` headers (or direct wires) on `J1..J4, J6..J8`.
   - `ADS1115` on `J5`: use a straight `1×10` header with the **short pins up through the module and the long pins down through the Hub**, then trim them under the Hub. `VDD` goes to the pad marked `1:3V3`. Fitted the other way round, the long pins would hit the tile above.
4. **Put a Magnet Under Every Piece (`05`):**
   - Color the edges of the MDF rings to match the pieces, then glue one ring under each piece. `34` of the `38` are used.
   - **White pieces get the North side down, Black pieces the South side down.** To find North, hold one side of a magnet against the printed face of a `49E` running on `3.3 V`. If the output voltage drops, that side is North. The magnets pull themselves into a stack that all faces the same way, so mark the top of each one as you take it off.
   - Put a drop of epoxy in the ring's hole and press the magnet in until it is level with the underside. Keep the pieces well apart while it sets, then cover the bottoms with felt.
5. **Load `04`, Close the Base, Then Plug Everything In From Above:**
   - On `04`: mount the Hub on **`10 mm F-F` brass standoffs** (`M3 × 6 mm` top/bottom; add a washer if a screw bottoms out), foam-tape the ESP32 board (`no headers`) at `X ≈ 395, Y ≈ 120` with both USB-C ports facing the right wall, and solder its wires to `J6`.
   - Bolt **`4× 15 mm F-F` nylon standoffs** to the `04` center holes with `M3 × 6 mm` screws from below, and glue a `3 mm` MDF shim **on top** of each (`15 + 3 = 18 mm`).
   - **Build the USB-C socket holder on `04`:** hold `04` in place under the frame and mark both sides of the USB-C slot on its right edge. Between the marks, epoxy one `24×12 mm` MDF block flat onto `04`, then the socket of the `10 cm` extension on top of it, then the second block. All three end level with the edge of `04`: anything sticking out would catch on the teak when the base comes off later. Keep glue out of the socket, and sand the blocks thinner if the three together are more than `12 mm` high.
   - Plug the L end of the extension into the ESP32 board's **`USB`** port.
   - Screw `04` to the frame with **`9× M3 × 12 mm` button-head screws** + washers. The socket holder slides up into the slot.
   - Glue the LilyPad WS2812 (`<= 21 mm`) into `02`'s front bay and run its wires down the `03a` notch to `J8` (`<= 4.35 V` via `D1+R4`).
   - Plug all four `40 cm` ribbons into Hub `J1..J4`.
6. **Lower All 4 Tiles from TOP (`R0C0` Back-Left Rule) + Bench Test:**
   - Hold each tile above its place, plug its ribbon into `J1` underneath, then lower it into the `5 mm` pocket. **You can't reach the plugs once a tile is down.**
   - **ALL 4 tiles have the `R0C0` silkscreen corner facing back-left toward `a8`**: `J1->a5-d8`, `J2->e5-h8`, `J3->a1-d4`, `J4->e1-h4`.
   - Fix the center 4 holes onto the `18 mm` standoffs with **`4× M3 × 12 mm` button-head screws** (`1.65 mm` heads sit `1.75 mm` clear below `01`!).
   - Lay `01` on top without glue, so the pieces stand at their real height. Flash `firmware/`, then switch on **with the board empty**: it takes its zero reading at every power-on.
   - Set up the pieces after that, and verify all 64 sensors + White (`North-down`, `whitePositiveDelta = false`) / Black magnet detection live! The USB serial output shows `board_ready` once all 32 pieces are seen on their starting squares. Then play moves until every middle square has been used; each move is printed too.
   - Keep pieces near the middle of their squares: one more than about `8 mm` off may not be seen. When castling, move the king first.
7. **Glue `01` Top Surface Once Everything Works:**
   - Pot a flush drop of clear epoxy in `01`'s `3.2 mm` pinhole, then wood-glue the finished teak top onto `02b` overnight, with the pinhole at the front and the edges level with the shell. Put weight **only on the outer rim**, because the middle is hollow over the tiles.
   - If you want to reach the sensors later, use double-sided tape instead of glue, and keep glue off the edges of `01` in the next step. The top can then be lifted out with a suction cup.
8. **Glue On the Teak Strips (`06`) Last:**
   - Try all four without glue first. The strip with the opening goes on the right, in front of the USB-C socket. If a corner doesn't close, trim the mitres.
   - Sand the inner faces, then wipe them with acetone a few minutes before gluing: [teak's oil can weaken the joint](https://woodweb.com/knowledge_base/Gluing_Teak.html). Keep the acetone off the finished faces.
   - Lay the board face down on a flat table covered with clean paper, and stand the strips on the table around it. Their top edges are then level with the playing surface, and any difference in height ends up underneath, where it doesn't show.
   - Keep the `5 mm` nearest the base free of glue. Otherwise the strips stick to `04` and the base won't come off.
   - Hold the strips with painter's tape or a strap until the glue is dry, then check that a cable goes in.
   - Stick **`>= 4 mm` tall rubber bumper feet** on the corners of `04`, clear of the screw heads.
   - To open the base later, undo the `9` perimeter and `4` center screws from below. `04` then comes down with the Hub, ESP32 board and USB-C socket on it, as far as the cables allow.
