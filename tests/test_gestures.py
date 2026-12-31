#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for oriole-gestures; the parts on the bus run on a bus of their own."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import time
import unittest

from gi.repository import Gio, GLib

sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("gestures", os.path.dirname(os.path.abspath(__file__)) + "/../src/oriole-gestures")
g = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(g)
g.log = lambda *_: None


class Fake:
    def __init__(self):
        self.done, self.dark, self.tell = [], False, None

    def keep_unlocked(self):
        self.done.append("keep")

    def camera(self):
        self.done.append("camera")

    def screen_off(self):
        return self.dark

    def wake(self):
        self.done.append("wake")
        self.dark = False

    def end_ringtone(self):
        self.done.append("quiet")
        return 1

    def tilt(self, on, done=None):
        self.done.append("tilt on" if on else "tilt off")
        self.tell = done


class DoublePower(unittest.TestCase):
    def press(self, *times, dark=False, key=g.KEY_POWER):
        p, later = Fake(), []
        d = g.DoublePower(p, lambda ms, f: later.append(f))
        for t in times:
            t, k = t if isinstance(t, tuple) else (t, key)
            d.key(k, 1, t)
            d.key(k, 0, t + 0.05)
        p.dark = dark
        for f in later:
            self.assertIs(f(), False)
        return p.done

    def test_times(self):
        once = ["keep", "camera", "keep", "keep"]
        self.assertEqual(self.press(10, 10.25), once)
        self.assertEqual(self.press(10, 10.35), [])                     # one press after the other: locks as always
        self.assertEqual(self.press(10), [])
        self.assertEqual(self.press(10, 11, 11.2), once)                # the second and third
        self.assertEqual(self.press(10, 10.2, 10.4), once)              # only once
        self.assertEqual(self.press(10, 10.2, 10.4, 10.6).count("camera"), 2)
        self.assertEqual(self.press(10, (10.1, 114), 10.2), [])         # volume key in between
        self.assertEqual(self.press(10, 9.9), [])                       # clock set back

    def test_from_the_dark(self):
        self.assertEqual(self.press(10, 10.2, dark=True), ["keep", "camera", "keep", "wake", "keep"])


class Ringing(unittest.TestCase):
    def setUp(self):
        self.p = Fake()
        self.r = g.Ringing(self.p)

    def test_turned_over(self):
        self.r.call("/1", 3)
        self.assertEqual(self.p.done, ["tilt on"])
        for t in ("undefined", "face-up", "tilted-down", "vertical", "face-down", "face-down"):
            self.p.tell(t)
        self.assertEqual(self.p.done, ["tilt on", "quiet"])
        self.r.call("/1", 4)
        self.assertEqual(self.p.done[2:], ["tilt off"])

    def test_already_on_its_face(self):
        self.r.call("/1", 3)
        for t in ("face-down", "face-down"):
            self.r.position(t)
        self.assertNotIn("quiet", self.p.done)
        for t in ("tilted-down", "face-down"):          # picked up and put back
            self.r.position(t)
        self.assertIn("quiet", self.p.done)

    def test_not_ringing(self):
        self.r.position("face-down")
        self.r.silence("key")
        for state in (1, 2, 4, 6, 7):                   # dialing, talking, waiting, ended
            self.r.call("/1", state)
        self.assertEqual(self.p.done, [])

    def test_key(self):
        self.r.call("/1", 3)
        self.r.silence("key")
        self.assertEqual(self.p.done, ["tilt on", "quiet"])

    def test_switched_off(self):
        r = g.Ringing(self.p, flip=False)
        r.call("/1", 3)
        self.assertEqual(self.p.done, [])


