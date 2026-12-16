# Blues boards: mechanical reference

Data: `blues-boards.json` (same folder). Units mm. Built from Blues datasheets, the `blues/note-hardware` KiCad files and STEP models.

## Conventions

- **Frame:** origin = PCB bottom-left corner seen from the top, component side up. x = `pcb[0]`, y = `pcb[1]`. Each board keeps its drawing frame (Notecarrier F is portrait, 50.8 x 103).
- **Edges:** `left` x = 0, `right` x = L, `front` y = 0, `back` y = W.
- **`connectors`** = wall openings only (the enclosure generator turns each into a side cutout). `offset` = centre along that edge (y for left/right, x for front/back). `w` = width along the edge, `h` = height. `z_center_above_pcb_top` and `z_range` are measured from the PCB top (negative = below it, so bottom-side parts are negative). `overhang` = how far the part sticks out past the edge (negative = set back inside).
- **`other_features`** = parts that need a lid or floor opening, or only clearance: buttons, LEDs, vertical Qwiic, SWD, SIM, M.2 slots. `access` = `top` (through the lid; map to a `cutouts` entry with face `top`, `u` = x, `v` = y), `bottom` (through the floor), `inside` (no opening). Position `x`, `y` = centre; size `w` (x) by `d` (y).
- **`edge_candidates`** (entries made by the `note-hardware` skill) = parts at an edge that are not cut automatically: switches, buttons, set-back connectors, nano-SIM sockets and unidentified parts. Check each datasheet; move side-actuated ones into `connectors`.
- **`kind`** on a connector (`usb-c`, `micro-usb`, `jst-ph`, `jst-sh`, `sim`, ...) tells the generator to size the opening for the cable plug (`usb_c_plug_opening`, `micro_usb_plug_opening`). Without it, the generator infers the kind from the name.
- `bbox_xy` = [x0, y0, x1, y1] of the part. `src` says where the numbers came from. `source` = URLs separated by ` ; `.
- **`holes`** = mounting holes only. Notecard/Starnote standoff positions are in `notecard_seat` / `starnote_seat` (`standoff`, `standoff_hole_d`); do not put pins there. Notecarrier F Feather holes are in `feather_holes`. Half-moon screw notches cut into a board edge (Notecard 30 x 35, Starnote u.FL) are in `screw_notch`.
- **`header_pins_below_bottom` / `header_pins_above_top`:** the STEP model shows fitted 2.54 mm male headers that reach this far. They are not in `max_component_height_*`. Allow for them if headers are fitted.
- **Bottom-side parts:** set the generator `standoff.height` above `max_component_height_bottom` (plus header pins if fitted).
- **Heights:** `max_component_height_top` includes a seated Notecard (or Starnote / Feather where the entry says so). Carrier-only height is in `notes`. Mating plugs, screws and pin headers are excluded (noted).
- **Seated Notecard (standard seat):** card bottom 2.61 above the carrier top, card top 3.57, tallest card part about 5.92. Notecarrier CX is taller (about 7.3, estimated). NOTE-NBGLW and NOTE-NBNAW parts reach 2.50 above the card (others 2.30-2.35), so those cards sit about 0.15 higher; the default 1 mm `top_gap` covers it. `notecard_seat` gives the M.2 centre, standoff and card footprint.
- **confidence** covers outline and holes. `datasheet` = a Blues datasheet sentence states the size and hole pattern; exact decimals come from KiCad/STEP and agree with the datasheet's rounding. `measured-from-drawing` = KiCad, STEP or a board file only. `estimated` = derived (stacks).
- Datasheet 'Center of Mounting Holes A x B' = edge to the furthest hole centre. Exception: Notecarrier B v1.0's '36mm x 36mm' is the centre-to-centre spacing (35.56).

## Boards

