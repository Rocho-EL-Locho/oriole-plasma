#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for oriole-dav against a Radicale server on this computer (needs vdirsyncer and radicale, otherwise only the parts without
them run). Everything is made up; KDE's config programs and Calindori's service are replaced."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
import urllib.request
from unittest import mock

H = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
PORT = 5939
HAVE = bool(shutil.which("vdirsyncer") and shutil.which("radicale"))
CARD = "BEGIN:VCARD\r\nVERSION:3.0\r\nUID:%s\r\nFN:%s\r\nTEL:+491710000001\r\nEND:VCARD\r\n"
EVENT = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nBEGIN:VEVENT\r\nUID:%s\r\nDTSTAMP:20270101T000000Z\r\nDTSTART:20270102T100000Z\r\nSUMMARY:%s\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"


class Dav(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = t.name
        os.environ["HOME"] = t.name
        for v in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):
            os.environ.pop(v, None)
        loader = importlib.machinery.SourceFileLoader("dav", H + "/../src/oriole-dav")
        self.m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(self.m)
        real, self.ran, self.kde = self.m.run, [], {}

        def run(*a, **k):
            if a[0] == "kreadconfig6":
                return subprocess.CompletedProcess(a, 0, self.kde.get((a[4], a[6]), "") + "\n", "")
            if a[0] == "kwriteconfig6":
                self.kde[a[4], a[6]] = a[-1]
            if a[0] in ("kwriteconfig6", "dbus-send", "systemctl"):
                self.ran.append(a)
                return subprocess.CompletedProcess(a, 0, "active\n", "")
            return real(*a, **k)
        self.m.run = run

    def go(self, *a, password="secret"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch("getpass.getpass", lambda *_: password):
            r = self.m.main(list(a))
        return r, out.getvalue()

    def test_only_encrypted(self):
        for url in ("http://dav.example/", "dav.example", "http://localhost.evil.example/", "ftp://x"):
            self.assertEqual(self.go("setup", url, "me")[0], 1, url)
        self.assertFalse(os.path.exists(self.m.CONFIG))

    def lock(self, refusals):
        """a systemd-inhibit that is refused some times first, as by logind right after waking up"""
        count, state = self.home + "/count", self.home + "/state"
        open(count, "w").close()
        script = self.home + "/inhibit"
        with open(script, "w") as f:
            f.write("#!/bin/sh\necho >> %s\n[ $(wc -l < %s) -gt %d ] || exit 1\necho held > %s\n\"$@\"\necho released > %s\n"
                    % (count, count, refusals, state, state))
        os.chmod(script, 0o700)
        self.m.INHIBIT[0:self.m.INHIBIT.index("sh")] = [script]
        self.m.LOCK_PAUSE = 0.01
        self.m.write(self.m.VDIRSYNCER, "x")
        seen = []

        def held():
            if not os.path.exists(state):
                return "none"
            with open(state) as f:
                return f.read().strip()

        def vdirsyncer(*a, **k):
            seen.append(held())
            return subprocess.CompletedProcess(a, 0, "", "")
        self.m.vdirsyncer = vdirsyncer
        r, out = self.go("sync")
        return r, seen, held(), out

    def test_awake_while_syncing(self):
        """the timer usually fires in the moment the phone wakes up, when logind does not give a lock yet"""
        for refusals in (0, 3):
            self.setUp()
            self.assertEqual(self.lock(refusals)[:3], (0, ["held"], "released"), refusals)

    def test_syncs_without_a_lock(self):
        r, seen, _, out = self.lock(10 ** 6)
        self.assertEqual((r, seen), (0, ["none"]))
        self.assertIn("without", out)
        self.setUp()
        self.m.INHIBIT[0] = "/nonexistent"
        self.m.LOCK_PAUSE = 0.01
        self.m.write(self.m.VDIRSYNCER, "x")
        self.m.vdirsyncer = lambda *a, **k: subprocess.CompletedProcess(a, 0, "", "")
        self.assertEqual(self.go("sync")[0], 0)

    def test_quotes_in_the_name(self):
        t = self.m.config('https://x/"\n[storage evil]', 'a"b', "book", ["c"])
        self.assertIn('username = "a\\"b"', t)
        self.assertNotIn("\n[storage evil]", t)

    def test_names_from_the_server(self):
        bad = ["../../.config/autostart/x", "..", ".", "/etc/x", "a;b", "a\\b", ".hidden", "", " x ", "n" * 300, "a:b", "a_b"]
        names = [self.m.local(n) for n in bad]
        for n in names:
            self.assertRegex(n, r"^[\w -]{1,80}$")
            self.assertEqual(os.path.dirname(os.path.realpath(self.m.CALENDARS + "/" + n + ".ics")), os.path.realpath(self.m.CALENDARS))
        self.assertEqual(len(set(names)), len(bad))
        self.assertEqual([self.m.local(n) for n in ("work", "Müll 2027", "a-b_c")], ["work", "Müll 2027", "a-b_c"])
        line = next(x for x in self.m.config("https://x/", "me", None, ["../x"]).split("\n") if x.startswith("collections"))
        safe = self.m.local("../x")
        self.assertEqual(line, 'collections = [["%s", "%s", "../x"]]' % (safe, safe))

    # ---- with a server
    def server(self, *collections):
        d = self.home + "/server"
        os.makedirs(d)
        with open(d + "/users", "w") as f:
            f.write("me:secret\n")
        p = subprocess.Popen(["radicale", "--server-hosts", "localhost:%d" % PORT, "--auth-type", "htpasswd", "--auth-htpasswd-filename", d + "/users",
                              "--auth-htpasswd-encryption", "plain", "--auth-delay", "0", "--storage-filesystem-folder", d + "/data"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (p.terminate(), p.wait()))
        for _ in range(100):
            try:
                urllib.request.urlopen("http://localhost:%d/.web/" % PORT, timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        for name, kind in collections:
            body = ('<mkcol xmlns="DAV:"><set><prop><resourcetype><collection/><%s xmlns="%s"/></resourcetype></prop></set></mkcol>' % (
                ("addressbook", "urn:ietf:params:xml:ns:carddav") if kind == "book" else ("calendar", "urn:ietf:params:xml:ns:caldav")))
            self.http("MKCOL", "/me/%s/" % urllib.parse.quote(name), body)
        return "http://localhost:%d/" % PORT

    def http(self, method, path, body=None):
        import base64
        kind = {"BEGIN:VCA": "text/calendar" if body and "VEVENT" in body else "text/vcard"}.get((body or "")[:9], "text/xml")
        q = urllib.request.Request("http://localhost:%d%s" % (PORT, path), method=method, data=body.encode() if body else None, headers={
            "Authorization": "Basic " + base64.b64encode(b"me:secret").decode(), "Content-Type": kind})
        with urllib.request.urlopen(q, timeout=5) as r:
            return r.read().decode()

    def cards(self):
        d = self.home + "/.local/share/kpeoplevcard/own"
        return {f: open(d + "/" + f).read() for f in os.listdir(d) if f.endswith(".vcard")}

    @unittest.skipUnless(HAVE, "vdirsyncer or radicale is missing")
    def test_both_directions(self):
        url = self.server(("people", "book"), ("private", "calendar"), ("work", "calendar"))
        self.http("PUT", "/me/people/a.vcf", CARD % ("a", "Alice"))
        self.http("PUT", "/me/work/e.ics", EVENT % ("e", "Meeting"))
        own = self.home + "/.local/share/kpeoplevcard/own"
        os.makedirs(own)
        with open(own + "/contact1.vcard", "w") as f:
            f.write(CARD % ("b", "Bob"))
        self.kde["general", "calendars"] = "personal;private"
        r, out = self.go("setup", url, "me")
        self.assertEqual(r, 0, out)
        self.assertIn("Address book: people. Calendars: private, work.", out)
        self.assertEqual(sorted(x.split("FN:")[1].split("\n")[0].strip() for x in self.cards().values()), ["Alice", "Bob"])
        self.assertIn("FN:Bob", self.http("GET", "/me/people/"))
        self.assertEqual(os.listdir(self.home + "/.local/share/oriole-dav/before-first-sync/own"), ["contact1.vcard"])
        self.assertEqual(os.stat(self.m.PASSWORD).st_mode & 0o777, 0o600)
        self.assertNotIn("secret", open(self.m.VDIRSYNCER).read() + out)
        # Calindori: under other names than its own calendars, its service started anew once
        self.assertEqual(self.kde["general", "externalCalendars"], "private (server);work")
        self.assertIn("SUMMARY:Meeting", open(self.kde["work", "file"]).read())
        calls = [a[-1] for a in self.ran if a[0] == "dbus-send"]
        self.assertEqual(calls, ["org.kde.calindac.quit", "org.kde.calindac.scheduleAlarmCheck"])
        self.assertIn(("systemctl", "--user", "enable", "--now", "oriole-dav.timer"), self.ran)
        self.assertIn("2 contacts, 2 calendars. Syncs once an hour.", self.go("status")[1])
        # changes on both sides, deletion on the phone
        self.http("PUT", "/me/people/a.vcf", CARD % ("a", "Alice Server"))
        for name, text in self.cards().items():
            with open(own + "/" + name, "w") as f:
                f.write(text.replace("Alice", "Alice Phone"))
            if "Bob" in text:
                os.unlink(own + "/" + name)
        with open(self.kde["work", "file"], "w") as f:
            f.write((EVENT % ("e", "Meeting later")).replace("END:VCALENDAR", (EVENT % ("n", "New")).split("PRODID:x\r\n")[1]))
        self.ran.clear()
        self.assertEqual(self.go("sync")[0], 0)
        self.assertEqual([x.split("FN:")[1].split("\n")[0].strip() for x in self.cards().values()], ["Alice Server"])      # the server wins
        self.assertNotIn("Bob", self.http("GET", "/me/people/"))
        on_server = self.http("GET", "/me/work/")
        self.assertIn("Meeting later", on_server)
        self.assertIn("SUMMARY:New", on_server)
        self.assertEqual([a[-1] for a in self.ran], ["org.kde.calindac.scheduleAlarmCheck"])
        # everything gone on the phone: not a wish to delete everything on the server
        for name in self.cards():
            os.unlink(own + "/" + name)
        r, out = self.go("sync")
        self.assertEqual(r, 1)
        self.assertIn("Alice Server", self.http("GET", "/me/people/"))
        self.assertEqual(self.go("off")[0], 0)
        self.assertFalse(os.path.exists(self.m.PASSWORD))
        self.assertTrue(os.path.exists(self.kde["work", "file"]))
        self.assertEqual(self.go("sync")[0], 1)
        # set up again: takes back what is on the server
        self.assertEqual(self.go("setup", url, "me")[0], 0)
        self.assertEqual(len(self.cards()), 1)

    @unittest.skipUnless(HAVE, "vdirsyncer or radicale is missing")
    def test_strange_name_with_a_server(self):
        url = self.server(("Home; work & more", "calendar"))
        self.http("PUT", "/me/%s/e.ics" % urllib.parse.quote("Home; work & more"), EVENT % ("e", "Meeting"))
        r, out = self.go("setup", url, "me")
        self.assertEqual(r, 0, out)
        name = self.m.local("Home; work & more")
        self.assertEqual(self.kde["general", "externalCalendars"], name)
        with open(self.kde[name, "file"]) as f:
            self.assertIn("SUMMARY:Meeting", f.read())
        self.assertEqual(os.listdir(self.m.CALENDARS), [name + ".ics"])

    @unittest.skipUnless(HAVE, "vdirsyncer or radicale is missing")
    def test_wrong_password_and_several_books(self):
        url = self.server(("one", "book"), ("two", "book"))
        r, out = self.go("setup", url, "me", password="wrong")
        self.assertEqual((r, os.path.exists(self.m.CONFIG)), (1, False), out)
        self.assertNotIn("wrong", out)
        r, out = self.go("setup", url, "me")
        self.assertEqual(r, 1)
        self.assertIn("choose one with --book: one, two", out)
        self.assertIn("only: one, two", self.go("setup", url, "me", "--book", "three")[1])
        r, out = self.go("setup", url, "me", "--book", "two", "--no-calendars")
        self.assertEqual(r, 0, out)
        self.assertIn("Already set up", self.go("setup", url, "me", "--book", "one")[1])


if __name__ == "__main__":
    unittest.main()
