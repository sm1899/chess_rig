# chess_rig

A wooden chessboard that follows the game by itself. Every piece has a magnet under it and every square has a magnetic sensor. An ESP32 works out which move was played and sends it over USB and Bluetooth. There is no screen and there are no buttons, only one small light at the front edge.

![The finished board with its pieces](docs/images/board.png)

> **Status, December 2026: designed and checked on the computer, not built yet.** The pictures are drawings, not photos. Please read [what is not proven yet](#what-is-not-proven-yet) before you spend money on parts.

| I want to… | Go to |
|---|---|
| understand it | [How it works](#how-it-works) |
| build one | [Build it](#build-it) |
| check the design | [Review it](#review-it) |
| read the moves in my own program | [What the board sends](#what-the-board-sends) |

## At a glance

| | |
|---|---|
| Size | 510 × 510 × 30 mm, squares of 54 mm |
| Wood | teak-faced plywood top, solid teak edges, plywood and MDF inside |
| Sensors | 64 `49E` Hall sensors on four identical 216 × 216 mm circuit boards |
| Electronics | WeAct `ESP32S3-B` (N16R8), one `ADS1115` converter, four `CD74HC4067` switches, one 90 × 65 mm controller board |
| Power | 5 V over USB-C, about 0.5 to 0.7 A |
| Pieces | 3.75" Staunton set, one 10 mm magnet glued under each piece |

## How it works

1. White's magnets point one way and Black's the other. A sensor's voltage drops for a white piece and rises for a black one, so the board knows the **colour** on each square, but not which piece it is.
2. Each sensor board has a switch chip that connects its 16 sensors to the converter one after another.
3. The ESP32 reads all 64 squares. A change counts once it has stayed the same for about half a second.
4. The firmware knows the position before the move, so it looks for the one legal move that explains the change. Castling, en passant and promotion are included.
5. It sends the move and flashes the light green. If no legal move fits, the light pulses red.

![The layers of the board](docs/images/layers.png)

## What is in this repo

| Where | What |
|---|---|
| [docs/BOM_and_Assembly.md](docs/BOM_and_Assembly.md) | **The build guide:** parts, wood, wiring and assembly, step by step |
| [docs/Complete_Order_Checklist.md](docs/Complete_Order_Checklist.md) | Everything to order, as a tick list |
| [products.txt](products.txt) | Shop links with backups (shops in India) |
| [hardware/cad/](hardware/cad) | 9 cutting files (DXF, in mm) and the [workshop sheet](hardware/cad/workshop_sheet.pdf) for the wood shop |
| [hardware/cad/3d/](hardware/cad/3d) | 3D models |
| [hardware/kicad/](hardware/kicad) | The two circuit boards: KiCad 10 projects, circuit diagrams and factory files |
| [firmware/](firmware) | ESP32 program (PlatformIO) |
| [scripts/](scripts) | Python scripts that draw the circuit boards, cutting files and 3D models |
| [tests/](tests) | Automatic checks of these files |

## Build it

You need to be able to solder small surface-mount parts (the smallest are `0805`) and to glue wood carefully. A wood shop cuts the sheets.

1. **Read the [build guide](docs/BOM_and_Assembly.md) once from start to end.** The order of the steps matters: some plugs can't be reached later.
2. **Order the circuit boards.** Upload [tile_4x4_gerbers.zip](hardware/kicad/tile_4x4/tile_4x4_gerbers.zip) (4 needed, order 5) and [controller_hub_gerbers.zip](hardware/kicad/controller_hub/controller_hub_gerbers.zip) (1 needed). Both are 2 layers, 1.6 mm, 1 oz copper.
3. **Order the parts** with the [checklist](docs/Complete_Order_Checklist.md) and [products.txt](products.txt).
4. **Get the wood cut.** Measure the real sheets and the bases of your chess pieces first. [The guide](docs/BOM_and_Assembly.md#2-cutting-the-wood-arc-india-bangalore) shows how to change the drawings if they differ.
5. **Check the parts** against the [bench list](docs/Complete_Order_Checklist.md#6-mandatory-bench-pre-checks--build-order), then solder and [assemble](docs/BOM_and_Assembly.md#5-desk-assembly-sequence-critical-order--bench-test-before-gluing-top).
6. **Load the firmware** with [PlatformIO](https://platformio.org/install/cli):

   ```
   pio run -d firmware -t upload
   pio device monitor -b 115200
   ```

7. **Test before you glue the top on.** Switch on with the board empty, because it takes its zero reading then. Set up the pieces, wait for `board_ready`, and play until every square has been used.

This is what plugs in where on the controller board. The [wiring table](docs/BOM_and_Assembly.md#4-esp32-s3-board--controller_hub-j6-wiring) has the ESP32 pins.

![Connectors of the controller board](docs/images/controller_board.png)

## Review it

| To check | Open |
|---|---|
| Circuit diagrams | PDF: [sensor board](hardware/kicad/tile_4x4/tile_4x4_schematic.pdf), [controller board](hardware/kicad/controller_hub/controller_hub_schematic.pdf) |
| Board layout | the projects in [hardware/kicad/](hardware/kicad), with KiCad 10 |
| KiCad's own check reports | `erc.rpt` and `drc.rpt` next to each board |
| Wooden parts | [workshop sheet](hardware/cad/workshop_sheet.pdf), [3D model of the case](hardware/cad/3d/chessboard_enclosure_wood.stl) |
| Reading the sensors | [board_scanner.h](firmware/src/board_scanner.h) |
| Finding the move | [chess_engine.cpp](firmware/src/chess_engine.cpp) |

Run the checks yourself:

```
pip install pytest ezdxf
python -m pytest tests

g++ -std=c++17 firmware/test/test_chess_engine.cpp firmware/src/chess_engine.cpp -o engine_test
./engine_test
```

The first one checks the factory files, the cutting files, the links in these pages and the sensor numbering. If KiCad 10 is installed, it also runs KiCad's checks live. The second one tests the chess rules.

**Checked so far**

- KiCad finds no errors and no missing connections on either board. Most of its warnings are about names: the diagram says `/S0` where the board says `S0`.
- All parts fit in the case in the 3D model.
- The rules engine agreed with [python-chess](https://python-chess.readthedocs.io/) on all 144,005 legal moves in 19 random games.
- The firmware compiles.

### What is not proven yet

A second opinion on these points is very welcome. Please [open an issue](https://github.com/sm1899/chess_rig/issues).

1. **Sensor signal.** A centred piece should give 1,900 to 2,800 counts against a threshold of 500. That is a calculation, not a measurement.
2. **Noise.** The sensor voltages run through up to 40 cm of plain ribbon cable, and the firmware waits only 25 µs after each switch.
3. **Stiffness of the top.** It is 4 mm thick over a 433 mm opening, with only 1 to 2 mm of air above the parts below. A hard push in the middle might touch them.
4. **USB-C socket.** Its size was judged from photos, and its holder has little room to spare.
5. **Wood thickness.** Real sheets often differ from their label, and the teak edges must match the whole stack.

## What the board sends

Every message is one line of JSON. It goes out over USB serial (115200 baud) and Bluetooth LE (name `chess_rig`, Nordic UART service, send only). There is no phone app yet.

| Message | Meaning |
|---|---|
| `{"event":"ready","mode":"purist_devkitc1"}` | zero reading done, set up the pieces |
| `{"event":"board_ready"}` | all 32 pieces are on their starting squares |
| `{"move":"e4","from":"e2","to":"e4"}` | a move was played |
| `{"illegal":"Illegal move at e5"}` | no legal move fits what the sensors see |
| `{"event":"new_game"}` | the pieces are back on their starting squares |
| `{"err":"ADS1115 not found at 0x48"}` | converter not found (USB only) |

Commands, over USB only: `CAL` takes the zero reading again (board empty), `RESET` starts a new game, `POLARITY_OFF` ignores the piece colours and `POLARITY_ON` uses them again.

| Light | Meaning |
|---|---|
| breathing amber | taking the zero reading, keep the board empty |
| warm / cool white | White / Black to move |
| dim | a piece is in the air |
| short green flash | move recorded |
| slow red pulse | position doesn't fit, put the piece right |
| two colours in turn | game over |
| fast red blink | converter not found |

## Known limits

- A promotion is always recorded as a queen.
- When castling, move the king first. Rook first is read as a rook move.
- If you slide a piece and stop on the way for about half a second, that square may be recorded as the move.
- Draws by repetition, the 50-move rule and too few pieces are not detected.
- The game is not saved when the power goes off.
- A piece more than about 8 mm off the centre of its square may not be seen.

## Change the design

- **Wood:** edit the sizes at the top of [generate_cad.py](scripts/generate_cad.py), then run the three scripts listed in [section 2 of the guide](docs/BOM_and_Assembly.md#2-cutting-the-wood-arc-india-bangalore).
- **Circuit boards:** edit them in KiCad 10, or change [generate_pcbs.py](scripts/generate_pcbs.py) and run it, which overwrites the KiCad files. Afterwards fill the copper areas (`B`), run KiCad's checks and export the factory files again.
