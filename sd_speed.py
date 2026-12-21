# SD Hexpansion speed test for the Tildagon (MicroPython 1.28). See PLAN.md.
# Run:  mpremote connect PORT resume run sd_speed.py
# First: set BOARD, PORT_NO and PASS below; card in; "Remove" in the hexpansion's
# own app if it has one (it holds the SPI host while mounted), and detach any HDMI
# mirror (Display Manager): in MicroPython 1.28 SDCard(slot=3) is SPI2, the same
# host as the mirror; the screen itself is on SPI3.
import system.scheduler  # noqa: F401  (the firmware's eventbus needs it first)
import gc, os, sys, time, vfs
from machine import SDCard
from system.hexpansion.config import HexpansionConfig

BOARD = "dumont"     # "dumont": Nathan Dumont's SD Hexpansion (hairymnstr/sdhexpansion)
                     # "nixon":  Dan Nixon's dual uSD hexpansion (DanNixon/microsd-hexpansion)
PORT_NO = 2          # the hexpansion slot it is in
PASS = "all"         # "all", "spi" or "sd"
PORT_POWER = True    # boards with no card power switch ("nixon"): power-cycle the whole
                     # hexpansion port with the badge's own switch. False: run PASS "spi"
                     # and "sd" separately, reseating the card in between.
SIZE = 1024 * 1024           # bytes per test file
CHUNKS = (512, 4096, 32768)  # write / read sizes to compare
MNT = "/sdtest"
MIRROR = False               # True: attach the HDMI mirror (rp2350-hdmi-hexpansion, any
                             # port) first and check it stays on through each mode
ONLY = None                  # e.g. (0,) to run just the first mode of the pass

# Both boards put the card's SPI lines on the same HS pins:
# pin[0] CS (card 1) / DAT3, pin[1] MOSI / CMD, pin[2] SCK / CLK, pin[3] MISO / DAT0.
#
# The LS pins differ, and must not be mixed up:
#   dumont: ls_pin[0] (LS_A) switches the card's power (a TPS2041B load switch);
#           ls_pin[2] (LS_C) card detect.
#   nixon:  no card power switch. ls_pin[0] (LS_A) card 1 detect, ls_pin[3] (LS_D)
#           card 2 detect, ls_pin[4] (LS_E) card 2 CS. 47k pull-ups on every SPI line
#           and both CS. This script never drives its LS pins: card 2's CS stays high
#           on its pull-up, so card 2 is never selected and only slot 1 is tested.
#
# The badge's own port power (badge-2024-hardware, tildagon-base/sfps.kicad_sch): each
# port has an MT9700 load switch enabled, through a 74LVC1G04 inverter, by the port's
# detect line, which a hexpansion pulls low. The firmware's power-off
# (modules/firmware_apps/poweroff.py) drives those lines high from the GPIO expander to
# cut every port: EPIN_ND_A..F in modules/tildagonos.py, ports 1..6. Driving one high
# cuts that port; back to an input, the hexpansion pulls it low and power returns. The
# hexpansion manager watches the same line, so it sees a removal and an insertion.
PORT_ND = {1: (2, 12), 2: (2, 13), 3: (1, 8), 4: (1, 9), 5: (1, 10), 6: (1, 11)}
BOARDS = {
    "dumont": {"power": "ls", "detect": (2,)},
    "nixon": {"power": "port" if PORT_POWER else None, "detect": (0, 3)},
}

if BOARD not in BOARDS:
    raise SystemExit("BOARD must be one of %s" % ", ".join(BOARDS))
if PASS not in ("all", "spi", "sd"):
    raise SystemExit('PASS must be "all", "spi" or "sd"')
B = BOARDS[BOARD]
if B["power"] is None and PASS == "all":
    # A card that has been in SPI mode stays there until its power goes: SD mode
    # would then fail and look like a wiring problem.
    raise SystemExit('BOARD "%s" with PORT_POWER = False can\'t power-cycle the card: run '
                     'PASS = "spi", take the card out and back in (or power the badge off), '
                     'then PASS = "sd".' % BOARD)

cfg = HexpansionConfig(PORT_NO)
cs, mosi, sck, miso = cfg.pin[0], cfg.pin[1], cfg.pin[2], cfg.pin[3]


