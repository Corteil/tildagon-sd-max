# SD Hexpansion speed test: the plan (from 2026-12-21)

For Brian's badge projects (the audio player, `Corteil/tildagon-audio-player`, mounts this
hexpansion).

**Rule (CLAUDE.md):** copy, reset or REPL on the badge only after Brian says OK.

## The goals (Brian, 2026-12-21)

The sd-max changes are for two things:

1. **Faster transfers to and from the SD card.**
2. **The SPI bus left to the camera alone**, so the camera has a hardware SPI host to
   itself and never shares it with the card.

Where they stand (from runs 1-3 and the modified driver, below):

- Faster: met by SD 1-bit 40 MHz. On the SanDisk card that is reads about 1530 vs 792 KB/s
  (+93%) and writes about 320-390 vs 250 KB/s against the driver's default SPI 20 MHz, with
  no data errors. On the old Kingston card it is +36% / +17%.
- SPI bus: in SD mode the card is on the SDMMC host and holds no SPI host. Nothing else in the
  badge firmware uses SDMMC (Step 1). The screen is on SPI3, so SPI2 is the one left free. Run
  3 showed it really is free: the HDMI mirror took SPI2 while the card ran in SD mode.
- For the camera to have SPI2 **to itself**:
  - the SD driver must be in SD 1-bit mode. Brian's fork defaults to SPI, so the mode
    must be set to SD 1-bit, or the default changed;
  - the HDMI mirror must not be attached, because it also uses SPI2.
- Not yet known: which camera this is, which SPI host its driver asks for (it must be SPI2
  or a free one; SPI3 is the screen's), and the camera and the SD card running together on
  the badge. Nothing with a camera has been tested.

## The question

Can the SD Hexpansion by Nathan Dumont (`github.com/hairymnstr/sdhexpansion`, driver in its
`app/app.py`, on the hexpansion's EEPROM) read and write faster, and does running the card in
SD mode free the SPI host it now holds? And the same for Dan Nixon's dual uSD hexpansion
(`github.com/DanNixon/microsd-hexpansion`), which `sd_speed.py` also tests (`BOARD = "nixon"`).

## What the driver does now (read from its source, 2026-12-21)

`SDCard(slot=3, sck=config.pin[2], cs=config.pin[0], mosi=config.pin[1], miso=config.pin[3])`:
SPI mode on the SPI2 host (`slot=3` is SPI2 in MicroPython 1.28: see Step 1 results), no `freq`, so MicroPython's default 20 MHz. Mounted at `/sdcard`,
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
   DMA, no SPI polling; also frees SPI2 (the screen has SPI3), so another SPI hexpansion or the HDMI mirror could
   use hardware SPI.
3. Big, 512-aligned `readinto()` / `write()` chunks (4-32 KB) from a buffer made once; a card
   formatted on a PC with 32 KB clusters rather than the driver's Format.

## Step 1 results (read from source, 2026-12-21)

Firmware tree: badge-2024-software at 8f3f3ae, MicroPython 1.28.0 (e0e9fbb17), ESP-IDF v5.5.1
(the `ghcr.io/emfcamp/esp_idf:v5.5.1` image). Nothing here was run on a badge.

- **`slot=3` is SPI2, not SPI3.** `machine_sdcard.c`: slots 0-1 are the SDMMC host, 2-3 SPI;
  `spi_dev_defaults[0]` (slot 2) is `SPI3_HOST`, `[1]` (slot 3) is `SDSPI_DEVICE_CONFIG_DEFAULT()`,
  whose host is `SDSPI_DEFAULT_HOST` = `SPI2_HOST` on the S3 (`driver/sdspi_host.h`).
- **The screen is on SPI3** (`components/flow3r_bsp/flow3r_bsp_display.c`: `.host = 2`, and
  `spi_host_device_t` counts from SPI1 = 0). **The HDMI mirror is on SPI2**
  (`flow3r_bsp_display_mirror.c`, `MIRROR_SPI_HOST`), the same host as the SD driver: that is
  why the mirror stops the SD card mounting (`ESP_ERR_INVALID_STATE`, seen 2026-11-30). So SD
  mode would free SPI2 for the mirror, and SD + mirror could work together.
- **SD mode arguments are right** as `sd_speed.py` has them: `SDCard(slot=1, width=1, sck=,
  cmd=, data=(d0,), freq=)` (`cmd` / `data` exist when `SOC_SDMMC_USE_GPIO_MATRIX`, which the
  S3 has; `sck` is reused as CLK; `data` length must equal `width`). MicroPython leaves
  `SDMMC_SLOT_FLAG_INTERNAL_PULLUP` commented out, but the IDF calls `gpio_reset_pin()` on every
  pin it routes through the GPIO matrix, and that turns the internal pull-up on (left on). So
  Nathan's board's bare CMD and DAT0 still get the weak internal pull-ups.
- **Default `freq`** is 20 MHz for both SPI and SD. At `freq >= 40 MHz` the IDF switches the
  card to High Speed itself.
- **Nothing in the badge firmware uses the SDMMC host** (no `sdmmc` / `SDMMC_HOST` in
  `components/`, `drivers/`, `modules/`, `tildagon/`): SD mode takes nothing from anything else.
- **PSRAM:** the badge's build includes `sdkconfig.spiram_sx` (`CONFIG_SPIRAM=y`, quad, 80 MHz,
  `SPIRAM_USE_MALLOC`, `IGNORE_NOTFOUND`) and MicroPython's heap comes from `malloc` (split heap,
  grows from the largest free IDF block), so if the module has PSRAM, Python buffers are likely
  in it. In SD mode `sdmmc_read_sectors` / `sdmmc_write_sectors` then can't DMA straight into
  the buffer (the S3 has no `SOC_SDMMC_PSRAM_DMA_CAPABLE`) and go **one sector at a time** through
  a 512-byte bounce buffer: big chunks will help much less in SD mode. SPI mode only needs a
  4-byte-aligned buffer (the SPI driver bounces itself). `sd_speed.py` now prints each buffer's
  address (PSRAM or internal) and the IDF heap info, to check this on the badge.

