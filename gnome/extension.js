import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';

const NAME = 'io.github.caojiafeng76.Fanyi';
const PATH = '/io/github/caojiafeng76/Fanyi';
const KEY = 'fanyi-translate-selection';
const bus = Gio.DBus.session;

function column() {
    const box = new St.BoxLayout();
    if ('orientation' in box)
        box.orientation = Clutter.Orientation.VERTICAL;
    else
        box.vertical = true;
    return box;
}

function button(parent, label, handler) {
    const b = new St.Button({label, style: 'font-size: 13px; padding: 6px 8px; border-radius: 9px; border: 1px solid rgba(255,255,255,0.23); background-color: rgba(95,169,195,0.17);'});
    b.connect('clicked', handler);
    parent.add_child(b);
    return b;
}

export default class Fanyi extends Extension {
    enable() {
        this._prefs = this.getSettings();
        this._system = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._theme = this._system.connect('changed::color-scheme', () => this._style());
        this._options = {};
        this._serial = 0;
        this._panel = new PanelMenu.Button(0, '拾语 Shiyu');
        this._panel.add_child(new St.Icon({gicon: new Gio.FileIcon({file: this.dir.get_child('shiyu-symbolic.svg')}), style_class: 'system-status-icon'}));
        this._panel.menu.addAction('手动翻译', () => this._call('manual'));
        this._panel.menu.addAction('设置', () => this._call('settings'));
        Main.panel.addToStatusArea(this.uuid, this._panel);

        // Record ownership only. Never fetch selection bytes in background.
        this._selection = global.display.get_selection();
        this._ownerChanged = this._selection.connect('owner-changed', (_, type, owner) => {
            if (type === Meta.SelectionType.PRIMARY) {
                this._serial++;
                this._window = owner ? global.display.focus_window : null;
            }
        });
        this._focus = global.display.connect('notify::focus-window', () => {
            this._serial++;
            this._window = null;
        });
        this._signal = bus.signal_subscribe(NAME, NAME, 'Update', PATH, null,
            Gio.DBusSignalFlags.NONE, (_, sender, path, iface, signal, params) => {
                if (sender === this._peer)
                    this._update(JSON.parse(params.deepUnpack()[0]));
            });
        this._watch = Gio.bus_watch_name_on_connection(bus, NAME, Gio.BusNameWatcherFlags.NONE,
            (_, name, owner) => {
                this._peer = owner;
                this._call('ready');
            }, () => {
                this._peer = null;
                this._close(false);
            });
        this._bind(true);
    }

    _bind(enabled) {
        if (this._bound)
            Main.wm.removeKeybinding(KEY);
        this._bound = false;
        if (enabled) {
            const action = Main.wm.addKeybinding(KEY, this._prefs, Meta.KeyBindingFlags.NONE,
                Shell.ActionMode.NORMAL, () => this._translate());
            this._bound = action !== Meta.KeyBindingAction.NONE;
            if (!this._bound)
                Main.notify('拾语 Shiyu', '快捷键注册失败，请在设置中更换组合键。');
        }
    }

    _call(cmd, text = '') {
        if (!this._peer) {
            if (cmd !== 'disconnect') {
                Gio.DesktopAppInfo.new('fanyi-app.desktop')?.launch([], null);
                Main.notify('拾语 Shiyu', '请等待主程序启动后重试。');
            }
            return;
        }
        bus.call(this._peer, PATH, NAME, 'Command',
            new GLib.Variant('(s)', [JSON.stringify({cmd, text, id: this._id})]),
            null, Gio.DBusCallFlags.NO_AUTO_START, 4000, null, (conn, res) => {
                try {
                    conn.call_finish(res);
                } catch {
                    if (this._panel)
                        Main.notify('拾语 Shiyu', '主程序连接失败，请重启拾语 Shiyu。');
                }
            });
    }

    _translate() {
        this._close();
        const serial = ++this._serial;
        if (!this._window || this._window !== global.display.focus_window) {
            this._call('translate');
            return;
        }
        St.Clipboard.get_default().get_text(St.ClipboardType.PRIMARY, (_, text) => {
            if (!this._panel || serial !== this._serial)
                return;
            const valid = this._window && this._window === global.display.focus_window &&
                text && text.trim() && text.length <= 32000;
            this._call('translate', valid ? text : '');
        });
    }

    _update(data) {
        if (data.kind === 'settings') {
            this._options = data.popup;
            this._prefs.set_strv(KEY, [data.binding]);
            this._bind(!data.paused);
            if (data.paused)
                this._close(false);
            return;
        }
        if (data.kind === 'loading' || (data.kind === 'error' && !this._id))
            this._open(data);
        if (!this._box || data.id !== this._id)
            return;
        if (data.kind === 'result') {
            this._result.text = data.result;
            this._buttons.result.show();
            this._copy.show();
            this._status.text = '';
        } else if (data.kind === 'speech') {
            this._playing = data.side;
            for (const side of ['source', 'result'])
                this._buttons[side].label = side === data.side ? '■ 停止' : side === 'source' ? '朗读原文' : '朗读译文';
        } else if (data.kind === 'error') {
            this._status.text = data.message;
        }
        this._timerReset();
    }

