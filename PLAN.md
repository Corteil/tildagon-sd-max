# SD Hexpansion speed test: the plan (from 2026-12-21)

For Brian's badge projects (the audio player, `Corteil/tildagon-audio-player`, mounts this
hexpansion).

**Rule (CLAUDE.md):** copy, reset or REPL on the badge only after Brian says OK.

## The question

Can the SD Hexpansion by Nathan Dumont (`github.com/hairymnstr/sdhexpansion`, driver in its
`app/app.py`, on the hexpansion's EEPROM) read and write faster, and does running the card in
SD mode free the SPI host it now holds? And the same for Dan Nixon's dual uSD hexpansion
(`github.com/DanNixon/microsd-hexpansion`), which `sd_speed.py` also tests (`BOARD = "nixon"`).

## What the driver does now (read from its source, 2026-12-21)

`SDCard(slot=3, sck=config.pin[2], cs=config.pin[0], mosi=config.pin[1], miso=config.pin[3])`:
SPI mode on the SPI3 host, no `freq`, so MicroPython's default 20 MHz. Mounted at `/sdcard`,
apps from `/sdcard/sdcard_apps`. `config.ls_pin[0]` drives the card's load switch (power).

Board wiring (from `sdhexpansion.kicad_pcb`):

| Hexpansion | microSD pin | SPI | SD mode | Pull-up on the board |
|---|---|---|---|---|
| HS_F (`pin[0]`) | 2 DAT3 | CS | DAT3 | 10k to card VDD |
| HS_G (`pin[1]`) | 3 CMD | MOSI | CMD | none |
| HS_H (`pin[2]`) | 5 CLK | SCK | CLK | - |
| HS_I (`pin[3]`) | 7 DAT0 | MISO | DAT0 | none |
| - | 8 DAT1, 1 DAT2 | - | not wired | 10k each |
| LS_C | card detect | | | |

So 1-bit SD mode is possible on the same wires; 4-bit is not. CMD and DAT0 have no pull-ups:
SD mode then relies on the ESP32's internal ones.

## Dan Nixon's dual uSD hexpansion (`BOARD = "nixon"`)

Read from `pcb/hexpansion.kicad_pcb` and `docs/pins.md` (2026-12-21). It has no driver app on
its EEPROM that we know of; its demo is Rust (`demo-firmware/`), SPI3 at both cards.

| Hexpansion | Card 1 (J2) | Card 2 (J3) | SPI | SD mode | Pull-up |
|---|---|---|---|---|---|
| HS_F (`pin[0]`) | 2 DAT3 | - | CS 1 | DAT3 | 47k |
| HS_G (`pin[1]`) | 3 CMD | 3 CMD | MOSI | CMD | 47k |
| HS_H (`pin[2]`) | 5 CLK | 5 CLK | SCK | CLK | 47k |
| HS_I (`pin[3]`) | 7 DAT0 | 7 DAT0 | MISO | DAT0 | 47k |
| LS_E (`ls_pin[4]`) | - | 2 DAT3 | CS 2 | - | 47k |
| LS_A (`ls_pin[0]`) | detect | | | | 47k |
| LS_D (`ls_pin[3]`) | | detect | | | 47k |
| - | 8 DAT1, 1 DAT2 | same | - | not wired | none (floating) |

- The same HS pins as Nathan's board, and pull-ups on CMD and DAT0, so 40 MHz and SD mode may
  be more reliable here.
- **No card power switch on the board**, but the badge can cut each port's power (Brian
  pointed this out). From `emfcamp/badge-2024-hardware` `tildagon-base/sfps.kicad_sch`: each port
  has an MT9700 load switch enabled through a 74LVC1G04 inverter by the port's detect line,
  which the hexpansion pulls low. The firmware's power-off
  (`badge-2024-software/modules/firmware_apps/poweroff.py`) drives those lines high from the
  GPIO expander: `EPIN_ND_A`..`F` in `modules/tildagonos.py` = ports 1-6, `(2, 12)`, `(2, 13)`,
  `(1, 8)`..`(1, 11)`. `sd_speed.py` does the same for one port with `PORT_POWER = True` (the
  default): `ePin(pin).init(ePin.OUT, value=1)` off, `init(ePin.IN)` on. To check on the badge:
  - the card really loses power (SD mode after the SPI modes starts, rather than failing);
  - the hexpansion manager watches the same line (IRQs for insertion / removal), so it will see
    the port removed and inserted; after the run, check that hot-plugging is still noticed, and
    if not, reset the badge (with Brian's OK);
  - with `PORT_POWER = False` the SPI and SD passes are separate runs (`PASS = "spi"`, reseat the
    card, `PASS = "sd"`), and `PASS = "all"` is refused.
- **`ls_pin[0]` is card 1's detect line, not power.** The script never drives this board's LS
  pins (driving LS_A as on Nathan's board would fight the detect switch).
- **SD mode: card 1 only, slot 2 empty.** Both cards share CMD / CLK / DAT0 and SD mode has no
  chip select, so a second card would answer too. In SPI mode card 2 is left deselected by its
  pull-up; the script tests slot 1 only.
- DAT1 / DAT2 float in SD mode (the spec wants them pulled up); fine for a memory card in
  1-bit mode as far as we know, but note it if SD mode misbehaves only on this board.

## Ideas to test, best expected first

1. `freq=40_000_000` in SPI mode (one word in the driver).
2. 1-bit SD mode on the SDMMC host (`slot=1, width=1, sck=, cmd=, data=(d0,)`): hardware CRC,
   DMA, no SPI polling; also frees SPI3 (the screen has SPI2), so another SPI hexpansion could
   use hardware SPI.
3. Big, 512-aligned `readinto()` / `write()` chunks (4-32 KB) from a buffer made once; a card
   formatted on a PC with 32 KB clusters rather than the driver's Format.

## Steps

1. **From source, before touching the badge** (the firmware tree is on the Pi:
   `~/Code/tildagon-firmware-builds/work/2026-v2.2.1-rc1-mirror/badge-2024-software/`):
   - `micropython/ports/esp32/machine_sdcard.c`: the constructor's arguments in 1.28 (is it
     `cmd=` / `data=`, or other names, for the S3's any-pin SDMMC?), the default `freq`, which
     SPI host `slot=3` is, and whether the SDMMC slot sets `SDMMC_SLOT_FLAG_INTERNAL_PULLUP`.
     Fix `sd1bit()` in `sd_speed.py` to match.
   - Does anything in the badge firmware (`modules/`, `drivers/`, `sdkconfig*`) use the SDMMC
     host (`sdmmc`, `SDMMC_HOST`)? If not, SD mode costs nothing.
   - Which host the display uses (to confirm SPI3 is the only free one).
   - Whether a read into a PSRAM buffer falls back to one sector at a time (esp-idf
     `sdmmc_read_sectors` / DMA-capable checks; is the MicroPython heap in PSRAM on the badge?).
2. **Ask Brian for OK**, then: SD hexpansion in a port with a FAT card in it; set `BOARD`,
   `PORT_NO` and `PASS` in the script; in the SD hexpansion's own app (Nathan's board) choose
   **Remove** (it holds SPI3 while mounted). Nixon board: card in slot 1, slot 2 empty.
   Check which badge is on which port (`/dev/serial/by-id/`).
3. Run (no copy needed, `run` sends the file):
   `mpremote connect /dev/ttyACM0 resume run sd_speed.py` (from this repo's folder)
   It writes a 1 MB file per mode and chunk size, times write and read, then reads it again
   untimed and compares every chunk ("data OK" or "BAD CHUNKS n"), and power-cycles the card
   between modes (a card in SPI mode stays there until powered off). `ONLY = (0,)` runs one mode
   of the pass. It also prints the detect pins' levels (which level means "card in" isn't
   checked yet: note it). Nixon board: it power-cycles the whole port between modes; or run
   `PASS = "spi"`, take the card out and back in (or
   power the badge off), then `PASS = "sd"` - only if `PORT_POWER = False`.
4. Fill in the table below. If a mode can't start, record the error, fix the arguments from
   step 1 and run that mode alone.
5. Optional: repeat with a second card (cards differ a lot in SPI mode) and with a card
   formatted with 32 KB clusters.
6. Report to Brian. A winning mode is a one-line change in the hexpansion's `app/app.py`, for
   Brian to suggest to Nathan (his repo, not ours: open nothing there without Brian).

## Results

One table per board and card: copy this one for each.

Board: ________ (dumont / nixon)   Card: ________ (make, size, class)   Badge serial: ________   Port: __

| Mode | Chunk | Write KB/s | Read KB/s | Data |
|---|---|---|---|---|
| SPI 20 MHz | 512 | | | |
| SPI 20 MHz | 4096 | | | |
| SPI 20 MHz | 32768 | | | |
| SPI 40 MHz | 512 | | | |
| SPI 40 MHz | 4096 | | | |
| SPI 40 MHz | 32768 | | | |
| SD 1-bit 20 MHz | 512 | | | |
| SD 1-bit 20 MHz | 4096 | | | |
| SD 1-bit 20 MHz | 32768 | | | |
| SD 1-bit 40 MHz | 512 | | | |
| SD 1-bit 40 MHz | 4096 | | | |
| SD 1-bit 40 MHz | 32768 | | | |

Read 32768 not much faster than 4096 would point at the one-sector-at-a-time fallback.
