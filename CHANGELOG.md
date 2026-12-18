# Changelog

## 1.0.0 (2026-12-18)

First release as a separate repository. Before, the files lived in the device package of the main project (r72).

- Renamed: `oriole-helligkeit-vorgabe` is now `oriole-brightness-default`, installed to
  `/usr/lib/oriole-plasma/` (was `/usr/lib/oriole/`); the systemd drop-in points there.
- Behaviour unchanged. Requires `oriole-sensors` (for `ambient_light.py`).
