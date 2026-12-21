"""
SD + HDMI Mirror test for the Tildagon (tildagon-sd-max).

Step through the HDMI mirror and SD card states by hand while watching the
HDMI monitor, and mark on the badge when the picture drops or comes back.

  UP / DOWN   choose an action        CONFIRM   do it
  LEFT        mark "picture LOST"     RIGHT     mark "picture OK"
  CANCEL      leave (SD stopped, mirror left as it is)

Everything done and marked goes to the console and to /sd_mirror_test.log
with a time stamp and the state at that moment.

The screen shows a frame counter and a turning spoke, so a live picture on the
monitor is easy to tell from a frozen one.

Nathan Dumont's SD Hexpansion only (ls_pin[0] = card power). Its own driver
holds SPI2 from boot: starting SD mode here releases it (as its "Remove"
does); restart the badge afterwards to get it back.

License: MIT
"""
import app
import math
import os
import time
import vfs
import display

from machine import SDCard
from events.input import Buttons, BUTTON_TYPES

HDMI_VID, HDMI_PID = 0x1969, 0x4544
HDMI_DRIVER = {"header": b"TDHD", "baudrate": 10_000_000}  # as tildagon-hdmi-manager
RESET_PULSE_MS = 10
RESET_SETTLE_MS = 1500
EEPROM_I2C_ADDR, CTRL_ADDR, CTRL_BOOST_EN = 0x50, 0x20, 0x01

MNT = "/sdtest"
PATH = MNT + "/mirror_test.bin"
FILE_SIZE = 1024 * 1024
CHUNK = 4096
WORK_MS = 25          # SD work per update() while a load runs
LOG = "/sd_mirror_test.log"
SD_PORT_DEFAULT = 1

ACTIONS = (
    "Mirror: reset+attach",
    "Mirror: attach",
    "Mirror: detach",
    "SD: start 40 MHz",
    "SD: start 20 MHz",
    "SD: stop",
    "Load: read loop",
    "Load: write loop",
    "Load: off",
)


