PREFIX ?= /usr
DESTDIR ?=
LIBDIR = $(DESTDIR)$(PREFIX)/lib/oriole-plasma
UNITDIR = $(DESTDIR)$(PREFIX)/lib/systemd/user/plasma-kwin_wayland.service.d

install:
	install -Dm755 -t $(LIBDIR) src/oriole-alarm src/oriole-brightness-default src/oriole-gestures src/oriole-lock-on-login
	install -Dm755 -t $(DESTDIR)$(PREFIX)/bin src/oriole-apps src/oriole-dav
	install -Dm644 udev/72-oriole-gestures.rules $(DESTDIR)$(PREFIX)/lib/udev/rules.d/72-oriole-gestures.rules
	install -Dm644 config/kwinrc $(DESTDIR)/etc/xdg/kwinrc
	install -Dm644 config/50_kdeconnect.nft $(DESTDIR)/etc/nftables.d/50_kdeconnect.nft
	install -Dm644 systemd/plasma-kwin_wayland-oriole.conf $(UNITDIR)/50-oriole.conf
	install -Dm644 -t $(DESTDIR)$(PREFIX)/lib/systemd/user systemd/oriole-alarm.service systemd/oriole-gestures.service systemd/oriole-dav.service systemd/oriole-dav.timer
	mkdir -p $(DESTDIR)$(PREFIX)/lib/systemd/user/graphical-session.target.wants
	ln -sf ../oriole-alarm.service $(DESTDIR)$(PREFIX)/lib/systemd/user/graphical-session.target.wants/oriole-alarm.service
	ln -sf ../oriole-gestures.service $(DESTDIR)$(PREFIX)/lib/systemd/user/graphical-session.target.wants/oriole-gestures.service

check:
	python3 -W ignore tests/test_alarm.py
	python3 -W ignore tests/test_apps.py
	python3 -W ignore tests/test_dav.py
	python3 -W ignore tests/test_gestures.py
	python3 -W ignore tests/test_brightness_default.py
	python3 -W ignore tests/test_lock_on_login.py

.PHONY: install check
