# xkcd wallpaper

Turns a long xkcd comic (default: [3338, "Internet Friends"](https://xkcd.com/3338))
into a GNOME wallpaper that pages through it, one screenful every few minutes.

- The comic is cut into rows of panels; tall stretches of art with no gutter are
  cut at their emptiest line.
- Each monitor gets consecutive rows in newspaper columns, at about 1.2x the size
  on xkcd.com (3 columns on a 1440p screen, 2 on 1080p).
- Monitors read left to right: the rightmost shows the current page, each one to
  its left the page just before. Plugging in or removing a monitor redraws within
  a couple of seconds.
- A small grey footer credits the comic and shows which rows are on screen.
- An optional top bar stepper (`‹ 2/4 ›`) steps pages by click or scroll. Any manual
  step gives that page a full interval before the next automatic flip.

## Use

    make install            # user service: starts now and at every login (INTERVAL=5 make install for 5 minutes)
    make install-stepper    # top bar stepper (a GNOME Shell extension; shows after your next login)
    make next / make prev   # step a page by hand
    make status
    make uninstall          # remove both and put your old wallpaper back
    make sandbox            # test the stepper in a throwaway headless GNOME Shell

Other options: `python3 xkcd_wallpaper.py --help` (`--comic N` for another comic,
`--zoom` for bigger or smaller panels; set them in the service's ExecStart).
`python3 xkcd_wallpaper.py preview out.png --monitors 1920x1080+0+205,2560x1440+1920+0`
renders a page without touching the wallpaper.

Needs python3 with Pillow, numpy and PyGObject (all in Ubuntu's defaults).
Files: comic cache in `~/.cache/xkcd-wallpaper`, the current image in
`~/.local/share/xkcd-wallpaper`, position in `~/.local/state/xkcd-wallpaper`.

xkcd is by Randall Munroe, CC BY-NC 2.5.
