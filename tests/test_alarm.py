#!/usr/bin/env python3
"""Tests for oriole-alarm against a made-up phone: nothing makes a sound."""
import importlib.machinery
import importlib.util
import os
import unittest

H = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("alarm", H + "/../src/oriole-alarm")
alarm = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(alarm)
alarm.log = lambda *_: None
A, T = ("/Alarms/a", alarm.ALARM), ("/Timers/t", alarm.TIMER)


class FakePhone:
    def __init__(self, dark=True, refuse=0, sound=("speaker", True, [20000, 20000])):
        self.on, self.refuse, self.out = not dark, refuse, sound
        self.props, self.locks, self.cookies, self.dismissed = {}, 0, 0, []

    def ring(self, key, on=True, minutes=2):
        self.props[key[0]] = {"ringing": on, "ringDuration": minutes}

    def get(self, path, iface, prop):
        return self.props.get(path, {}).get(prop)

    def dismiss(self, path, iface):
        self.dismissed.append(path)

    def lock(self):
        if self.refuse:
            self.refuse -= 1
            return None
        self.locks += 1
        return 7

    def unlock(self, fd):
        assert fd == 7
        self.locks -= 1

    def keep_bright(self):
        self.cookies += 1
        return 0                # a valid cookie

    def let_dim(self, cookie):
        self.cookies -= 1

    def bright(self):
        return self.on

    def screen(self, on):
        self.on = on

    def sound(self):
        return self.out

    def set_sound(self, *s):
        self.out = s


class Alarm(unittest.TestCase):
    def ringing(self, key=A, loud=True, **kw):
        p = FakePhone(**kw)
        r = alarm.Ringing(p, loud)
        p.ring(key)
        r.changed(*key, 0)
        r.tick(0.5)
        return p, r

    def as_before(self, p):
        self.assertEqual((p.locks, p.cookies, p.out), (0, 0, ("speaker", True, [20000, 20000])))

    def test_awake_bright_audible_until_dismissed(self):
        p, r = self.ringing()
        self.assertEqual((p.locks, p.cookies, p.on), (1, 1, True))
        self.assertEqual(p.out, ("speaker", False, [alarm.AUDIBLE] * 2))
        p.ring(A, False)
        r.changed(*A, 40)
        self.as_before(p)
        self.assertTrue(p.on)                   # the user is there
        self.assertFalse(r.tick(41))

    def test_no_answer(self):
        """KClock still says ringing after the tone has ended"""
        p, r = self.ringing()
        self.assertTrue(r.tick(119))
        self.assertFalse(r.tick(120))
        self.as_before(p)
        self.assertFalse(p.on)
        p.ring(A, False)
        r.changed(*A, 9999)                     # dismissed in the morning
        self.as_before(p)

    def test_screen_was_on(self):
        p, r = self.ringing(dark=False)
        r.tick(120)
        self.assertTrue(p.on)

    def test_lock_refused_right_after_waking(self):
        p, r = self.ringing(refuse=4)
        self.assertEqual(p.locks, 0)
        for i in range(6):
            r.tick(1 + i / 2)
        self.assertEqual(p.locks, 1)
        r.tick(120)
        self.as_before(p)

    def test_louder_volume_stays(self):
        p, r = self.ringing(sound=("speaker", False, [60000]))
        self.assertEqual(p.out, ("speaker", False, [60000]))
        r.tick(120)
        self.assertEqual(p.out, ("speaker", False, [60000]))

    def test_change_by_the_user_stays(self):
        for own in (("speaker", False, [50000, 50000]), ("speaker", True, [alarm.AUDIBLE] * 2), ("headset", False, [30000])):
            p, r = self.ringing()
            p.out = own
            r.tick(120)
            self.assertEqual(p.out, own)

    def test_volume_left_alone(self):
        p, r = self.ringing(loud=False)
        self.assertEqual(p.out, ("speaker", True, [20000, 20000]))

    def test_no_sound_output(self):
        p, r = self.ringing(sound=None)
        self.assertEqual(p.locks, 1)
        r.tick(120)
        self.assertEqual((p.locks, p.out), (0, None))

    def test_two_at_once(self):
        p, r = self.ringing()
        p.ring(T)
        r.changed(*T, 10)
        self.assertEqual((p.locks, p.cookies), (1, 1))
        self.assertTrue(r.tick(120))            # the timer goes on
        self.assertEqual(p.locks, 1)
        p.ring(T, False)
        r.changed(*T, 130)
        self.as_before(p)

    def test_timer_is_stopped(self):
        """its tone would start again at every wake-up"""
        p, r = self.ringing(T)
        self.assertTrue(r.tick(599))
        self.assertFalse(r.tick(600))
        self.assertEqual(p.dismissed, ["/Timers/t"])
        self.as_before(p)

    def test_other_signals(self):
        p = FakePhone()
        r = alarm.Ringing(p)
        r.changed(*A, 0)                        # not ringing, or KClock does not answer
        self.assertEqual((r.ends, p.locks, p.on), ({}, 0, False))


if __name__ == "__main__":
    unittest.main()
