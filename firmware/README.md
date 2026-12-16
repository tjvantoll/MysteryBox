# Letter Know firmware

Zephyr firmware for Letter Know, running on the STM32L433 host of a
**Notecarrier CX** (Zephyr board `cygnet`) with a Notecard Cell+WiFi.

## Hardware

Everything is on the Notecarrier CX's Qwiic connector, which shares I2C1 with
the Notecard. The addresses below were confirmed with a bus scan.

| Part | I2C address | Zephyr driver |
| --- | --- | --- |
| Notecard | `0x17` | note-zephyr (`blues,notecard`) |
| Adafruit LIS3DH accelerometer | `0x18` | `st,lis3dh` / `st,lis2dh` |
| Adafruit VL53L1X time-of-flight | `0x29` | `st,vl53l1x` |
| Adafruit 1.3" 128x64 OLED (SSD1306) | `0x3D` | `solomon,ssd1306` |
| Adafruit SHT40 temp/humidity | `0x44` | `sensirion,sht4x` |
| Notecarrier CX BQ25628E charger (onboard) | `0x6A` | not used |

The LTC4311 I2C terminator and the STEMMA QT hub need no software. No
interrupt lines are wired over STEMMA QT, so every sensor is polled.

Mount the VL53L1X in the top of the box, looking down at the floor, and the
LIS3DH on the door (or the box body, if the door jolts it when opened).

## How it works

- **Mail detection:** the box floor's distance is the "empty" baseline. A
  reading more than `mail_mm` closer than the baseline means mail is waiting.
- **Door sessions:** the accelerometer is polled at 10 Hz. Motion over
  `motion_mg` starts a session; once the box has been still for 5 s the
  distance decides what happened: `delivery`, `collected` or `opened`.
- **Backstop:** outside a session, the distance is checked every 15 s. A
  change seen twice in a row is reported even with no door motion (`door:
  false`), so the box still works if the accelerometer is missing.
- **Conditions:** temperature and humidity go to Notehub every `report_mins`.
  Crossing `hot_c` or `damp_rh` sends an extra report immediately.
- **OLED:** shows `MAIL!` or `Empty`, temperature, humidity and distance.

Every sensor is optional: a missing one is logged at boot and skipped.

- **Calibration guard:** an automatic "empty" baseline under 40 mm is
  refused (something is on the sensor), and calibration retries on each
  check until the sensor has a clear view.
- **OLED power glitches:** switching between USB and battery power can upset
  the SSD1306's settings while everything else keeps running, which leaves
  the screen dark. Every redraw (15 s) resends the panel configuration, so
  the display recovers on its own.

## Notehub data

`mail.qo` (synced immediately):

```json
{"event": "delivery", "mail": true, "distance_mm": 180, "empty_mm": 213, "door": true}
```

`event` is `delivery`, `collected` or `opened`.

`conditions.qo` (every `report_mins`, or immediately when an alert starts):

```json
{"temp": 21.4, "humidity": 38.5, "mail": false, "distance_mm": 213, "hot": false, "damp": false}
```

Both Notefiles use templates and `"full": true`, so `false` values are kept.

## Environment variables

Set these in Notehub (project, fleet or device). The device checks the
Notecard's copy every minute; the Notecard fetches changes on its inbound
sync (hourly).

| Variable | Default | Meaning |
| --- | --- | --- |
| `empty_mm` | first reading after boot | Distance to the empty box floor. Set it once the box is installed, so a reboot with mail inside doesn't recalibrate wrongly. |
| `mail_mm` | `10` | How much closer than `empty_mm` counts as mail. |
| `motion_mg` | `100` | Accelerometer change, in milli-g, that counts as the door moving. |
| `report_mins` | `15` | Minutes between `conditions.qo` reports. |
| `hot_c` | `40` | Temperature alert threshold (°C). |
| `damp_rh` | `85` | Humidity alert threshold (%RH). |

## Building and flashing

Needs Zephyr v4.5.0, note-zephyr v1.4.0 and the Zephyr SDK. For a new
workspace, `west.yml` in this folder fetches exactly what is needed:

```bash
west init -l firmware
west update
west build -b cygnet firmware
west flash
```

To build from an existing workspace (it must include the `hal_stm32` and
`hal_st` modules; `hal_st` provides the VL53L1X driver's ST API), run west
from that workspace and point it here:

```bash
west build -b cygnet -s /path/to/MysteryBox/firmware -d /path/to/MysteryBox/firmware/build
west flash -d /path/to/MysteryBox/firmware/build
```

Flashing uses an STLINK on the Notecarrier CX's debug connector. The console,
including note-c's request/response log, is on the STLINK's virtual COM port
at 115200 baud.

## Sync mode

`hub.set` puts the Notecard in `continuous` mode for development on USB
power. For a battery-powered mailbox, switch `src/notecard.c` to `periodic`
with `voutbound`/`vinbound`. Mail events still upload immediately because
they are added with `"sync": true`.