class KeepUnlocked(unittest.TestCase):
    """the call that PowerDevil of the fork understands"""
    XML = """<node><interface name="org.kde.Solid.PowerManagement.Actions.DPMS">
    <method name="keepUnlocked"><arg type="b" direction="out"/></method></interface></node>"""

    def test_call(self):
        bus = Gio.TestDBus.new(Gio.TestDBusFlags.NONE)
        bus.up()
        self.addCleanup(bus.stop)
        fl = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        v, w = [Gio.DBusConnection.new_for_address_sync(bus.get_bus_address(), fl, None, None) for _ in range(2)]
        calls = []
        w.register_object("/org/kde/Solid/PowerManagement/Actions/DPMS", Gio.DBusNodeInfo.new_for_xml(self.XML).interfaces[0],
                          lambda c, s, p, i, m, a, r: (calls.append(m), r.return_value(GLib.Variant("(b)", (True,)))), None, None)
        phone = g.Phone(v, v)

        def settle():
            c, e = GLib.MainContext.default(), time.monotonic() + 0.2
            while time.monotonic() < e:
                c.iteration(False) or time.sleep(0.005)
        phone.keep_unlocked()           # no PowerDevil, or one without the call: nothing happens
        settle()
        self.assertEqual(calls, [])
        w.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName", GLib.Variant("(su)", (g.POWER, 0)), None, 0, 2000, None)
        phone.keep_unlocked()
        settle()
        self.assertEqual(calls, ["keepUnlocked"])


class Bus(unittest.TestCase):
    XML = """<node><interface name="org.oriole.Tilt"><method name="Claim"/><method name="Release"/></interface>
    <interface name="net.hadess.SensorProxy"><property name="AccelerometerTilt" type="s" access="read"/></interface></node>"""

    def test_from_the_signals(self):
        bus = Gio.TestDBus.new(Gio.TestDBusFlags.NONE)
        bus.up()
        self.addCleanup(bus.stop)
        fl = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        v, w = [Gio.DBusConnection.new_for_address_sync(bus.get_bus_address(), fl, None, None) for _ in range(2)]
        claims, now = [], ["face-up"]
        for i in Gio.DBusNodeInfo.new_for_xml(self.XML).interfaces:
            w.register_object(g.SENSORS_PATH, i, lambda c, s, p, i, m, a, r: (claims.append(m), r.return_value(None)),
                              lambda *a: GLib.Variant("s", now[0]), None)
        for n in (g.MM, g.SENSORS, g.KEYS):
            w.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName", GLib.Variant("(su)", (n, 0)), None, 0, 2000, None)
        phone, commands = g.Phone(v, v), []
        streams = [{"index": 7, "properties": {"application.process.binary": "kde-telephony-daemon"}},
                   {"index": 8, "properties": {"application.process.binary": "firefox"}}, {"index": 9}]
        phone.run = lambda *a: (commands.append(a), json.dumps(streams) if a[0] == "pactl" else "")[1]
        g.follow_calls(v, g.Ringing(phone))

        def settle(s=0.2):
            c, e = GLib.MainContext.default(), time.monotonic() + s
            while time.monotonic() < e:
                c.iteration(False) or time.sleep(0.005)

        def state(new):
            w.emit_signal(None, "/call/0", g.CALL, "StateChanged", GLib.Variant("(iiu)", (0, new, 0)))

        def lie(t):
            now[0] = t
            w.emit_signal(None, g.SENSORS_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                          GLib.Variant("(sa{sv}as)", (g.SENSORS, {"AccelerometerTilt": GLib.Variant("s", t)}, [])))
        settle()
        state(3)
        settle()
        self.assertEqual(claims, ["Claim"])
        lie("vertical")
        lie("face-down")
        settle()
        self.assertEqual(commands[1:], [("pacmd", "kill-sink-input", "7")])
        w.emit_signal(None, g.KEYS_PATH, g.KEYS, "RingingSilenced", None)
        settle()
        self.assertEqual(len(commands), 4)
        w.emit_signal(None, "/m", g.VOICE, "CallDeleted", GLib.Variant("(o)", ("/call/0",)))
        settle()
        self.assertEqual(claims, ["Claim", "Release"])


if __name__ == "__main__":
    unittest.main()
