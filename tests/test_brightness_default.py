#!/usr/bin/env python3
"""Tests for oriole-brightness-default (Android's brightness curve as the starting value for KWin). Needs ambient_light.py
from the repository oriole-sensors: ORIOLE_SENSORS=<checkout>/src, default /usr/lib/oriole-sensors, else
~/Projekte/oriole/oriole-sensors/src."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import unittest

H = os.path.dirname(os.path.abspath(__file__))
CANDIDATES = [os.environ.get("ORIOLE_SENSORS", "/usr/lib/oriole-sensors"),
              os.path.expanduser("~/Projekte/oriole/oriole-sensors/src")]
for c in CANDIDATES:
    if os.path.exists(os.path.join(c, "ambient_light.py")):
        sys.path.insert(0, c)
        break
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("default", H + "/../src/oriole-brightness-default")
default = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(default)


class Default(unittest.TestCase):
    def test_curve(self):
        k = default.curve()
        self.assertEqual(k[0], [0, round((4 + 3.139054775 / 498 * 2043 - 1) / 2046, 4)])
        self.assertEqual(k[-1], [6417, 1.0])                # 500 nits between 5000 and 10000 lux
        self.assertEqual(k, sorted(k))
        self.assertEqual(sorted({h for _, h in k}), [h for _, h in k])      # strictly rising, otherwise KWin drops points

    def test_apply(self):
        with tempfile.TemporaryDirectory() as d:
            p = d + "/k.json"

            def write(**o):
                with open(p, "w") as f:
                    json.dump([{"name": "outputs", "data": [dict(connectorName="DSI-1", brightness=0.04, **o),
                                                            {"connectorName": "DP-1"}]}, {"name": "setups", "data": []}], f)

            def read():
                with open(p) as f:
                    return json.load(f)[0]["data"]
            for old in ({"autoBrightnessCurve": [[0, 1]], "automaticBrightness": False}, {}):
                write(**old)
                os.chmod(p, 0o600)
                self.assertTrue(default.apply(p))
                a, b = read()
                self.assertEqual((a["autoBrightnessCurve"], a["automaticBrightness"], a["brightness"]), (default.curve(), True, 0.04))
                self.assertEqual(b, {"connectorName": "DP-1"})
                self.assertEqual(os.stat(p).st_mode & 0o777, 0o600)
                self.assertFalse(default.apply(p))      # nothing to do the second time
            write(autoBrightnessCurve=[[0, 0.2], [100, 1]], automaticBrightness=False)
            self.assertFalse(default.apply(p))          # learned curve and the user's choice stay


if __name__ == "__main__":
    unittest.main()
