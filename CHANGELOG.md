# Changelog

## 1.4.0 (2026-12-31)

- New: `oriole-gestures`. Power key twice opens the camera, without locking the phone in between (needs `powerdevil`
  r103); tried on the phone, also locked, with the screen off and with a single press. Turning the ringing phone over ends the ringtone
  (needs `oriole-sensors` 1.1.0). The volume keys now silence Plasma's dialer too, until now only GNOME Calls. **The ringtone part is not
  tried on the phone yet.**
- New: `oriole-apps` chooses Plasma's set of apps for calls, messages, contacts and appointments and copies the messages of Chatty to
  Spacebar. Tried with the real databases of Chatty 0.8.9 and Spacebar 6.8.4 on a PC, **not on the phone yet**.
- New: `oriole-dav` syncs contacts and calendars with a CardDAV/CalDAV server through vdirsyncer. Tried against Radicale on a PC,
  **not on the phone yet**.
- New dependencies: `py3-evdev`, `py3-phonenumbers`, `vdirsyncer`.

## 1.3.0 (2026-12-22)

- New: `oriole-alarm` keeps the phone awake while an alarm or timer of KClock rings. KClock woke the phone from deep sleep on time,
  but after 31 s PowerDevil put it back to sleep in the middle of the ringing, and the screen stayed dark. Now it rings for the
  time set in the alarm with the screen on, then the screen goes off and the phone sleeps again. Checked on the phone from deep
  sleep, on the cable: ringing to the end, and dismissed after 20 s.
- Like on Android an alarm sounds on a muted phone too: the default output is unmuted and raised to at least 60 % while it rings.
  Checked with an output without a speaker, not yet by ear. Off with `ORIOLE_ALARM_SOUND=off`.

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