def power(on):
    if not on:
        for p in cfg.pin:       # don't feed the unpowered card through its data lines
            p.init(p.IN)
    if B["power"] == "ls":      # the hexpansion's own card switch (Nathan's board)
        p = cfg.ls_pin[0]
        p.init(p.OUT)
        p.value(1 if on else 0)
    elif B["power"] == "port":  # the badge's switch for the whole port
        from egpio import ePin
        p = ePin(PORT_ND[PORT_NO])
        if on:
            p.init(ePin.IN)     # the hexpansion pulls detect low: power on
        else:
            p.init(ePin.OUT, value=1)


def power_cycle():
    if B["power"] is not None:
        power(False)
        time.sleep_ms(200)
        power(True)
        time.sleep_ms(200)


def show_detect():
    # Read only (inputs); which level means "card in" is not checked yet: note both.
    for i in B["detect"]:
        p = cfg.ls_pin[i]
        try:
            p.init(p.IN)
            print("  detect ls_pin[%d] = %d" % (i, p.value()))
        except Exception as e:
            print("  detect ls_pin[%d] unreadable: %r" % (i, e))


def spi(freq):
    # slot=3 is SPI2_HOST on the ESP32-S3 (machine_sdcard.c: slot 2 = SPI3, slot 3 =
    # SDSPI_DEFAULT_HOST = SPI2). Slot 2 would clash with the screen (SPI3).
    return SDCard(slot=3, sck=sck, cs=cs, mosi=mosi, miso=miso, freq=freq)


def sd1bit(freq):
    # Same wires in SD mode: MOSI is CMD, MISO is DAT0, CS is DAT3, left as an input
    # so the board's pull-up holds it high (low at start-up would mean SPI mode).
    # Needs the ESP32-S3 SDMMC host with any-GPIO pins (SOC_SDMMC_USE_GPIO_MATRIX):
    # slot 0 or 1, cmd= and data= as here (checked in 1.28's machine_sdcard.c). The
    # IDF resets each pin it routes (gpio_reset_pin), which turns the internal
    # pull-up on, so Nathan's board's CMD and DAT0 get ~45k pull-ups that way.
    # 40 MHz switches the card to High Speed itself (max_freq_khz >= 40000).
    cs.init(cs.IN)
    return SDCard(slot=1, width=1, sck=sck, cmd=mosi, data=(miso,), freq=freq)


MODES = (
    ("SPI 20 MHz (driver default)", spi, 20_000_000),
    ("SPI 40 MHz", spi, 40_000_000),
    ("SD 1-bit 20 MHz", sd1bit, 20_000_000),
    ("SD 1-bit 40 MHz", sd1bit, 40_000_000),
)
if PASS == "spi":
    MODES = MODES[:2]
elif PASS == "sd":
    MODES = MODES[2:]


def where(buf):
    # ESP32-S3 address map: 0x3C000000-0x3DFFFFFF is PSRAM through the cache,
    # 0x3FC88000-0x3FCFFFFF internal RAM. In SD mode the IDF can't DMA into PSRAM
    # (no SOC_SDMMC_PSRAM_DMA_CAPABLE on the S3) and reads one sector at a time
    # through a bounce buffer instead.
    try:
        import uctypes
        a = uctypes.addressof(buf)
    except Exception:
        return "?"
    if 0x3C000000 <= a < 0x3E000000:
        return "PSRAM 0x%08x" % a
    if 0x3FC88000 <= a < 0x3FD00000:
        return "internal 0x%08x" % a
    return "0x%08x" % a


def release_driver():
    # Nathan Dumont's EEPROM app makes its SDCard when the badge starts (SPI2 from then
    # on, mounted at /sdcard on some versions). Do what its "Remove" does: call the
    # app's own deinit(). Restart the badge afterwards to get the driver back.
    try:
        from system.scheduler import scheduler
    except Exception as e:
        print("  can't see running apps: %r" % e)
        return
    for a in list(scheduler.apps):
        sd = getattr(a, "sd", None)
        c = getattr(a, "config", None)
        if isinstance(sd, SDCard) and getattr(c, "port", None) == PORT_NO:
            try:
                a.deinit()
                print("  released the hexpansion's own driver (%s); restart the badge "
                      "afterwards to get it back" % type(a).__name__)
            except Exception as e:
                print("  could not release %s: %r" % (type(a).__name__, e))


