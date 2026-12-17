INTERVAL ?= 3
UNIT := $(HOME)/.config/systemd/user/xkcd-wallpaper.service
EXT_UUID := xkcd-wallpaper@slop.local
EXT_DEST := $(HOME)/.local/share/gnome-shell/extensions/$(EXT_UUID)

.PHONY: install uninstall install-stepper uninstall-stepper next prev status preview sandbox

# Wallpaper service: starts now and at every login.
install:
	mkdir -p $(dir $(UNIT))
	sed -e 's|@DIR@|$(CURDIR)|' -e 's|@INTERVAL@|$(INTERVAL)|' xkcd-wallpaper.service.in > $(UNIT)
	systemctl --user daemon-reload
	systemctl --user enable --now xkcd-wallpaper.service
	systemctl --user restart xkcd-wallpaper.service

# Top bar stepper. Wayland only notices a new extension after you log out and back in,
# so if the shell doesn't know it yet, switch it on in settings for the next login.
install-stepper:
	mkdir -p $(dir $(EXT_DEST))
	ln -sfn $(CURDIR)/extension $(EXT_DEST)
	@gnome-extensions enable $(EXT_UUID) 2>/dev/null && echo "Stepper enabled." || \
		{ python3 xkcd_wallpaper.py enable-extension && \
		  echo "Stepper installed: it appears in the top bar after you log out and back in."; }

uninstall-stepper:
	-gnome-extensions disable $(EXT_UUID)
	rm -f $(EXT_DEST)

uninstall: uninstall-stepper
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

sandbox:
	dev/sandbox.sh
