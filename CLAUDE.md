# Notes for Claude

The plan is `PLAN.md`: follow its steps and fill in its results table.

- **Copy, reset or open a REPL on the badge only after Brian says OK.** Check which device is
  on which port in `/dev/serial/by-id/` first; only one program can hold a port.
- The badge runs MicroPython 1.28. Its firmware source, with MicroPython's, is on Brian's Pi
  under `~/Code/tildagon-firmware-builds/work/2026-v2.2.1-rc1-mirror/badge-2024-software/`.
  Read argument names and defaults there rather than guessing.
- To run a script over the REPL, `import system.scheduler` first (the script does), or
  firmware imports fail with `can't import name eventbus`.
- The SD hexpansion's own driver is Nathan Dumont's (`hairymnstr/sdhexpansion`), not ours:
  suggest changes to Brian; open nothing there without him.
- `sd_speed.py`'s `BOARD` must match the hexpansion plugged in: on Dan Nixon's board
  `ls_pin[0]` is a card-detect line, not power, and must not be driven.
- Say plainly what was measured on the badge and what was only read from source.