HDMI_VID, HDMI_PID = 0x1969, 0x4544
HDMI_DRIVER = {"header": b"TDHD", "baudrate": 10_000_000}   # as tildagon-hdmi-manager
mirror_port = None


def mirror_state():
    if mirror_port is None:
        return ""
    import display
    try:
        return "  mirror %s" % ("ON" if display.is_mirror_active(mirror_port) else "OFF")
    except Exception as e:
        return "  mirror ? %r" % e


def attach_mirror():
    # The mirror takes SPI2, the host SDCard(slot=3) uses: run after release_driver().
    global mirror_port
    import display
    try:
        from system.hexpansion.util import get_app_by_vid_pid
        a = get_app_by_vid_pid(HDMI_VID, HDMI_PID)
        mirror_port = a.config.port
    except Exception as e:
        print("  HDMI hexpansion not found: %r" % e)
        return
    try:
        if display.is_mirror_active(mirror_port):
            print("  HDMI mirror already on, port", mirror_port)
            return
        # Note: re-attaching without resetting the RP2350 first can leave the
        # HDMI picture lost (HDMI Manager README); prefer a mirror attached at boot.
        display.detach_mirror(0)
        display.attach_mirror(port=mirror_port, baudrate=HDMI_DRIVER["baudrate"],
                              driver=HDMI_DRIVER)
        print("  HDMI mirror attached, port", mirror_port)
    except Exception as e:
        print("  HDMI mirror attach failed, port %s: %r" % (mirror_port, e))


def heap_info():
    try:
        import esp32
        for tag, name in ((esp32.HEAP_DATA, "data"), (esp32.HEAP_EXEC, "exec")):
            print("  idf heap", name, esp32.idf_heap_info(tag))
    except Exception as e:
        print("  idf heap info unavailable: %r" % e)


def kbs(n, us):
    return n * 1000 // max(us, 1)   # KB/s, 1 KB = 1000 bytes


def pattern(c, seed):
    b = bytearray(c)
    for i in range(c):
        b[i] = (i * 7 + seed) & 0xFF
    return b


def test(name, make, freq):
    gc.collect()
    sd = None
    try:
        sd = make(freq)
        vfs.mount(sd, MNT)
        st = os.statvfs(MNT)
        print("%-28s card %d MB, %d MB free, cluster %d B"
              % (name, st[0] * st[2] // 1000000, st[0] * st[3] // 1000000, st[0]))
    except Exception as e:
        print("%-28s could not start: %r%s" % (name, e, mirror_state()))
        if sd:
            sd.deinit()
        power_cycle()
        return
    try:
        for c in CHUNKS:
            path = MNT + "/speed.bin"
            want = pattern(c, c & 0xFF)
            buf = bytearray(c)
            gc.collect()
            t = time.ticks_us()
            with open(path, "wb") as f:
                for _ in range(SIZE // c):
                    f.write(want)
            w = time.ticks_diff(time.ticks_us(), t)
            t = time.ticks_us()
            with open(path, "rb") as f:
                while f.readinto(buf):
                    pass
            r = time.ticks_diff(time.ticks_us(), t)
            bad = 0                       # untimed check of every chunk
            with open(path, "rb") as f:
                while True:
                    n = f.readinto(buf)
                    if not n:
                        break
                    if buf != want:
                        bad += 1
            print("%-28s chunk %6d  write %5d KB/s  read %5d KB/s  %s  buf %s%s"
                  % (name, c, kbs(SIZE, w), kbs(SIZE, r),
                     "data OK" if not bad else "BAD CHUNKS %d" % bad, where(buf),
                     mirror_state()))
            os.remove(path)
    except Exception as e:
        print("%-28s failed: %r" % (name, e))
        sys.print_exception(e)
    finally:
        try:
            vfs.umount(MNT)
        except Exception:
            pass
        sd.deinit()
        power_cycle()


print("SD speed test: board", BOARD, "port", PORT_NO, "pass", PASS, "file", SIZE, "bytes")
show_detect()
heap_info()
release_driver()
if MIRROR:
    attach_mirror()
power(True)
time.sleep_ms(100)
for i, m in enumerate(MODES):
    if ONLY is None or i in ONLY:
        test(*m)
print("done")