## Steps

1. **From source, before touching the badge** (the firmware tree is on the Pi:
   `~/Code/tildagon-firmware-builds/work/2026-v2.2.1-rc1-mirror/badge-2024-software/`):
   - `micropython/ports/esp32/machine_sdcard.c`: the constructor's arguments in 1.28 (is it
     `cmd=` / `data=`, or other names, for the S3's any-pin SDMMC?), the default `freq`, which
     SPI host `slot=3` is, and whether the SDMMC slot sets `SDMMC_SLOT_FLAG_INTERNAL_PULLUP`.
     Fix `sd1bit()` in `sd_speed.py` to match.
   - Does anything in the badge firmware (`modules/`, `drivers/`, `sdkconfig*`) use the SDMMC
     host (`sdmmc`, `SDMMC_HOST`)? If not, SD mode costs nothing.
   - Which host the display uses (to confirm which host is free).
   - Whether a read into a PSRAM buffer falls back to one sector at a time (esp-idf
     `sdmmc_read_sectors` / DMA-capable checks; is the MicroPython heap in PSRAM on the badge?).
2. **Ask Brian for OK**, then: SD hexpansion in a port with a FAT card in it; set `BOARD`,
   `PORT_NO` and `PASS` in the script; in the SD hexpansion's own app (Nathan's board) choose
   **Remove** (it holds SPI2 while mounted), and detach any HDMI mirror (Display Manager >
   Detach All Mirrors, reboot: the mirror also uses SPI2). Nixon board: card in slot 1, slot 2 empty.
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

### Run 1: dumont, dev badge 7c4fad, port 1, 2026-12-21

Board: dumont   Card: Kingston 4 GB microSDHC Class 4 (SDC4/4GB; held 554 MB of Brian's files, untouched by the test)   Badge serial: 7c4fad   Port: 1
Firmware: the dev badge's custom build (MicroPython 1.28). Script at this repo's commit after
6c0cb0c plus `release_driver()`; 1 MB file per row; every row read back and compared.

| Mode | Chunk | Write KB/s | Read KB/s | Data |
|---|---|---|---|---|
| SPI 20 MHz | 512 | 122 | 399 | OK |
| SPI 20 MHz | 4096 | 151 | 449 | OK |
| SPI 20 MHz | 32768 | 143 | 450 | OK |
| SPI 40 MHz | - | - | - | could not start: `OSError(16)` |
| SD 1-bit 20 MHz | 512 | 134 | 472 | OK |
| SD 1-bit 20 MHz | 4096 | 171 | 544 | OK |
| SD 1-bit 20 MHz | 32768 | 161 | 544 | OK |
| SD 1-bit 40 MHz | 512 | 138 | 524 | OK |
| SD 1-bit 40 MHz | 4096 | 177 | 612 | OK |
| SD 1-bit 40 MHz | 32768 | 166 | 617 | OK |

An earlier partial run (same card, stopped by Brian) gave SPI 20 MHz 149 / 151 / 151 write,
443 / 448 / 449 read, and the same SPI 40 MHz failure.

What it shows:
- **SD 1-bit mode works on Nathan's board** (no external pull-ups on CMD / DAT0; the internal
  ones were enough at 40 MHz), with no data errors. Best: SD 1-bit 40 MHz, 4 KB chunks:
  **read 612 vs 449 KB/s (+36%), write 177 vs 151 KB/s (+17%)** against the driver's default.
