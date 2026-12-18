PREFIX ?= /usr
DESTDIR ?=
LIBDIR = $(DESTDIR)$(PREFIX)/lib/oriole-plasma
UNITDIR = $(DESTDIR)$(PREFIX)/lib/systemd/user/plasma-kwin_wayland.service.d

install:
	install -Dm755 -t $(LIBDIR) src/oriole-brightness-default
	install -Dm644 config/kwinrc $(DESTDIR)/etc/xdg/kwinrc
	install -Dm644 systemd/plasma-kwin_wayland-oriole.conf $(UNITDIR)/50-oriole.conf

check:
	python3 -W ignore tests/test_brightness_default.py

.PHONY: install check
