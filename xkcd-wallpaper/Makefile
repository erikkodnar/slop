INTERVAL ?= 3
UNIT := $(HOME)/.config/systemd/user/xkcd-wallpaper.service

.PHONY: install uninstall next prev status preview

install:
	mkdir -p $(dir $(UNIT))
	sed -e 's|@DIR@|$(CURDIR)|' -e 's|@INTERVAL@|$(INTERVAL)|' xkcd-wallpaper.service.in > $(UNIT)
	systemctl --user daemon-reload
	systemctl --user enable --now xkcd-wallpaper.service
	systemctl --user restart xkcd-wallpaper.service

uninstall:
	-systemctl --user disable --now xkcd-wallpaper.service
	python3 xkcd_wallpaper.py restore
	rm -f $(UNIT)
	systemctl --user daemon-reload

next:
	python3 xkcd_wallpaper.py next

prev:
	python3 xkcd_wallpaper.py prev

status:
	systemctl --user status xkcd-wallpaper.service --no-pager

preview:
	python3 xkcd_wallpaper.py preview preview.png
