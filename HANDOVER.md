# Handover: SD Max (23 December 2026)

Speed tests for SD cards on the Tildagon's SD hexpansions. `PLAN.md` holds the steps and
results; `CLAUDE.md` holds the working rules (ask Brian before touching the badge).

## State

- Nathan Dumont's board was measured on 2026-12-21: SD 1-bit at 40 MHz was fastest, read and
  write, and works alongside the HDMI mirror. SPI mode cannot, as both need SPI2.
- The README's "not yet run on a badge" line is out of date: see the `PLAN.md` results.
- `driver_test.py` was updated for the shared driver,
  [tildagon-sd-driver](https://github.com/Corteil/tildagon-sd-driver); no badge result for
  that version yet.

## Possible next steps

- Measure Dan Nixon's board with `sd_speed.py` (`BOARD = "nixon"`).
- Repeat runs before ranking write speeds: they vary a lot.
- Going past the one-sector limit needs a firmware change (see `PLAN.md`, "Next ideas").