- **SPI 40 MHz doesn't start on this board and card.** `OSError(16)` is EBUSY, which oofatfs
  maps from `FR_NOT_READY`: the card didn't initialise (the SPI host itself was free). Not
  looked into further (signal quality at 40 MHz with no pull-ups is a guess).
- **Chunks above 4 KB don't help**, in either mode: 32 KB is the same as 4 KB. All buffers
  were in PSRAM (`0x3c27...`; the badge has ~1.9 MB PSRAM in the IDF heap), so in SD mode every
  sector goes through the IDF's 512-byte bounce buffer one at a time (Step 1 results). That
  per-sector command is the likely limit, much more than the 40 MHz bus (~5 MB/s raw in
  1-bit mode).
- **The hexpansion's own driver holds SPI2 from boot** (it makes its `SDCard` in `__init__`;
  this version also had the card mounted at `/sdcard`). With it holding the bus, the script's
  modes fail with `ESP_ERR_INVALID_STATE` (SPI) or `OSError(16)` (SD). `sd_speed.py` now calls
  the app's own `deinit()` first (what its "Remove" does); restart the badge afterwards.

### Run 2: dumont, dev badge 7c4fad, port 1, 2026-12-21, second card

Board: dumont   Card: SanDisk Ultra 16 GB microSDHC Class 10 UHS-I (15911 MB, empty, 8 KB
clusters)   Badge serial: 7c4fad   Port: 1. Same script (now also prints the card size).

| Mode | Chunk | Write KB/s | Read KB/s | Data |
|---|---|---|---|---|
| SPI 20 MHz | 512 | 204 | 772 | OK |
| SPI 20 MHz | 4096 | 248 | 792 | OK |
| SPI 20 MHz | 32768 | 265 | 794 | OK |
| SPI 40 MHz | 512 | 245 | 774 | OK |
| SPI 40 MHz | 4096 | 290 | 792 | OK |
| SPI 40 MHz | 32768 | 225 | 794 | OK |
| SD 1-bit 20 MHz | 512 | 252 | 1122 | OK |
| SD 1-bit 20 MHz | 4096 | 301 | 1160 | OK |
| SD 1-bit 20 MHz | 32768 | 192 | 1166 | OK |
| SD 1-bit 40 MHz | 512 | 354 | 1459 | OK |
| SD 1-bit 40 MHz | 4096 | 319 | 1530 | OK |
| SD 1-bit 40 MHz | 32768 | 351 | 1531 | OK |

What it shows (both cards together):
- **SD 1-bit 40 MHz is the best mode on both cards**, with no data errors: reads 1530 vs
  792 KB/s on the SanDisk (**+93%**), 612 vs 449 on the Kingston (+36%); writes about 320-354
  vs 250 KB/s (+30-40%) and 177 vs 151.
- **The card matters as much as the mode**: the SanDisk is about 1.8x the Kingston in SPI mode
  and 2.5x in SD mode, so the old Class 4 card was holding run 1 back.
- **SPI 40 MHz starts on the SanDisk but reads no faster than 20 MHz** (792 vs 792): SPI mode is
  limited by something other than the clock (per-sector overhead, or the clock not really
  going above 20-25 MHz in SPI mode: not checked). On the Kingston it doesn't start at all. So
  raising `freq` in SPI mode is not worth suggesting.
- **Writes vary run to run** (e.g. 192-301 KB/s within SD 20 MHz) and don't follow chunk size:
  the card's own write timing, not the bus. Several runs would be needed to rank write
  numbers closely.
- Chunk size still makes little difference above 4 KB (buffers in PSRAM: one sector at a time).

### Run 3: SD card + HDMI mirror together, dev badge 7c4fad, 2026-12-21

Same SanDisk Ultra 16 GB in Nathan's board, port 1; HDMI mirror hexpansion
(rp2350-hdmi-hexpansion) in port 2. `MIRROR = True`: after releasing the SD driver, the script
attached the mirror (`display.attach_mirror(port=2, baudrate=10 MHz, driver=TDHD)`, as
tildagon-hdmi-manager does) and checked `display.is_mirror_active(2)` after every row.

