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

Status: not yet run on a badge.

## Licence

MIT, see `LICENSE`.
