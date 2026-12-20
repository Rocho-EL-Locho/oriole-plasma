# Changelog

## 1.2.0 (2026-12-20)

- New: `50_kdeconnect.nft` lets KDE Connect (TCP and UDP 1714-1764) and mDNS (UDP 5353) in on Wi-Fi. Without a rule the
  postmarketOS firewall dropped them: KDE Connect peers retried about twice a second and woke the phone from deep sleep
  every time, and pairing from a desktop did not work. Never on mobile data.

## 1.1.0 (2026-12-18)

- New: `oriole-lock-on-login` runs before KWin and stops the second PIN prompt after a login at the greeter
  (phrog): it sets `LockOnStart=false` for the user when greetd opened the session without automatic login. Sessions
  without a password keep the lock right after start; a value set by the user is kept.

## 1.0.0 (2026-12-18)

First release as a separate repository. Before, the files lived in the device package of the main project (r72).

- Renamed: `oriole-helligkeit-vorgabe` is now `oriole-brightness-default`, installed to
  `/usr/lib/oriole-plasma/` (was `/usr/lib/oriole/`); the systemd drop-in points there.
- Behaviour unchanged. Requires `oriole-sensors` (for `ambient_light.py`).