| Mode | Chunk | Write KB/s | Read KB/s | Data | Mirror |
|---|---|---|---|---|---|
| SPI 20 MHz | - | - | - | could not start: `ESP_ERR_INVALID_STATE` | ON |
| SPI 40 MHz | - | - | - | could not start: `ESP_ERR_INVALID_STATE` | ON |
| SD 1-bit 20 MHz | 512 | 198 | 1123 | OK | ON |
| SD 1-bit 20 MHz | 4096 | 332 | 1161 | OK | ON |
| SD 1-bit 20 MHz | 32768 | 308 | 1156 | OK | ON |
| SD 1-bit 40 MHz | 512 | 389 | 1460 | OK | ON |
| SD 1-bit 40 MHz | 4096 | 353 | 1530 | OK | ON |
| SD 1-bit 40 MHz | 32768 | 391 | 1527 | OK | ON |

- **SD mode and the HDMI mirror work together**, and SD mode loses no speed with the mirror
  running (reads the same as run 2, writes a little higher, within run-to-run spread).
- **SPI mode can't share with the mirror**, as Step 1 predicted: both want SPI2, so whichever
  starts second gets `ESP_ERR_INVALID_STATE`. That is the clash seen on 2026-11-30.
- **Repeat (run 4, same day, same setup):** the mirror was already on at the start (it
  attached itself at boot, before the script ran); SPI modes again `ESP_ERR_INVALID_STATE`;
  SD 1-bit 20 MHz write 278-310 / read 1078-1164 KB/s, SD 1-bit 40 MHz write 340-367 /
  read 1459-1529 KB/s, all data OK, mirror ON after every row. Matches run 3.
- **Picture check with the SD Mirror Test app (2026-12-21):** Brian saw "lost signal" on the
  monitor during runs 3-4 (picture only sometimes) although `is_mirror_active` said ON. With
  the app (`badge_app/sd_mirror_test`), the mirror as attached at boot (no re-attach), Brian
  marked the picture OK with SD off, then ran SD 1-bit 40 MHz with a read loop for about 65 s
  (the app's loop is paced by the screen, ~146 KB/s) and marked it OK afterwards; no "lost"
  marks. Brian (2026-12-21): the tests worked with no errors; the only "lost signal" came
  when the badge was switching between apps and the screen wasn't being redrawn (no frames
  sent to the mirror, so the monitor loses signal), not from the SD card. That also explains
  runs 3-4: `sd_speed.py` runs over the REPL, which stops the badge's screen updates.
- What the HDMI picture did during the run (e.g. stutter) was not watched: only the mirror's
  active flag was checked.

Next ideas:
- Suggest SD 1-bit 40 MHz to Nathan (a one-line change to `app/app.py`), after a second card
  and more runs agree. It also frees SPI2, so the HDMI mirror and the SD card work
  together (run 3).
- To get past the per-sector limit, buffers must be in internal RAM. MicroPython has no way to
  ask for that, so it needs a firmware change: e.g. `machine_sdcard.c` copying through a
  multi-sector internal DMA buffer (say 4-16 KB) instead of the IDF's one-sector fallback.

## The modified driver (Corteil/sdhexpansion, branch `sd-mode`, 6a86169), 2026-12-21

Brian's fork (Auto mount, Quiet start) plus a **Mode: SPI / SD 1-bit** menu item (setting
`sdhexp_sdmode`, default SPI; SD 1-bit at 40 MHz; switching power-cycles and remounts) and
support for two SD hexpansions (free SD/MMC slot each, second at `/sdcard_<port>`). Written to
the EEPROM of Nathan's board in port 1 of the dev badge (original backed up in
`~/Code/badge-backups/sdhexpansion-eeprom-port1-2026-12-21/`).

`driver_test.py` drives the app's own menu handlers on the badge (SanDisk Ultra 16 GB,
256 KB file, data checked):

| Step | Mode | Write KB/s | Read KB/s | Data |
|---|---|---|---|---|
| Auto-mounted at boot | SPI | 283 | 778 | OK |
| Mode switched (remounted itself, slot 1) | SD 1-bit | 340 | 1489 | OK |
| Remove, then Mount | SD 1-bit | 391 | 1488 | OK |
| Mode switched back | SPI | - | - | mounted |

All menu actions worked, the setting was saved and back to SPI at the end. Two hexpansions at
once: not tested (needs a second board).

