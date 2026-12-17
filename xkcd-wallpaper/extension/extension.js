import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Gio from 'gi://Gio';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

Gio._promisify(Gio.Subprocess.prototype, 'communicate_utf8_async');

const STATE_FILE = GLib.build_filenamev([GLib.get_user_state_dir(), 'xkcd-wallpaper', 'state.json']);

// The extension folder is symlinked from the repo; the script sits one level up.
function scriptPath(extPath) {
    let dir = extPath;
    try {
        const target = GLib.file_read_link(extPath);
        dir = GLib.path_is_absolute(target) ? target : GLib.build_filenamev([GLib.path_get_dirname(extPath), target]);
    } catch {
        // Not a symlink: a copied install keeps the script beside it.
    }
    return GLib.build_filenamev([GLib.path_get_dirname(dir), 'xkcd_wallpaper.py']);
}

const Stepper = GObject.registerClass(
class Stepper extends PanelMenu.Button {
    _init(script) {
        super._init(0.5, 'xkcd wallpaper', true);
        this._script = script;
        this._busy = false;
        this._cancellable = new Gio.Cancellable();

        const box = new St.BoxLayout({style_class: 'xkcd-stepper', y_align: Clutter.ActorAlign.CENTER});
        this._prev = this._arrow('go-previous-symbolic', 'Previous comic page', -1);
        this._label = new St.Label({
            text: '–',
            style_class: 'xkcd-stepper-label',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._next = this._arrow('go-next-symbolic', 'Next comic page', 1);
        box.add_child(this._prev);
        box.add_child(this._label);
        box.add_child(this._next);
        this.add_child(box);
        this.accessible_name = 'xkcd wallpaper page';

        this.connect('scroll-event', (_actor, event) => {
            const dir = event.get_scroll_direction();
            if (dir === Clutter.ScrollDirection.UP || dir === Clutter.ScrollDirection.LEFT)
                this._step(-1);
            else if (dir === Clutter.ScrollDirection.DOWN || dir === Clutter.ScrollDirection.RIGHT)
                this._step(1);
            return Clutter.EVENT_STOP;
        });

        // Watching a file in a folder that doesn't exist yet would never fire.
        GLib.mkdir_with_parents(GLib.path_get_dirname(STATE_FILE), 0o755);
        this._monitor = Gio.File.new_for_path(STATE_FILE).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, null);
        this._monitor.connect('changed', () => this._refresh());
        this._refresh();
    }

    _arrow(icon, name, dir) {
        const button = new St.Button({
            style_class: 'xkcd-stepper-button',
            accessible_name: name,
            can_focus: true,
            child: new St.Icon({icon_name: icon}),
            y_align: Clutter.ActorAlign.CENTER,
        });
        button.connect('clicked', () => this._step(dir));
        return button;
    }

    _refresh() {
        let text = '–';
        try {
            const [, bytes] = GLib.file_get_contents(STATE_FILE);
            const state = JSON.parse(new TextDecoder().decode(bytes));
            if (state.page && state.pages)
                text = `${state.page}/${state.pages}`;
        } catch {
            // No state yet (the wallpaper service hasn't drawn a page).
        }
        this._label.text = text;
    }

    async _step(dir) {
        if (this._busy)
            return;
        this._busy = true;
        this._label.add_style_class_name('busy');
        try {
            const proc = Gio.Subprocess.new(
                ['python3', this._script, dir > 0 ? 'next' : 'prev'],
                Gio.SubprocessFlags.STDERR_PIPE);
            const [, stderr] = await proc.communicate_utf8_async(null, this._cancellable);
            if (!proc.get_successful()) {
                console.error(`xkcd-wallpaper: ${stderr}`);
                Main.notifyError('xkcd wallpaper', 'Could not change the page. Details are in the shell log.');
            }
        } catch (e) {
            if (!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                console.error(e, 'xkcd-wallpaper');
        } finally {
            this._busy = false;
            if (this._label) {
                this._label.remove_style_class_name('busy');
                this._refresh();
            }
        }
    }

    destroy() {
        this._cancellable.cancel();
        this._monitor.cancel();
        this._label = null;
        super.destroy();
    }
});

export default class XkcdWallpaperExtension extends Extension {
    enable() {
        this._stepper = new Stepper(scriptPath(this.path));
        Main.panel.addToStatusArea(this.uuid, this._stepper, 0, 'right');
    }

    disable() {
        this._stepper?.destroy();
        this._stepper = null;
    }
}
