# chess_rig

A wooden chessboard that records the game by itself. Each piece has a magnet under it and each square has a magnetic sensor. An ESP32 works out which move was played and sends it over USB and Bluetooth. The board has no screen and no buttons, only one small status light at the front edge.

![The finished board with its pieces](docs/images/board.png)

**Status, December 2026:** the design is complete and checked on the computer. No board has been built yet, and some points are [still open](#open-points). The images on this page are renders, not photos.

**Contents:** [Specifications](#specifications) · [How it works](#how-it-works) · [Repository layout](#repository-layout) · [Building](#building) · [Reviewing](#reviewing) · [Messages, commands and light](#messages-commands-and-light) · [Known limits](#known-limits) · [Changing the design](#changing-the-design) · [License](#license)

## Specifications

| Item | Value |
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
6. The last move stays open until the other side moves. If a slid piece stops on the way and then goes on, or the king follows the rook in castling, the move is corrected. If the piece is put back, the move is taken out again.

![The layers of the board](docs/images/layers.png)

## Repository layout

| Path | Contents |
|---|---|
| [docs/BOM_and_Assembly.md](docs/BOM_and_Assembly.md) | Build guide: parts, wood, wiring and assembly, step by step |
| [docs/Complete_Order_Checklist.md](docs/Complete_Order_Checklist.md) | Order checklist |
| [products.txt](products.txt) | Shop links with backups (shops in India) |
| [hardware/cad/](hardware/cad) | Nine cutting files (DXF, in mm) and the [workshop sheet](hardware/cad/workshop_sheet.pdf) for the wood shop |
| [hardware/cad/3d/](hardware/cad/3d) | 3D models |
| [hardware/kicad/](hardware/kicad) | The two circuit boards: KiCad 10 projects, circuit diagrams and factory files |
| [firmware/](firmware) | ESP32 firmware (PlatformIO) |
| [scripts/](scripts) | Python scripts that generate the circuit boards, cutting files and 3D models |
| [tests/](tests) | Automatic checks of these files |

## Building

The full procedure is in the [build guide](docs/BOM_and_Assembly.md). In outline:

1. **Circuit boards:** [tile_4x4_gerbers.zip](hardware/kicad/tile_4x4/tile_4x4_gerbers.zip) (4 needed) and [controller_hub_gerbers.zip](hardware/kicad/controller_hub/controller_hub_gerbers.zip) (1 needed). Both are 2-layer, 1.6 mm, 1 oz copper.
2. **Parts:** listed in the [order checklist](docs/Complete_Order_Checklist.md), with shop links in [products.txt](products.txt). The smallest parts to solder are `0805` surface-mount.
3. **Wood:** cut by a laser cutting shop from the nine DXF files and the workshop sheet. The drawings depend on the real thickness of the sheets and on the bases of the chess pieces, so both are measured before cutting ([section 2 of the guide](docs/BOM_and_Assembly.md#2-cutting-the-wood-arc-india-bangalore)).
4. **Assembly:** in the order given in [section 5 of the guide](docs/BOM_and_Assembly.md#5-desk-assembly-sequence-critical-order--bench-test-before-gluing-top). The order matters, because some plugs are out of reach later.
5. **Firmware:** built and loaded with [PlatformIO](https://platformio.org/):

   ```
   pio run -d firmware -t upload
   pio device monitor -b 115200
   ```

6. **Bench test:** done before the top is glued on. The board takes its zero reading at power-on, so it has to be empty at that moment. The message `board_ready` appears once all 32 pieces stand on their starting squares.

Connectors on the controller board (the ESP32 pins are in the [wiring table](docs/BOM_and_Assembly.md#4-esp32-s3-board--controller_hub-j6-wiring)):

![Connectors of the controller board](docs/images/controller_board.png)

## Reviewing

| Topic | Files |
|---|---|
| Circuit diagrams | PDF: [sensor board](hardware/kicad/tile_4x4/tile_4x4_schematic.pdf), [controller board](hardware/kicad/controller_hub/controller_hub_schematic.pdf) |
| Board layout | KiCad 10 projects in [hardware/kicad/](hardware/kicad) |
| KiCad's check reports | `erc.rpt` and `drc.rpt` next to each board |
| Wooden parts | [workshop sheet](hardware/cad/workshop_sheet.pdf), [3D model of the case](hardware/cad/3d/chessboard_enclosure_wood.stl) |
| Reading the sensors | [board_scanner.h](firmware/src/board_scanner.h) |
| Finding the move | [chess_engine.cpp](firmware/src/chess_engine.cpp) |

Running the checks:

```
pip install pytest ezdxf
python -m pytest tests

g++ -std=c++17 firmware/test/test_chess_engine.cpp firmware/src/chess_engine.cpp -o engine_test
./engine_test
```

`pytest` covers the factory files, the cutting files, the links in these pages and the sensor numbering. With KiCad 10 installed, it also runs KiCad's own checks. `engine_test` covers the chess rules.

### Results so far

- KiCad reports no errors and no missing connections on either board. Most of its warnings are about names: the diagram says `/S0` where the board says `S0`.
- All parts fit in the case in the 3D model.
- The rules engine agreed with [python-chess](https://python-chess.readthedocs.io/) in 400 random games: 2.17 million legal moves and every checkmate and draw.
- The firmware compiles. On a PC, it also played through a simulated board: setting up, slid pieces, both ways of castling, en passant, illegal moves and the end of a game.

### Open points

These are estimates that only a real board can confirm. Comments are welcome as [issues](https://github.com/sm1899/chess_rig/issues).

1. **Sensor signal.** A centred piece should give 1,900 to 2,800 counts against a threshold of 500. That is a calculation, not a measurement.
2. **Noise.** The sensor voltages run through up to 40 cm of plain ribbon cable, and the firmware waits only 25 µs after each switch.
3. **Stiffness of the top.** It is 4 mm thick over a 433 mm opening, with only 1 to 2 mm of air above the parts below. A hard push in the middle might touch them.
4. **USB-C socket.** Its size was judged from photos, and its holder has little room to spare.
5. **Wood thickness.** Real sheets often differ from their label, and the teak edges must match the whole stack.

## Messages, commands and light

Every message is one line of JSON, sent over USB serial (115200 baud) and Bluetooth LE (name `chess_rig`, Nordic UART service, send only). The longer messages do not fit in a default Bluetooth packet, so a client has to request a larger MTU (100 bytes is enough). There is no phone app yet.

| Message | Meaning |
|---|---|
| `{"event":"ready","mode":"purist_devkitc1"}` | zero reading done, pieces can be set up |
| `{"event":"board_ready"}` | all 32 pieces are on their starting squares |
| `{"move":"e4","from":"e2","to":"e4"}` | a move was played |
| `{"undo":"Be2"}` | the last move no longer counts, because the piece went on or was put back |
| `{"illegal":"Illegal move at e5"}` | no legal move fits what the sensors see |
| `{"event":"can_claim_draw","reason":"threefold repetition"}` | a player may claim a draw, also with `50-move rule` |
| `{"event":"game_over","result":"0-1","reason":"checkmate"}` | the game has ended, sent 3 seconds after the last move |
| `{"event":"new_game"}` | the pieces are back on their starting squares |
| `{"err":"ADS1115 not found at 0x48"}` | converter not found (USB only) |

Reasons for `game_over`: `checkmate`, `stalemate`, `insufficient material`, `fivefold repetition` and `75-move rule`.

| Command (USB only) | Effect |
|---|---|
| `CAL` | takes the zero reading again, with the board empty |
| `RESET` | starts a new game |
| `POLARITY_OFF` / `POLARITY_ON` | ignores the colour of the pieces / uses it again |

| Light | Meaning |
|---|---|
| breathing amber | zero reading in progress, the board has to stay empty |
| warm / cool white | White / Black to move |
| dim | a piece is in the air, or a move is half done |
| short green flash | move recorded |
| slow red pulse | no legal move fits the position |
| two colours in turn | game over |
| fast red blink | converter not found |

## Known limits

- A promotion is recorded as a queen. Choosing another piece is planned for the app.
- The game is not saved when the power goes off.
- A sensor reaches about 8 mm from the centre of its square (calculated). A pawn right at the edge of its square may not be seen.

## Changing the design

- **Wood:** the sizes are at the top of [generate_cad.py](scripts/generate_cad.py). The three scripts listed in [section 2 of the guide](docs/BOM_and_Assembly.md#2-cutting-the-wood-arc-india-bangalore) then rebuild the cutting files, the workshop sheet and the 3D model.
- **Circuit boards:** editable in KiCad 10, or through [generate_pcbs.py](scripts/generate_pcbs.py), which overwrites the KiCad files. After a change, the copper areas have to be refilled, KiCad's checks run and the factory files exported again.

## License

[MIT](LICENSE)
