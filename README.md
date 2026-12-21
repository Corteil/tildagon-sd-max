# tildagon-sd-max

Getting the most read and write speed out of the
[SD Hexpansion](https://github.com/hairymnstr/sdhexpansion) by Nathan Dumont on the EMF Camp
Tildagon badge, in plain MicroPython (no custom firmware). The test also covers Dan Nixon's
[dual uSD hexpansion](https://github.com/DanNixon/microsd-hexpansion) (`BOARD = "nixon"` in
`sd_speed.py`: it has no card power switch, so the script cuts the badge's power to the whole
port between modes instead).

- `PLAN.md` - what the hexpansion's driver does now, the board's wiring, the ideas to try
  (40 MHz SPI, 1-bit SD mode on the same wires, big aligned chunks), the steps and a results
  table.
- `sd_speed.py` - the test: run on the badge with
  `mpremote connect PORT resume run sd_speed.py`. It times writing and reading a 1 MB file per
  mode and chunk size, checks the data, and power-cycles the card between modes.

Status: run on the badge (2026-12-21): SD 1-bit 40 MHz is the fastest mode and leaves SPI2 free
(for the camera, or the HDMI mirror). Goals and results: `PLAN.md`.

## Licence

MIT, see `LICENSE`.

## SD Mirror Test app (`badge_app/sd_mirror_test/`)

A badge app for trying the SD card in SD mode alongside the HDMI mirror by hand: choose an
action with up/down and OK (mirror reset+attach / attach / detach, SD 1-bit 40 or 20 MHz start /
stop, read or write loop / off), and press LEFT when the HDMI picture is lost, RIGHT when it is
fine. Every action and mark goes to `/sd_mirror_test.log` on the badge with the state at that
moment. Install by copying the folder to `/apps/sd_mirror_test/`. Nathan Dumont's board only;
restart the badge afterwards to get its own SD driver back.