| id | board | PCB L x W x T | holes (d) | top / bottom | wall openings (edge@offset) | conf. | source |
|---|---|---|---|---|---|---|---|
| `notecarrier-f-v1.5` | Notecarrier F v1.5 (Feather socket) | 50.8 x 103 x 1.6 | (3.4,3.5), (47.4,3.5), (3.4,99.5), (47.4,99.5) d3.3 | 5.92 / 2.64 | USB-C front@14.9; Qwiic J7 front@26.7; Qwiic J8 front@36.4; JST PH J1 V+ back@13.4; JST PH J3 VBAT back@25.4; JST PH J2 VSOLAR back@37.4 | datasheet | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-f-v1-5/) |
| `notecarrier-f-v1.5+swan-v3.0` | Notecarrier F v1.5 with Swan v3.0 seated (stack) | 50.8 x 103 x 1.6 | (3.4,3.5), (47.4,3.5), (3.4,99.5), (47.4,99.5) d3.3 | 14.99 / 2.64 | USB-C front@14.9; Qwiic J7 front@26.7; Qwiic J8 front@36.4; JST PH J1 V+ back@13.4; JST PH J3 VBAT back@25.4; JST PH J2 VSOLAR back@37.4; Swan micro-USB right@20.4 | estimated | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-f-v1-5/) |
| `notecarrier-f-v1.5+cygnet-v1.2` | Notecarrier F v1.5 with Cygnet v1.2 seated (stack) | 50.8 x 103 x 1.6 | (3.4,3.5), (47.4,3.5), (3.4,99.5), (47.4,99.5) d3.3 | 15.28 / 2.64 | USB-C front@14.9; Qwiic J7 front@26.7; Qwiic J8 front@36.4; JST PH J1 V+ back@13.4; JST PH J3 VBAT back@25.4; JST PH J2 VSOLAR back@37.4; Cygnet USB-C right@20.42 | estimated | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-f-v1-5/) |
| `notecarrier-x-v1.2` | Notecarrier X v1.2 | 66.115 x 38.1 x 1.69 | (3.81,3.81), (62.305,3.81), (3.81,34.29), (62.305,34.29) d3.3 | 5.92 / 2.11 | USB-C left@12.55; Qwiic J1 left@26.54; JST PH J2 VBAT right@26.09; ESLOV P3 right@12.1 | datasheet | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-x-v1-2/) |
| `notecarrier-xm-v1.2` | Notecarrier XM v1.2 | 57.115 x 38.1 x 1.69 | (3.81,3.81), (53.305,3.81), (3.81,34.29), (53.305,34.29) d3.3 | 5.92 / 0 | USB-C left@12.55 | datasheet | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-xm-v1-2/) |
| `notecarrier-xp-v3.1` | Notecarrier XP v3.1 | 65.115 x 38.1 x 1.69 | (3.81,3.81), (61.305,3.81), (3.81,34.29), (61.305,34.29) d3.3 | 5.83 / 2.11 | USB-C left@12.55 | datasheet | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-xp-v3-1/) |
| `notecarrier-xs-v1.2` | Notecarrier XS v1.2 (Notecard + Starnote slots) | 66.115 x 71.45 x 1.69 | (3.81,3.81), (62.305,3.81), (3.81,34.29), (62.305,34.29), (3.81,67.64), (62.305,67.64) d3.3 | 6.53 / 2.11 | USB-C left@12.55; Qwiic J2 left@26.54; JST PH J3 VBAT right@26.09; ESLOV P3 right@12.1 | datasheet | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-xs-v1-2/) |
| `notecarrier-xi-v1.4` | Notecarrier XI v1.4 (Notecard + Starnote for Iridium) | 74.115 x 95.45 x 1.576 | (3.81,3.81), (70.305,3.81), (3.81,34.29), (3.81,91.64), (70.305,91.64) d3.3 | 7.17 / 3.32 | USB-C left@12.55; Qwiic J2 left@26.54; JST PH J3 VBAT left@44.05; USB-C P5 Starnote USB back@44.5 | datasheet | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-xi-v1-4/) |
| `notecarrier-cx-v1.7` | Notecarrier CX v1.7 (STM32 host + Notecard) | 76.2 x 38.1 x 1.575 | (3.81,3.81), (72.39,3.81), (3.81,34.29), (72.39,34.29) d3.3 | 7.31 / 0 | USB-C P3 left@12.55; USB routing slide switch S1 left@21.33; JST PH P5 VBAT right@26.84 | datasheet | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-cx-v1-7/) |
| `notecarrier-a-v2.3` | Notecarrier A v2.3 (onboard antennas) | 75 x 68 x 1.58 | (4.5,4.5), (70.5,4.5), (4.5,63.5), (70.5,63.5) d3.3 | 8.63 / 1.71 | USB-C J11 left@13.76 | datasheet | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-a-v2-3/) |
| `notecarrier-b-v1.0` | Notecarrier B v1.0 (repo hardware v1.6) | 45.62 x 45.62 x 1.55 | (5.03,5.03), (40.59,5.03), (5.03,40.59), (40.59,40.59) d3.3 | 5.92 / 2.65 | Micro-USB right@31.96 | measured-from-drawing | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-b-v1-0/) |
| `notecarrier-r-v1.0` | Notecarrier R v1.0 (Arduino MKR / Portenta) | 58.12 x 38.1 x 1.55 | (3.81,3.81), (54.31,3.81), (3.81,34.29), (54.31,34.29) d3.3 | 5.92 / 2.95 | Micro-USB left@12.59; ESLOV left@25.23 | datasheet | [link](https://dev.blues.io/datasheets/notecarrier-datasheet/notecarrier-r-v1-0/) |
| `notecard-30x42` | Notecard, 30 x 42 (Cell+WiFi: NOTE-MBGLW / WBGLWT / NBGLW etc.), M.2 Key E | 30 x 42 x 0.96 | (15,35.175) d3.5 | 2.35 / 2.113 | none | measured-from-drawing | [link](https://dev.blues.io/datasheets/notecard-datasheet/note-mbglw/) |
| `notecard-30x35` | Notecard, 30 x 35 (Cellular only: NOTE-MBGLN / MBNAN / NBGL / WBEX etc.), M.2 Key E | 30 x 35 x 0.8 | none | 2.35 / 2.113 | none | measured-from-drawing | [link](https://github.com/blues/hardware-design-guide) |
| `starnote-skylo-ufl` | Starnote for Skylo, u.FL variant (30 x 42), M.2 | 30 x 42 x 0.774 | (15,11.301) d3.5 | 2.96 / 2.3 | 6-pin JST SH right@10.2 | measured-from-drawing | [link](https://dev.blues.io/datasheets/starnote-datasheet/starnote-for-skylo/) |
| `starnote-skylo-ignion` | Starnote for Skylo, Ignion onboard-antenna variant (30 x 60), M.2 | 30 x 60 x 0.774 | (15,11.301), (15,42) d3.5 | 2.96 / 2.3 | 6-pin JST SH right@10.2 | measured-from-drawing | [link](https://dev.blues.io/datasheets/starnote-datasheet/starnote-for-skylo/) |
| `swan-v3.0` | Swan v3.0 (Feather-format STM32L4R5) | 50.8 x 22.86 x 1.592 | none | 5.97 / 0 | Micro-USB left@11.43; JST PH battery back@10.53 | measured-from-drawing | [link](https://dev.blues.io/datasheets/swan-datasheet/swan-v3-0/) |
| `cygnet-v1.2` | Cygnet v1.2 (Feather-format STM32L433) | 50.8 x 22.86 x 1.72 | none | 6.13 / ? | USB-C J1 left@11.41; JST PH battery J6 back@11.13 | measured-from-drawing | [link](https://dev.blues.io/datasheets/cygnet-datasheet/cygnet-v1-2/) |
| `scoop-v1.0` | Scoop v1.0 (lithium-ion capacitor power board) | 59.69 x 20.32 x 1.589 | (11.43,10.16), (57.29,2.4), (57.29,17.92) d2.4 | 13.66 / 1.15 | JST PH J1 CHG input left@5.08; JST PH J2 OUT left@15.24 | measured-from-drawing | [link](https://dev.blues.io/datasheets/scoop-datasheet/) |
| `adafruit-feather-generic` | Generic Adafruit Feather footprint (2.0 x 0.9 in) | 50.8 x 22.86 x ? | (2.54,2.54), (48.26,2.54), (2.54,20.32), (48.26,20.32) d2.5/2.54 | ? / ? | Micro-USB left@11.43 | measured-from-drawing | [link](https://learn.adafruit.com/adafruit-feather/feather-specification) |
| `notecarrier-pi-v2.0` | Notecarrier Pi v2.0 (Raspberry Pi HAT) | 65 x 56.5 x 1.58 | (3.5,3.5), (61.5,3.5), (3.5,52.5), (61.5,52.5) d2.7 | 8.47 / 8.51 | NanoSIM J2 front@35.47 (bottom side); Micro-USB J4 left@12.2 (bottom side) | measured-from-drawing (note-hardware skill: KiCad + STEP) | [link](https://github.com/blues/note-hardware/tree/master/Notecarrier-Pi/v2.0) |
| `sparkfun-qwiic-1x1` | SparkFun Qwiic 1 x 1 in breakout (example layout) | 25.4 x 25.4 x ? | (2.54,2.54), (22.86,2.54), (2.54,22.86), (22.86,22.86) d3.302 | ? / ? | Qwiic J1 left@12.7; Qwiic J2 right@12.7 | measured-from-drawing | [link](https://docs.sparkfun.com/SparkFun_Qwiic_Hall_Effect_Sensor_TMAG5273/hardware_overview) |

Notecarrier F stacks: the Feather holes (2.54 at x 2.54 / 48.26, y 11.11 / 28.96) are in `feather_holes`. Generic Feather and SparkFun entries have a null `pcb` thickness and the generator needs a number: measure it and override, e.g. `"board": {"id": "adafruit-feather-generic", "pcb": [50.8, 22.86, <measured T>]}`. All 21 ids build with default params (the two generic ones with a thickness override).

## STEP files in `step/`

`step/` is not in git (48 MB). To get a model, fetch it from blues/note-hardware with the `note-hardware` skill (`nh.py find`, then `nh.py fetch`) and copy it here under the name in the table below.

To use one as `board.step`, give a `step_transform`. Without one, the generator aligns the model's whole bounding box to the PCB origin, and parts that overhang the PCB (USB-C, header pins, bottom parts) shift the board. Each model below has its PCB top at z = 0. Use `"step_transform": {"translate": [dx, dy], "pcb_bottom_z": -T}`: the generator then puts the model's PCB bottom 0.02 mm above the standoff tops, for any `floor` and `standoff.height` (without the 0.02 the fit check reports a face contact). An entry's `step_transform_default` is used when the design gives none. The old fixed form `{"translate": [dx, dy, Z]}` still works, but only for the floor and standoff it was computed for.

| file | MB | board | dx | dy | T (PCB in the model) |
|---|---|---|---|---|---|
| `notecarrier-f-v1.5.step` | 9.9 | Notecarrier F v1.5 (no Notecard in model) | 6.35 | 10.24 | 1.61 |
| `notecarrier-cx-v1.7.step` | 11.2 | Notecarrier CX v1.7 (no Notecard in model) | 0 | 0 | 1.576 |
| `swan-v3.0-feather.stp` | 13.0 | Swan v3.0 with male headers | 50.8 | 0 | 1.592 |
| `notecard-30x42-wbglwt-v2.6.step` | 4.1 | Notecard 30 x 42 (Cell+WiFi) | 0 | 3 | 0.96 |
| `notecard-30x35-mbgln-v3.2.step` | 8.1 | Notecard 30 x 35 (Cellular) | 0 | 3.275 | 0.8 |
| `scoop-v1.0.step` | 3.5 | Scoop v1.0 (headers fitted in the model) | 0 | 0 | 1.619 |
| `notecarrier-f-mounting-bracket-bim2005.step` | 0.6 | Blues bracket that holds a Notecarrier F in a BIM2005 enclosure (not a board) | | | |

Too large to copy (links): [Notecarrier X 50 MB](https://github.com/blues/note-hardware/blob/master/Notecarrier-X/v1.2/Notecarrier-X.step), [XM 41 MB](https://github.com/blues/note-hardware/blob/master/Notecarrier-XM/v1.2/Notecarrier-XM.step), [XP 77 MB](https://github.com/blues/note-hardware/blob/master/Notecarrier-XP/v3.1/Notecarrier-XP.step), [XS 81 MB](https://github.com/blues/note-hardware/blob/master/Notecarrier-XS/v1.2/Notecarrier-XS.step), [XI 131 MB, 20 MB zip](https://github.com/blues/note-hardware/blob/master/Notecarrier-XI/v1.4/PCB%20%2B%203D%20%2B%202D/3D/STEP_3D.zip), [A v2.3 16 MB](https://github.com/blues/note-hardware/blob/master/Notecarrier-A/v2.3/3D/20210324_notecarrier-m2-al_v20.stp), [R v1.0 13 MB](https://github.com/blues/note-hardware/blob/master/_Legacy%20Hardware/Notecarrier-R/v1.0/PCB%20%2B%203D%20%2B%202D/3D/20231252_notecarrier-m2-r_v1.stp), [B v1.6 15 MB](https://github.com/blues/note-hardware/blob/master/_Legacy%20Hardware/Notecarrier-B/v1.6/Notecarrier-B%203D%20model%20v1.6.stp), [Notecard MBGLW 7 MB](https://github.com/blues/note-hardware/blob/master/Notecard/NOTE-MBGLW%203D%20model%20v3.2.step), [Starnote u.FL 11 MB](https://github.com/blues/note-hardware/blob/master/Starnote/Starnote%20for%20Skylo/v1.3/Starnote%20uFL.stp), [Starnote Ignion 12 MB](https://github.com/blues/note-hardware/blob/master/Starnote/Starnote%20for%20Skylo/v1.3/Starnote%20Antenna.stp). No STEP exists for Cygnet.

## Gaps

Every `null` in the JSON, by board:

- `notecarrier-f-v1.5`: Nano-SIM socket J5 (SF72S006, bottom): h, z_range
- `notecarrier-f-v1.5+swan-v3.0`: Nano-SIM socket J5 (SF72S006, bottom): h, z_range
- `notecarrier-f-v1.5+cygnet-v1.2`: Nano-SIM socket J5 (SF72S006, bottom): h, z_range; Cygnet LED LD1 (red, LED_BUILTIN): d, h, z_range; Cygnet LED LD2 (yellow, charge): d, h, z_range
- `notecarrier-x-v1.2`: Nano-SIM socket J4 (SF72S006, bottom side): h, z_range; Charge LED LD1 (SML-P12WTT86R): w, h, z_range
- `notecarrier-xp-v3.1`: Nano-SIM slot (required primary SIM): access, x, y, w, d, h, z_range, bbox_xy
- `notecarrier-xs-v1.2`: Nano-SIM socket J5 (SF72S006, bottom side): h, z_range; Charge LED LD1 (SML-P12WTT86R): w, h, z_range; Starnote reset button SW1 (EVP-BB2A9B000): h, z_range
- `notecarrier-xi-v1.4`: Nano-SIM socket J5 (SF72S006, bottom side): h, z_range; Starnote reset SW1 (EVP-BB2A9B000): h, z_range; Starnote boot SW2 (EVP-BB2A9B000): h, z_range; Carrier u.FL J7 (LTE, onboard antenna path): h, z_range
- `notecarrier-cx-v1.7`: Nano-SIM socket J4 (SF72S006, TOP side): h, z_range
- `notecarrier-a-v2.3`: Nano-SIM socket J5 (SF72S006, top): h, z_range
- `starnote-skylo-ufl`: u.FL SAT + GPS (cables leave past the far edge): h, z_range
- `cygnet-v1.2`: board: max_component_height_bottom; LED_BUILTIN LD1 (red): d, h, z_range; Charge LED LD2 (yellow): d, h, z_range
- `adafruit-feather-generic`: board: pcb[2], max_component_height_top, max_component_height_bottom; Micro-USB (centre left): z_center_above_pcb_top, w, h, overhang, z_range, bbox_xy; JST PH battery (0.425 in from the left edge): w, d, h, z_range; 16-pin header row: d, h, z_range; 12-pin header row: d, h, z_range
- `sparkfun-qwiic-1x1`: board: pcb[2], max_component_height_top, max_component_height_bottom; Qwiic J1 (JST SH 4-pin, right angle): z_center_above_pcb_top, w, h, overhang, z_range, bbox_xy; Qwiic J2 (JST SH 4-pin, right angle): z_center_above_pcb_top, w, h, overhang, z_range, bbox_xy

Other open points:

- Nano-SIM card insertion direction is not checked on any carrier (socket extents only, from KiCad).
- Notecard u.FL labels (MAIN / GPS / WiFi) are not in the STEP models; check the silkscreen.
- Swan v3.0 button and LED roles are not stated; positions match Cygnet's BOOT0 / NRST / USER_BTN layout.
- Feather stacks on the Notecarrier F assume the male-header plastic (2.34, Swan STEP) seats on the socket top (5.09). Measure the real stack.
- Notecarrier CX seated-Notecard height (7.31) assumes the card rests on the 4 mm standoff top; the STEP has no Notecard.
- Notecarrier A v2.3 top-entry JST height 8.63 comes from an FAE face model and may include mating plugs (same part: 6.75 in the XI STEP).
- Scoop: STEP stack (15.25 overall) is deeper than the datasheet's 14.16; design for the larger.
- Notecarrier XP: Nano-SIM position unknown (no KiCad file; not in the STEP).
- Function of the bottom slide switch on Notecarrier B v1.6 and the DIP switch on Notecarrier R is not checked.
- Generic Feather and SparkFun 1x1: PCB thickness and part heights vary by board; SparkFun has no official hole standard.
- Notecarrier A v2.3 holes come from the fab drill file; its connector positions come from a KiCad port marked incomplete.
- Notecard, Starnote, Scoop and Notecarrier B v1.0 hole positions come from drawings/STEP/KiCad only (confidence measured-from-drawing).
- Notecarrier F: the datasheet gives the Feather holes as '11mm x 49mm and 29mm x 49mm'; KiCad gives x 48.26 (2.54 from the edge), not 49.
- Cygnet: no STEP exists. All its heights are borrowed from the same part numbers in other Blues STEP files.
- Starnote for Skylo u.FL: the datasheet says 'a single mounting hole', but the STEP has a hole at (15, 11.3) and a half-moon notch at (15, 42.0). The notch is in `screw_notch`; the hole is in `holes`.
- Notecarrier B v1.0: a 30 x 42 Notecard (card x 5.57-47.57) sticks out 1.95 past the right PCB edge, above the micro-USB side. A 30 x 35 Notecard ends at x 40.57. The generator only sees the PCB outline: add that space (wider `clearance`, or a larger `pcb` x) when a 30 x 42 card is seated.
- Not covered: Notecarrier B v2.1 / v3.1, Starnote for Iridium as a standalone board, Mojo.