    _style() {
        if (!this._box)
            return;
        const dark = this._system.get_string('color-scheme') === 'prefer-dark';
        const start = dark ? '#172d42' : '#eef8ff';
        const end = dark ? '#143438' : '#dff9f3';
        const ink = dark ? '#e5f6ff' : '#17354a';
        const edge = dark ? 'rgba(193,241,255,0.26)' : 'rgba(255,255,255,0.92)';
        this._box.style = `padding: 14px; spacing: 10px; border-radius: 18px;
            border: 1px solid ${edge}; color: ${ink}; background-color: ${start};
            background-gradient-direction: horizontal; background-gradient-start: ${start};
            background-gradient-end: ${end}; font-size: ${this._options.font_size || 14}px;
            box-shadow: 0px 6px 20px rgba(10,47,70,0.18);`;
        if (this._source)
            this._source.style = dark ? 'color: #a4bfd0;' : 'color: #526d80;';
        this._box.opacity = Math.round(255 * (this._options.opacity || 0.95));
    }

    _open(data) {
        this._close(false);
        this._id = data.id;
        this._box = column();
        this._box.reactive = true;
        const head = new St.BoxLayout({style: 'spacing: 6px;'});
        this._box.add_child(head);
        this._grip = new St.Label({text: '拾语 Shiyu  ⠿', style: 'font-size: 13px; font-weight: bold;', reactive: true, x_expand: true});
        head.add_child(this._grip);
        button(head, '手动翻译', () => this._call('manual'));
        button(head, '设置', () => this._call('settings'));
        button(head, '×', () => this._close());

        const scroll = new St.ScrollView({style: 'max-height: 260px;'});
        scroll.set_policy(St.PolicyType.NEVER, St.PolicyType.AUTOMATIC);
        this._box.add_child(scroll);
        const body = column();
        scroll.set_child(body);
        const label = text => {
            const item = new St.Label({text});
            item.clutter_text.line_wrap = true;
            item.clutter_text.line_wrap_mode = 2;
            item.clutter_text.ellipsize = 0;
            body.add_child(item);
            return item;
        };
        this._source = label(data.source || '');
        this._style();
        this._result = label('');
        this._status = label('正在翻译…');
        const row = new St.BoxLayout({style: 'spacing: 6px;'});
        this._box.add_child(row);
        this._buttons = {
            source: button(row, '朗读原文', () => this._call('source')),
            result: button(row, '朗读译文', () => this._call('result')),
        };
        this._copy = button(row, '复制译文', () =>
            St.Clipboard.get_default().set_text(St.ClipboardType.CLIPBOARD, this._result.text));
        this._buttons.source.visible = !!data.source;
        this._buttons.result.hide();
        this._copy.hide();

        Main.layoutManager.addTopChrome(this._box);
        const [x, y] = global.get_pointer();
        const monitor = Main.layoutManager.currentMonitor;
        this._box.width = Math.min(monitor.width, Math.max(330, this._options.width || 380));
        this._box.set_position(Math.max(monitor.x, Math.min(x + 12, monitor.x + monitor.width - this._box.width)),
            Math.max(monitor.y + 32, Math.min(y + 12, monitor.y + monitor.height - 420)));
        this._capture = global.stage.connect('captured-event', (_, event) => this._handle(event));
    }

    _handle(event) {
        const type = event.type();
        if (type === Clutter.EventType.BUTTON_PRESS) {
            const [x, y] = event.get_coords();
            const actor = global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE, x, y);
            if (!actor || !this._box.contains(actor))
                this._close();
            else if (this._grip.contains(actor) || actor === this._grip) {
                this._drag = [x - this._box.x, y - this._box.y];
                this._timerReset();
                return Clutter.EVENT_STOP;
            }
        } else if (this._drag && type === Clutter.EventType.MOTION) {
            const [x, y] = event.get_coords();
            this._box.set_position(x - this._drag[0], y - this._drag[1]);
            return Clutter.EVENT_STOP;
        } else if (this._drag && type === Clutter.EventType.BUTTON_RELEASE) {
            this._drag = null;
            this._timerReset();
            return Clutter.EVENT_STOP;
        }
        return Clutter.EVENT_PROPAGATE;
    }

    _timerReset() {
        if (this._timer)
            GLib.Source.remove(this._timer);
        this._timer = 0;
        const seconds = this._options.auto_close_seconds ?? 8;
        if (this._box && !this._playing && !this._drag && seconds > 0)
            this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, seconds, () => {
                this._timer = 0;
                this._close();
                return GLib.SOURCE_REMOVE;
            });
    }

    _close(notify = true) {
        if (this._id && notify)
            this._call('close');
        this._id = '';
        this._drag = this._playing = null;
        if (this._capture)
            global.stage.disconnect(this._capture);
        this._capture = 0;
        this._box?.destroy();
        this._box = this._source = null;
        this._timerReset();
    }

    disable() {
        this._serial++;
        this._close();
        this._call('disconnect');
        this._bind(false);
        this._system.disconnect(this._theme);
        this._selection.disconnect(this._ownerChanged);
        global.display.disconnect(this._focus);
        this._window = null;
        bus.signal_unsubscribe(this._signal);
        Gio.bus_unwatch_name(this._watch);
        this._peer = null;
        this._panel.destroy();
        this._panel = null;
    }
}
