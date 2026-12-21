# SD Hexpansion speed test for the Tildagon (MicroPython 1.28). See PLAN.md.
# Run:  mpremote connect PORT resume run sd_speed.py
# First: card in, "Remove" in the SD hexpansion's own app (it holds the SPI host).
import system.scheduler  # noqa: F401  (the firmware's eventbus needs it first)
import gc, os, sys, time, vfs
from machine import SDCard
from system.hexpansion.config import HexpansionConfig

PORT_NO = 2                  # the hexpansion slot the SD hexpansion is in
SIZE = 1024 * 1024           # bytes per test file
CHUNKS = (512, 4096, 32768)  # write / read sizes to compare
MNT = "/sdtest"
ONLY = None                  # e.g. (0,) to run just the first mode

cfg = HexpansionConfig(PORT_NO)
cfg.ls_pin[0].init(cfg.ls_pin[0].OUT)
cfg.ls_pin[0].on()           # card power on (load switch)
time.sleep_ms(100)
cs, mosi, sck, miso = cfg.pin[0], cfg.pin[1], cfg.pin[2], cfg.pin[3]   # HS_F, HS_G, HS_H, HS_I


def spi(freq):
    return SDCard(slot=3, sck=sck, cs=cs, mosi=mosi, miso=miso, freq=freq)


def sd1bit(freq):
    # Same wires in SD mode: MOSI is CMD, MISO is DAT0, CS is DAT3 (the board's 10k
    # holds it high). Needs the ESP32-S3 SDMMC host with any-GPIO pins.
    cs.init(cs.IN)
    return SDCard(slot=1, width=1, sck=sck, cmd=mosi, data=(miso,), freq=freq)


MODES = (
    ("SPI 20 MHz (driver default)", spi, 20_000_000),
    ("SPI 40 MHz", spi, 40_000_000),
    ("SD 1-bit 20 MHz", sd1bit, 20_000_000),
    ("SD 1-bit 40 MHz", sd1bit, 40_000_000),
)


def kbs(n, us):
    return n * 1000 // max(us, 1)   # KB/s, 1 KB = 1000 bytes


def pattern(c, seed):
    b = bytearray(c)
    for i in range(c):
        b[i] = (i * 7 + seed) & 0xFF
    return b


def power_cycle():
    cfg.ls_pin[0].off()
    time.sleep_ms(200)
    cfg.ls_pin[0].on()
    time.sleep_ms(200)


def test(name, make, freq):
    gc.collect()
    sd = None
    try:
        sd = make(freq)
        vfs.mount(sd, MNT)
    except Exception as e:
        print("%-28s could not start: %r" % (name, e))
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
            print("%-28s chunk %6d  write %5d KB/s  read %5d KB/s  %s"
                  % (name, c, kbs(SIZE, w), kbs(SIZE, r), "data OK" if not bad else "BAD CHUNKS %d" % bad))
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


print("SD speed test, port", PORT_NO, "file", SIZE, "bytes")
for i, m in enumerate(MODES):
    if ONLY is None or i in ONLY:
        test(*m)
print("done")