class SDMirrorTest(app.App):

    def __init__(self):
        self.button_states = Buttons(self)
        self.sel = 0
        self.frame = 0
        self.t0 = time.ticks_ms()
        self.msg = ""
        self.msg_ms = 0

        self.hdmi_port = None
        self.sd_port = None
        self.cfg = None
        self.sd = None
        self.sd_freq = 0
        self.load = "off"
        self.f = None
        self.pos = 0
        self.buf = bytearray(CHUNK)
        for i in range(CHUNK):
            self.buf[i] = (i * 7) & 0xFF
        self.errors = 0
        self.bytes_s = 0
        self.rate = 0
        self.rate_t = time.ticks_ms()
        self.total = 0
        self.wait_ms = 0
        self.marks = 0

        self._find_ports()
        self.log("start: hdmi port %s, sd port %s" % (self.hdmi_port, self.sd_port))

    # --- helpers ------------------------------------------------------

    def _find_ports(self):
        try:
            from system.hexpansion.util import get_app_by_vid_pid
            a = get_app_by_vid_pid(HDMI_VID, HDMI_PID)
            self.hdmi_port = a.config.port if a else None
        except Exception as e:
            print("SD Mirror Test: HDMI lookup failed:", e)
        for a in self._apps():
            if isinstance(getattr(a, "sd", None), SDCard):
                self.sd_port = getattr(getattr(a, "config", None), "port", None)
        if self.sd_port is None:
            self.sd_port = SD_PORT_DEFAULT

    def _apps(self):
        try:
            from system.scheduler import scheduler
            return list(scheduler.apps)
        except Exception:
            return []

    def mirror_on(self):
        if self.hdmi_port is None:
            return None
        try:
            return bool(display.is_mirror_active(self.hdmi_port))
        except Exception:
            return None

    def state(self):
        m = self.mirror_on()
        return "mirror=%s sd=%s load=%s rate=%dKB/s err=%d" % (
            "?" if m is None else ("ON" if m else "OFF"),
            ("%dMHz" % (self.sd_freq // 1000000)) if self.sd else "off",
            self.load, self.rate, self.errors)

    def log(self, what):
        s = "%8.1f s  %-26s %s" % (time.ticks_diff(time.ticks_ms(), self.t0) / 1000,
                                    what, self.state())
        print("SD Mirror Test:", s)
        try:
            with open(LOG, "a") as f:
                f.write(s + "\n")
        except Exception as e:
            print("SD Mirror Test: log write failed:", e)

    def say(self, text):
        self.msg = text
        self.msg_ms = 3000

    # --- mirror -------------------------------------------------------

    def mirror_attach(self):
        if self.hdmi_port is None:
            self.say("no HDMI hexpansion")
            return
        try:
            display.detach_mirror(0)
            display.attach_mirror(port=self.hdmi_port, baudrate=HDMI_DRIVER["baudrate"],
                                  driver=HDMI_DRIVER)
            self.boost_sync()
            self.say("mirror attached")
        except Exception as e:
            self.say("attach: %r" % e)

    def mirror_reset_attach(self):
        # As tildagon-hdmi-manager: detach, pulse LS_A (RP2350 RUN) low, wait
        # for the RP2350 to boot, then attach. The order matters.
        if self.hdmi_port is None:
            self.say("no HDMI hexpansion")
            return
        try:
            display.detach_mirror(0)
            from system.hexpansion.config import HexpansionConfig
            p = HexpansionConfig(self.hdmi_port).ls_pin[0]
            p.init(p.OUT)
            p.value(0)
            time.sleep_ms(RESET_PULSE_MS)
            p.init(p.IN)
            self.wait_ms = RESET_SETTLE_MS
            self.say("RP2350 reset, wait...")
        except Exception as e:
            self.say("reset: %r" % e)

    def boost_sync(self):
        # The HDMI +5V boost, as the HDMI Manager's saved setting (default on).
        try:
            import settings
            on = settings.get("hdmi_boost")
            on = True if on is None else bool(on)
            from machine import I2C
            I2C(self.hdmi_port).writeto_mem(EEPROM_I2C_ADDR, CTRL_ADDR,
                                            bytes([CTRL_BOOST_EN if on else 0]), addrsize=16)
        except Exception as e:
            print("SD Mirror Test: boost write failed:", e)

    def mirror_detach(self):
        try:
            display.detach_mirror(0)
            self.say("mirror detached")
        except Exception as e:
            self.say("detach: %r" % e)

    # --- SD -----------------------------------------------------------

    def release_driver(self):
        for a in self._apps():
            if isinstance(getattr(a, "sd", None), SDCard) and \
                    getattr(getattr(a, "config", None), "port", None) == self.sd_port:
                try:
                    a.deinit()
                    self.log("released SD driver")
                except Exception as e:
                    print("SD Mirror Test: release failed:", e)

    def sd_start(self, freq):
        self.sd_stop()
        self.release_driver()
        from system.hexpansion.config import HexpansionConfig
        self.cfg = c = HexpansionConfig(self.sd_port)
        # Power-cycle the card (its own switch on ls_pin[0]): a card that has
        # been in SPI mode stays there until power goes.
        for p in c.pin:
            p.init(p.IN)
        pw = c.ls_pin[0]
        pw.init(pw.OUT)
        pw.value(0)
        time.sleep_ms(200)
        pw.value(1)
        time.sleep_ms(200)
        try:
            self.sd = SDCard(slot=1, width=1, sck=c.pin[2], cmd=c.pin[1],
                             data=(c.pin[3],), freq=freq)
            vfs.mount(self.sd, MNT)
            self.sd_freq = freq
            self.say("SD 1-bit %d MHz" % (freq // 1000000))
        except Exception as e:
            self.say("SD: %r" % e)
            if self.sd:
                try:
                    self.sd.deinit()
                except Exception:
                    pass
            self.sd = None

    def sd_stop(self):
        self.load_off()
        if self.sd:
            try:
                vfs.umount(MNT)
            except Exception:
                pass
            try:
                self.sd.deinit()
            except Exception:
                pass
            self.sd = None
            self.sd_freq = 0

    def load_off(self):
        if self.f:
            try:
                self.f.close()
            except Exception:
                pass
            self.f = None
        self.load = "off"

    def load_start(self, kind):
        if not self.sd:
            self.say("start SD first")
            return
        self.load_off()
        try:
            if kind == "read":
                try:
                    have = os.stat(PATH)[6]
                except OSError:
                    have = 0
                if have < FILE_SIZE:
                    self.say("making 1 MB file...")
                    with open(PATH, "wb") as f:
                        for _ in range(FILE_SIZE // CHUNK):
                            f.write(self.buf)
                self.f = open(PATH, "rb")
            else:
                self.f = open(PATH, "wb")
            self.pos = 0
            self.load = kind
        except Exception as e:
            self.errors += 1
            self.say("load: %r" % e)
            self.load_off()

    def load_work(self):
        t = time.ticks_ms()
        try:
            while time.ticks_diff(time.ticks_ms(), t) < WORK_MS:
                if self.load == "read":
                    n = self.f.readinto(self.buf)
                    if not n:
                        self.f.seek(0)
                        continue
                else:
                    n = self.f.write(self.buf)
                    self.pos += n
                    if self.pos >= FILE_SIZE:
                        self.f.close()
                        self.f = open(PATH, "wb")
                        self.pos = 0
                self.bytes_s += n
                self.total += n
        except Exception as e:
            self.errors += 1
            self.log("load error %r" % e)
            self.load_off()

    # --- app ----------------------------------------------------------

    def do(self, i):
        name = ACTIONS[i]
        if i == 0:
            self.mirror_reset_attach()
        elif i == 1:
            self.mirror_attach()
        elif i == 2:
            self.mirror_detach()
        elif i == 3:
            self.sd_start(40_000_000)
        elif i == 4:
            self.sd_start(20_000_000)
        elif i == 5:
            self.sd_stop()
        elif i == 6:
            self.load_start("read")
        elif i == 7:
            self.load_start("write")
        elif i == 8:
            self.load_off()
        self.log(name)

    def update(self, delta):
        b = self.button_states
        if self.wait_ms > 0:
            self.wait_ms -= delta
            if self.wait_ms <= 0:
                self.wait_ms = 0
                self.mirror_attach()
                self.log("mirror attached after reset")
        if self.msg_ms > 0:
            self.msg_ms -= delta
        if b.pressed(BUTTON_TYPES["CANCEL"]):
            self.sd_stop()
            self.log("exit")
            self.minimise()
            return
        if b.pressed(BUTTON_TYPES["UP"]):
            self.sel = (self.sel - 1) % len(ACTIONS)
        if b.pressed(BUTTON_TYPES["DOWN"]):
            self.sel = (self.sel + 1) % len(ACTIONS)
        if b.pressed(BUTTON_TYPES["CONFIRM"]) and self.wait_ms <= 0:
            self.do(self.sel)
        if b.pressed(BUTTON_TYPES["LEFT"]):
            self.marks += 1
            self.log("MARK picture LOST")
            self.say("marked: LOST")
        if b.pressed(BUTTON_TYPES["RIGHT"]):
            self.marks += 1
            self.log("MARK picture OK")
            self.say("marked: OK")
        if self.load != "off":
            self.load_work()
        now = time.ticks_ms()
        dt = time.ticks_diff(now, self.rate_t)
        if dt >= 1000:
            self.rate = self.bytes_s * 1000 // dt // 1000
            self.bytes_s = 0
            self.rate_t = now
        self.frame += 1

    def draw(self, ctx):
        ctx.rgb(0, 0, 0).rectangle(-120, -120, 240, 240).fill()
        # Moving parts: a turning spoke and the frame count.
        a = self.frame * 0.15
        ctx.save()
        ctx.line_width = 4
        ctx.rgb(0.2, 0.6, 1.0)
        ctx.begin_path()
        ctx.move_to(0, -62)
        ctx.line_to(28 * math.cos(a), -62 + 28 * math.sin(a))
        ctx.stroke()
        ctx.restore()

        ctx.text_align = ctx.CENTER
        ctx.text_baseline = ctx.MIDDLE
        ctx.font_size = 16
        ctx.rgb(1, 1, 1).move_to(0, -100).text("SD + Mirror test")
        ctx.font_size = 22
        ctx.rgb(1, 1, 0.3).move_to(0, -62).text(str(self.frame))

        m = self.mirror_on()
        ctx.font_size = 15
        if m is None:
            ctx.rgb(0.6, 0.6, 0.6)
        elif m:
            ctx.rgb(0.2, 0.9, 0.3)
        else:
            ctx.rgb(1, 0.4, 0.2)
        ctx.move_to(0, -28).text("Mirror %s  port %s" % (
            "?" if m is None else ("ON" if m else "OFF"), self.hdmi_port))
        ctx.rgb(0.8, 0.9, 1).move_to(0, -10).text(
            "SD %s  port %s" % (("1-bit %d MHz" % (self.sd_freq // 1000000)) if self.sd else "off",
                                self.sd_port))
        ctx.move_to(0, 8).text("%s %d KB/s  err %d" % (self.load, self.rate, self.errors))

        ctx.font_size = 17
        ctx.rgb(1, 1, 1).move_to(0, 36).text("< %s >" % ACTIONS[self.sel])
        ctx.font_size = 12
        ctx.rgb(0.6, 0.6, 0.7).move_to(0, 58).text("up/down choose, OK do it")
        ctx.move_to(0, 72).text("L = picture lost, R = OK")
        if self.msg_ms > 0:
            ctx.font_size = 13
            ctx.rgb(1, 0.8, 0.3).move_to(0, 92).text(self.msg)


__app_export__ = SDMirrorTest  # pylint: disable=invalid-name
