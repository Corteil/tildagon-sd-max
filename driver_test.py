# Test the modified SD hexpansion driver (Corteil/sdhexpansion branch sd-mode) on the badge,
# through its own menu handlers. Run: badge dev run driver_test.py
import system.scheduler  # noqa: F401
import os, time
from system.scheduler import scheduler
from machine import SDCard

SIZE = 256 * 1024
CHUNK = 4096


def find():
    for a in scheduler.apps:
        if type(a).__name__ == "SDHexpApp":
            return a


def show(a, what):
    try:
        import display
        m = display.is_mirror_active(0)
    except Exception:
        m = "?"
    print("%-22s mode=%s mounted=%s path=%s slot=%s sd=%s mirror=%s" % (
        what, "SD 1-bit" if getattr(a, "sdmode", None) else "SPI", a.mounted,
        getattr(a, "mountpath", "?"), getattr(a, "sd_slot", "?"),
        "yes" if isinstance(a.sd, SDCard) else a.sd, m))
    if a.notification:
        print("   notification:", getattr(a.notification, "message", a.notification))
        a.notification = None


def menu(a, label_start):
    for i, item in enumerate(a.menu.menu_items):
        if item.startswith(label_start):
            a.select_handler(item, i)
            return item
    print("   no menu item", label_start)


def io_test(a, name):
    path = a.mountpath + "/driver_test.bin"
    buf = bytearray(CHUNK)
    for i in range(CHUNK):
        buf[i] = (i * 13 + len(name)) & 0xFF
    t = time.ticks_us()
    with open(path, "wb") as f:
        for _ in range(SIZE // CHUNK):
            f.write(buf)
    w = time.ticks_diff(time.ticks_us(), t)
    rb = bytearray(CHUNK)
    bad = 0
    t = time.ticks_us()
    with open(path, "rb") as f:
        while f.readinto(rb):
            if rb != buf:
                bad += 1
    r = time.ticks_diff(time.ticks_us(), t)
    os.remove(path)
    print("   %s: write %d KB/s, read %d KB/s, %s, files: %s" % (
        name, SIZE * 1000 // w if w else 0, SIZE * 1000 // r if r else 0,
        "data OK" if not bad else "BAD %d" % bad, os.listdir(a.mountpath)[:5]))


a = find()
if a is None:
    raise SystemExit("SD hexpansion app not running")
print("menu:", a.menu.menu_items)
show(a, "at boot")
start_sd = bool(a.sdmode)

if not a.mounted:
    menu(a, "Mount")
show(a, "mounted")
io_test(a, "SD 1-bit" if a.sdmode else "SPI")

menu(a, "Mode: ")
show(a, "after switch")
if a.mounted:
    io_test(a, "SD 1-bit" if a.sdmode else "SPI")

menu(a, "Remove")
show(a, "after Remove")
menu(a, "Mount")
show(a, "Mount after Remove")
if a.mounted:
    io_test(a, "SD 1-bit" if a.sdmode else "SPI")

if bool(a.sdmode) != start_sd:
    menu(a, "Mode: ")
show(a, "back to start mode")
import settings
print("setting sdhexp_sdmode =", settings.get("sdhexp_sdmode"))
print("done")
