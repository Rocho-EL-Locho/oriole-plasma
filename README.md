# oriole-plasma

Plasma Mobile settings for the Google Pixel 6 (`oriole`, Tensor gs101) on Linux.

Part of the unofficial [Pixel 6 port of Nura (formerly postmarketOS)](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial). Issues go to the main project.

> [!IMPORTANT]
> Code and text in this repository were written largely with AI (Claude). Nura and postmarketOS
> [do not accept AI-generated contributions](https://docs.nura.eco/policies-and-processes/development/ai-policy.html):
> do not submit anything from here to them, not even in parts or rewritten, and do not ask them for help with it.
> This is not an official project of Nura, postmarketOS or Google.

## What it sets

| File | Installed to | Purpose |
|---|---|---|
| `src/oriole-brightness-default` | `/usr/lib/oriole-plasma/` | Writes Android's auto-brightness curve as KWin's starting curve and switches automatic brightness on. |
| `systemd/plasma-kwin_wayland-oriole.conf` | `/usr/lib/systemd/user/plasma-kwin_wayland.service.d/50-oriole.conf` | Runs the script above before KWin starts (`ExecStartPre=-`, so a failure never stops KWin). |
| `src/oriole-lock-on-login` | `/usr/lib/oriole-plasma/` | After a login at the greeter, Plasma does not lock again right away (`LockOnStart=false` for the user). Runs before KWin from the same drop-in. |
| `src/oriole-alarm` with `systemd/oriole-alarm.service` | `/usr/lib/oriole-plasma/`, `/usr/lib/systemd/user/` | While an alarm or timer of KClock rings: no sleep, screen on, sound not muted. |
| `src/oriole-gestures` with `systemd/oriole-gestures.service`, `udev/72-oriole-gestures.rules` | `/usr/lib/oriole-plasma/`, `/usr/lib/systemd/user/`, `/usr/lib/udev/rules.d/` | Power key twice: camera. Turning the ringing phone over: silence. |
| `src/oriole-apps` | `/usr/bin/` | One set of apps for calls, messages, contacts and appointments (nothing happens until you run it). |
| `src/oriole-dav` with `systemd/oriole-dav.{service,timer}` | `/usr/bin/`, `/usr/lib/systemd/user/` | Contacts and calendars in step with a CardDAV/CalDAV server (nothing happens until you set it up). |
| `config/kwinrc` | `/etc/xdg/kwinrc` | `DoubleTapWakeup=false`. |
| `config/50_kdeconnect.nft` | `/etc/nftables.d/50_kdeconnect.nft` | Lets KDE Connect (ports 1714-1764) and mDNS in on Wi-Fi. |

- **Alarms keep ringing.** KClock wakes the phone from deep sleep, but PowerDevil sends it back to sleep 30 s later if nobody
  touches it, in the middle of the ringing, and the screen stays dark. `oriole-alarm` follows KClock over D-Bus and holds a sleep
  lock until the alarm is dismissed or its ringing time is over. Like on Android an alarm also sounds on a muted phone:
  the default output is unmuted and raised to at least 60 % and set back afterwards, unless the user changed it meanwhile.
  A timer is dismissed after 10 minutes, because KClock would repeat its tone forever.
- **Gestures**: pressing the power key twice within 0.3 s opens the camera, as on Android. On a locked
  phone it is there after unlocking; it does not open above the lock screen, because it would show the photos to everyone.
  Turning the ringing phone onto its face ends the ringtone, the call goes on; the accelerometer only runs while it rings. The
  volume keys end the ringtone of Plasma's dialer too. **These two are not tried on the phone yet.**
- **One set of apps**, **not tried on the phone yet**: GNOME's and Plasma's apps are installed side by side, keep contacts in different
  places, and Chatty and Spacebar both take text messages from the modem. `oriole-apps plasma` copies the messages of Chatty to
  Spacebar and hides GNOME's apps in Plasma, for your user only; in Phosh everything stays. `oriole-apps undo` takes it back.
  Dialer, Spacebar, Phonebook, Calindori and KClock were chosen because the first three share one folder of contacts, and of the
  calendars only Calindori wakes the phone for a reminder.
- **Contacts and calendars from a server**, tried against Radicale on a PC, **not on the phone yet**: `oriole-dav setup URL USER` syncs
  with vdirsyncer, in both directions, once an hour while the phone is awake. It never wakes the phone. If the same entry changed on
  both sides, the server wins. If everything is suddenly gone on one side, nothing is deleted on the other.
- **KDE Connect through the firewall.** postmarketOS drops every incoming connection without its own rule, and there was
  none for KDE Connect. Paired desktops and phones then never reached the phone; they retried about twice a second, and
  every attempt woke the phone from deep sleep (about 190 mA instead of a few dozen with Wi-Fi kept on in sleep).
  Answers to the phone's own mDNS queries were dropped too. The rule only applies to Wi-Fi, never to mobile data.
- **Brightness curve.** KWin starts with "always 100 %" and only learns from the brightness slider. The script enters the
  curve of the stock Android image (lux to nits, mapped linearly onto the panel steps 4...2047) for the connector
  `DSI-1` in `~/.config/kwinoutputconfig.json`, but only while KWin's default is still there. A learned curve and a
  later switch-off by the user stay untouched. Above 500 nits the sun mode (HBM) begins; oriole-sensors switches it on.
- **One PIN prompt.** postmarketOS ships `/etc/xdg/kscreenlockerrc` with `LockOnStart=true`, because it expects Plasma
  Mobile to start without a login screen. With the greeter phrog in front, the PIN was asked twice: at phrog, then at
  Plasma's lock screen. If the session was opened by greetd and no greetd configuration logs in automatically
  (`[initial_session]`), the script sets `LockOnStart=false` in `~/.config/kscreenlockerrc`. The lock screen after display
  off and resume is unchanged. If a session starts without a password, a value written by the script is removed again,
  so the lock right after start applies. A value set by the user is never touched.
- **Proximity sensor.** With double-tap wakeup enabled, KWin would keep the proximity sensor running whenever the screen
  is dark (protection against double taps in a pocket). Double tap does not wake the phone anyway, because the touch panel
  is off while the screen is dark, so the setting is turned off.

## Undo

- Brightness: delete `autoBrightnessCurve` in `~/.config/kwinoutputconfig.json` and log in again (the starting value is
  then written again).
- Lock right after login: `kwriteconfig6 --file kscreenlockerrc --group Daemon --key LockOnStart --type bool true`
  (a value set by the user is kept).
- Alarms as KClock alone does them: `systemctl --user mask --now oriole-alarm`. Only without touching the volume: a drop-in with
  `Environment=ORIOLE_ALARM_SOUND=off`.
- Gestures: `systemctl --user mask --now oriole-gestures`, or only one of them with a drop-in: `Environment=ORIOLE_DOUBLE_POWER=off`,
  `Environment=ORIOLE_FLIP=off`.
- Set of apps: `oriole-apps undo`. Server: `oriole-dav off`.
- To stop the two scripts before KWin for good, remove the drop-in `50-oriole.conf`.

## Requirements

[oriole-sensors](https://github.com/Rocho-EL-Locho/oriole-sensors) (provides `ambient_light.py` in `/usr/lib/oriole-sensors`, the light and proximity data and, for turning the phone over, `org.oriole.Tilt`),
`py3-evdev` and `pulseaudio-utils` for the gestures, `py3-phonenumbers` for `oriole-apps`, `vdirsyncer` for `oriole-dav`.

## Install and test

```
make check
make install DESTDIR=/tmp/pkg
```

`make check` finds `ambient_light.py` through `ORIOLE_SENSORS` (default `/usr/lib/oriole-sensors`).

## Documentation (German)

- [Automatic brightness](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/main/docs/e/2026-12-16-automatische-helligkeit.md)
- [Back gesture and other Plasma Mobile behaviour](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/main/docs/bedienung/2026-12-14-zurueck-geste.md)

## License

GPL-3.0-or-later, see `LICENSE`.
