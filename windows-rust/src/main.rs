#![cfg_attr(not(test), windows_subsystem = "windows")]
use config::*;
use serde_json::Value;
use std::{
    mem::{size_of, zeroed},
    ptr::{null, null_mut},
    sync::{
        atomic::{AtomicU32, AtomicUsize, Ordering},
        mpsc::{self, Sender},
    },
    time::Instant,
};
use ui::*;
use windows_sys::Win32::{
    Foundation::*,
    Graphics::Gdi::*,
    System::{LibraryLoader::GetModuleHandleW, Threading::*},
    UI::{Controls::*, HiDpi::*, Input::KeyboardAndMouse::*, Shell::*, WindowsAndMessaging::*},
};
mod audio;
mod capture;
#[cfg(test)]
mod checks;
mod config;
mod middle;
mod paint;
mod service;
mod ui;
const CLASS: &str = "Shiyu.Rust.Main";
const TRAY: u32 = WM_APP + 1;
const ACTION: u32 = WM_APP + 2;
const MOUSE: u32 = WM_APP + 3;
const WAKE: u32 = WM_APP + 4;
const LAYOUT: u32 = WM_APP + 5;
const TIMER: u32 = WM_APP + 6;
const REFRESH: u32 = WM_APP + 7;
const RESTORE_TRAY: u32 = WM_APP + 8;
const MIDDLE: u32 = WM_APP + 9;
const TRAY_ID: u32 = 1;
const OPEN_MENU: usize = 14;
static TASKBAR_CREATED: AtomicU32 = AtomicU32::new(0);
static ROOT: AtomicUsize = AtomicUsize::new(0);
fn w(s: &str) -> Vec<u16> {
    s.encode_utf16().chain([0]).collect()
}
unsafe fn post(msg: u32, wp: usize, lp: isize) {
    let h = ROOT.load(Ordering::Relaxed) as HWND;
    if !h.is_null() {
        PostMessageW(h, msg, wp, lp);
    }
}
unsafe extern "system" fn hook(n: i32, wp: usize, lp: isize) -> isize {
    if n >= 0
        && matches!(
            wp as u32,
            WM_MBUTTONDOWN
                | WM_MBUTTONUP
                | WM_LBUTTONDOWN
                | WM_RBUTTONDOWN
                | WM_MOUSEWHEEL
                | WM_MOUSEHWHEEL
        )
    {
        let event = &*(lp as *const MSLLHOOKSTRUCT);
        let consumed = middle::intercept(ROOT.load(Ordering::Relaxed) as HWND, wp as u32, event);
        if matches!(wp as u32, WM_LBUTTONDOWN | WM_RBUTTONDOWN | WM_MBUTTONDOWN)
            && !middle::is_replay(event)
        {
            let p = event.pt;
            post(
                MOUSE,
                wp,
                ((p.x as u32 as usize) | ((p.y as usize) << 32)) as isize,
            )
        }
        if consumed {
            return 1;
        }
    }
    CallNextHookEx(null_mut(), n, wp, lp)
}
unsafe extern "system" fn proc_win(h: HWND, msg: u32, wp: usize, lp: isize) -> isize {
    let kind = GetWindowLongPtrW(h, GWLP_USERDATA);
    match msg {
        // Sent shell callbacks bypass GetMessage. Dispatch posted callbacks here too.
        // Defer opening the modal menu until the shell callback has returned.
        TRAY if kind == 1 => {
            let event = lp as u32;
            let icon = if event >> 16 == 0 {
                wp as u32
            } else {
                event >> 16
            };
            if icon == TRAY_ID {
                match event & 0xffff {
                    WM_RBUTTONUP | WM_CONTEXTMENU => post(ACTION, OPEN_MENU, h as _),
                    WM_LBUTTONDBLCLK => post(ACTION, 12, h as _),
                    _ => {}
                }
            }
            return 0;
        }
        v if kind == 1 && v >= 0xc000 && v == TASKBAR_CREATED.load(Ordering::Relaxed) => {
            post(RESTORE_TRAY, 0, 0);
            return 0;
        }
        WM_CLOSE => {
            post(ACTION, 0, h as _);
            return 0;
        }
        WM_COMMAND => {
            post(ACTION, wp, h as _);
            return 0;
        }
        WM_TIMER => {
            post(TIMER, wp, h as _);
            return 0;
        }
        WM_SIZE if kind != 0 && wp != SIZE_MINIMIZED as usize => {
            post(LAYOUT, 0, h as _);
            return 0;
        }
        WM_SETTINGCHANGE | WM_THEMECHANGED => post(REFRESH, 0, 0),
        WM_DPICHANGED => {
            let r = *(lp as *const RECT);
            SetWindowPos(
                h,
                null_mut(),
                r.left,
                r.top,
                r.right - r.left,
                r.bottom - r.top,
                SWP_NOACTIVATE | SWP_NOZORDER,
            );
            post(LAYOUT, 0, h as _);
            return 0;
        }
        WM_GETMINMAXINFO if kind == 1 => {
            let s = scale(h);
            (*(lp as *mut MINMAXINFO)).ptMinTrackSize = POINT {
                x: (496. * s) as _,
                y: (420. * s) as _,
            };
            return 0;
        }
        WM_MOUSEACTIVATE if kind == 2 => return MA_NOACTIVATE as _,
        WM_LBUTTONDOWN if kind == 2 => {
            ReleaseCapture();
            SendMessageW(h, WM_NCLBUTTONDOWN, HTCAPTION as _, 0);
            return 0;
        }
        WM_ERASEBKGND => return 1,
        WM_MEASUREITEM if lp != 0 => {
            (*(lp as *mut MEASUREITEMSTRUCT)).itemHeight = (22. * scale(h)) as _;
            return 1;
        }
        WM_PRINTCLIENT => {
            let mut r = zeroed();
            GetClientRect(h, &mut r);
            let _ = paint::background(h, wp as HDC, r, scale(h), kind as usize);
            return 0;
        }
        WM_PAINT => {
            let mut ps = zeroed();
            let dc = BeginPaint(h, &mut ps);
            let mut r = zeroed();
            GetClientRect(h, &mut r);
            if r.right > 0
                && r.bottom > 0
                && paint::background(h, dc, r, scale(h), kind as usize).is_err()
            {
                FillRect(dc, &r, GetSysColorBrush(COLOR_WINDOW));
            }
            EndPaint(h, &ps);
            return 0;
        }
        WM_DRAWITEM if lp != 0 => {
            if paint::button(&*(lp as *const DRAWITEMSTRUCT), scale(h)).is_ok() {
                return 1;
            }
        }
        WM_CTLCOLOREDIT | WM_CTLCOLORLISTBOX | WM_CTLCOLORSTATIC => {
            let dc = wp as HDC;
            let bg = paint::rgb(paint::card());
            SetTextColor(dc, paint::rgb(paint::ink()));
            SetBkColor(dc, bg);
            SetDCBrushColor(dc, bg);
            return GetStockObject(DC_BRUSH) as _;
        }
        _ => {}
    }
    DefWindowProcW(h, msg, wp, lp)
}
unsafe fn tray(h: HWND, op: u32) -> bool {
    let mut data: NOTIFYICONDATAW = zeroed();
    data.cbSize = size_of::<NOTIFYICONDATAW>() as _;
    data.hWnd = h;
    data.uID = TRAY_ID;
    data.uFlags = NIF_ICON | NIF_TIP | NIF_MESSAGE;
    data.uCallbackMessage = TRAY;
    data.hIcon = LoadIconW(GetModuleHandleW(null()), 1 as _);
    let tip = w("拾语 Shiyu · 划词翻译与朗读");
    data.szTip[..tip.len()].copy_from_slice(&tip);
    Shell_NotifyIconW(op, &data) != 0
}
unsafe fn menu(h: HWND, enabled: bool) -> Option<usize> {
    let popup = CreatePopupMenu();
    if popup.is_null() {
        return None;
    }
    for (id, t) in [
        (10, "启用划词翻译"),
        (11, "手动翻译"),
        (12, "设置…"),
        (13, "退出拾语"),
    ] {
        AppendMenuW(
            popup,
            if id == 10 && enabled { MF_CHECKED } else { 0 },
            id,
            w(t).as_ptr(),
        );
    }
    let mut pt = zeroed();
    GetCursorPos(&mut pt);
    SetForegroundWindow(h);
    let command = TrackPopupMenu(
        popup,
        TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY,
        pt.x,
        pt.y,
        0,
        h,
        null(),
    );
    PostMessageW(h, WM_NULL, 0, 0);
    DestroyMenu(popup);
    (10..=13).contains(&command).then_some(command as usize)
}
enum Event {
    Captured(u64, Result<String, String>),
    Translated(u64, Result<String, String>),
    Spoken(u64, Result<String, String>),
}
struct App {
    manual: HWND,
    popup: HWND,
    settings: HWND,
    cfg: Value,
    path: std::path::PathBuf,
    load_error: Option<String>,
    tx: Sender<Event>,
    enabled: bool,
    tray: bool,
    point: POINT,
    target: usize,
    triggered: Option<Instant>,
    capture: bool,
    trans: Option<service::Cancel>,
    request: u64,
    sink: HWND,
    model: String,
    source: String,
    spoken: Option<service::Cancel>,
    generation: u64,
    voice: (HWND, i32),
    popup_model: Option<String>,
}
unsafe fn notify(tx: &Sender<Event>, event: Event) {
    if tx.send(event).is_ok() {
        post(WAKE, 0, 0)
    }
}
impl App {
    unsafe fn new(tx: Sender<Event>, smoke: bool) -> Self {
        let (source, path) = if smoke { Default::default() } else { paths() };
        let (cfg, load_error) = if smoke {
            (defaults(), None)
        } else {
            match read(&source) {
                Ok(v) => (v, None),
                Err(e) => (defaults(), Some(e)),
            }
        };
        paint::DARK.set(dark());
        let manual = create(1);
        ROOT.store(manual as _, Ordering::Relaxed);
        let mut app = Self {
            manual,
            popup: create(2),
            settings: create(3),
            cfg,
            path,
            load_error,
            tx,
            enabled: true,
            tray: false,
            point: zeroed(),
            target: 0,
            triggered: None,
            capture: false,
            trans: None,
            request: 0,
            sink: null_mut(),
            model: String::new(),
            source: String::new(),
            spoken: None,
            generation: 0,
            voice: (null_mut(), 0),
            popup_model: None,
        };
        app.refresh();
        app
    }
    unsafe fn refresh(&mut self) {
        middle::configure(
            self.enabled,
            number(&self.cfg, "/hook/long_press_ms") as u32,
        );
        let font = number(&self.cfg, "/popup/font_size");
        for h in [self.manual, self.popup, self.settings] {
            layout(h, font)
        }
        set(
            self.manual,
            100,
            &format!("原文  →  {}", string(&self.cfg, "/target_language")),
        );
        if IsWindowVisible(self.popup) != 0 {
            position(self.popup, &self.cfg, self.point)
        }
    }
    unsafe fn open(&mut self, h: HWND) {
        if h == self.settings && IsWindowVisible(h) == 0 {
            load(h, &self.cfg);
            if let Some(e) = &self.load_error {
                set(h, 232, e)
            }
        }
        ShowWindow(h, SW_RESTORE);
        SetForegroundWindow(h);
        SetFocus(GetDlgItem(
            h,
            if h == self.manual { 101 } else { PROVIDER_ID },
        ));
    }
    unsafe fn cancel(&mut self) {
        self.request += 1;
        self.trans = None;
        self.capture = false;
        KillTimer(self.manual, 3);
        if self.sink == self.manual {
            self.busy(false)
        }
        self.sink = null_mut()
    }
    unsafe fn hide(&mut self, h: HWND) {
        if self.sink == h {
            self.cancel();
            if h == self.manual {
                self.result(h, "", false)
            }
        }
        if self.voice.0 == h {
            self.stop()
        }
        if h == self.popup {
            KillTimer(h, 2);
        }
        if h == self.manual && !self.tray {
            PostQuitMessage(0)
        }
        ShowWindow(h, SW_HIDE);
        if [self.manual, self.settings, self.popup]
            .iter()
            .all(|v| IsWindowVisible(*v) == 0)
        {
            paint::release()
        }
    }
    unsafe fn countdown(&self) {
        let s = number(&self.cfg, "/popup/auto_close_seconds");
        KillTimer(self.popup, 2);
        if s > 0
            && self.voice.0 != self.popup
            && IsWindowVisible(self.popup) != 0
            && self.sink != self.popup
        {
            SetTimer(self.popup, 2, (s * 1000) as _, None);
        }
    }
    unsafe fn result(&mut self, h: HWND, t: &str, ok: bool) {
        set(h, 106, t);
        show(h, 106, !t.is_empty());
        update_scrollbar(h, 106);
        redraw(h);
        set(h, 109, if ok { &self.model } else { "" });
        show(h, 108, ok);
        show(h, 107, ok);
        if h == self.popup {
            show(h, 104, ok);
            position(h, &self.cfg, self.point);
            self.countdown()
        }
    }
    unsafe fn error(&mut self, h: HWND, t: &str) {
        if h == self.popup {
            set(h, 101, "拾语 Shiyu");
        }
        self.result(h, t, false)
    }
    unsafe fn busy(&self, on: bool) {
        set(self.manual, 105, if on { "翻译中" } else { "翻译" });
        EnableWindow(GetDlgItem(self.manual, 105), (!on) as _);
    }
    unsafe fn translate(&mut self, h: HWND, t: String) {
        if self.trans.is_some() || self.capture {
            if h == self.manual {
                set(h, 109, "请等待上次翻译完成")
            }
            return;
        }
        if self.voice.0 == h {
            self.stop()
        }
        if t.trim().is_empty() {
            self.error(h, "请输入要翻译的文本");
            return;
        }
        let provider = Provider::selected(&self.cfg);
        if let Err(e) = provider.check_key(&self.cfg) {
            self.error(h, e);
            return;
        }
        if t.trim().chars().count() > 5000 {
            self.error(h, "文本过长，最多 5000 字");
            return;
        }
        self.sink = h;
        self.request += 1;
        let n = self.request;
        let tx = self.tx.clone();
        self.model = provider.model(&self.cfg).to_owned();
        if h == self.popup {
            self.source = t.clone();
            let mut excerpt = t.chars().take(90).collect::<String>();
            if excerpt.len() < t.len() {
                excerpt.push('…')
            }
            set(h, 101, &excerpt);
        } else {
            self.busy(true)
        }
        self.result(h, "翻译中…", false);
        self.trans = Some(service::run(self.cfg.clone(), t, None, move |r| {
            notify(&tx, Event::Translated(n, r))
        }));
    }
    unsafe fn stop(&mut self) {
        self.generation += 1;
        self.spoken = None;
        let (h, id) = self.voice;
        self.voice = (null_mut(), 0);
        if !h.is_null() {
            set(
                h,
                id,
                match id {
                    104 => "朗读原文",
                    107 => "朗读译文",
                    _ => "试听",
                },
            );
            if h == self.popup {
                if let Some(model) = self.popup_model.take() {
                    set(h, 109, &model)
                }
                self.countdown()
            }
        }
    }
    unsafe fn speak(&mut self, h: HWND, id: i32) {
        let same = self.voice == (h, id);
        self.stop();
        if same {
            return;
        }
        let mut cfg = self.cfg.clone();
        let (t, lang) = match id {
            224 | 225 => {
                cfg = match draft(h, &cfg, true) {
                    Ok(v) => v,
                    Err(e) => {
                        set(h, 232, &e);
                        return;
                    }
                };
                if id == 224 {
                    ("你好，欢迎使用豆包语音朗读。".into(), "zh")
                } else {
                    (
                        "Hello. This is a preview of the English voice.".into(),
                        "en",
                    )
                }
            }
            104 if h == self.popup => (self.source.clone(), ""),
            104 => (value(h, 101), ""),
            _ => (value(h, 106), ""),
        };
        if t.is_empty() {
            if h == self.manual {
                set(h, 109, "请先输入要朗读的文本")
            }
            return;
        }
        let voice = service::Voice::select(&cfg, &t, lang);
        self.voice = (h, id);
        set(h, id, "停止");
        if h == self.popup {
            KillTimer(h, 2);
            self.popup_model = Some(value(h, 109));
            set(h, 109, voice.name);
        }
        let tx = self.tx.clone();
        let n = self.generation;
        self.spoken = Some(service::run(cfg, t, Some(voice), move |r| {
            notify(&tx, Event::Spoken(n, r))
        }));
    }
    unsafe fn event(&mut self, event: Event) {
        match event {
            Event::Captured(n, r) if n == self.request && self.capture => {
                self.capture = false;
                KillTimer(self.manual, 3);
                self.sink = null_mut();
                if self.enabled && GetForegroundWindow() as usize == self.target {
                    match r {
                        Ok(t) => self.translate(self.popup, t),
                        Err(e) => self.error(self.popup, &e),
                    }
                }
            }
            Event::Translated(n, r) if self.request == n && !self.sink.is_null() => {
                let h = self.sink;
                self.cancel();
                match r {
                    Ok(t) => self.result(h, &t, true),
                    Err(e) => self.error(h, &e),
                }
            }
            Event::Spoken(n, r) if n == self.generation => {
                let (h, _) = self.voice;
                self.stop();
                if let Err(e) = r {
                    if h == self.settings {
                        set(h, 232, &e)
                    } else if h == self.popup {
                        set(h, 101, &e)
                    } else {
                        set(h, 109, &e)
                    }
                }
            }
            _ => {}
        }
    }
    unsafe fn action(&mut self, h: HWND, wp: usize) {
        let id = (wp & 0xffff) as i32;
        let notice = (wp >> 16) as u32;
        if notice != 0 {
            if h == self.settings
                && id == PROVIDER_ID
                && matches!(notice, CBN_SELCHANGE | CBN_CLOSEUP)
            {
                if self.load_error.is_none() {
                    set(h, 232, "");
                }
                tab(h, false);
            }
            if id == 101 && h == self.manual {
                if notice == EN_CHANGE {
                    if self.voice == (h, 104) {
                        self.stop()
                    }
                    if self.sink == h {
                        self.cancel();
                        self.result(h, "", false)
                    }
                    update_scrollbar(h, 101);
                    set(
                        h,
                        102,
                        &format!("{} / 5000", text(GetDlgItem(h, 101)).chars().count()),
                    );
                } else {
                    InvalidateRect(h, null(), 0);
                }
            }
            return;
        }
        match id {
            0 | 110 | 231 => self.hide(h),
            10 => {
                self.enabled = !self.enabled;
                middle::configure(
                    self.enabled,
                    number(&self.cfg, "/hook/long_press_ms") as u32,
                );
                if !self.enabled {
                    KillTimer(self.manual, 1);
                    self.hide(self.popup)
                }
            }
            11 => self.open(self.manual),
            12 => self.open(self.settings),
            13 => PostQuitMessage(0),
            103 => {
                if self.voice.0 == h {
                    self.stop()
                }
                if self.sink == h {
                    self.cancel()
                }
                set(h, 101, "");
                set(h, 102, "0 / 5000");
                self.result(h, "", false);
                SetFocus(GetDlgItem(h, 101));
            }
            105 => self.translate(h, value(h, 101)),
            104 | 107 | 224 | 225 => self.speak(h, id),
            108 => {
                if capture::copy(h, &text(GetDlgItem(h, 106))) {
                    set(h, 108, "已复制")
                } else {
                    set(h, 108, "失败")
                }
                SetTimer(h, 4, 1200, None);
            }
            200 | 201 => tab(h, id == 201),
            230 => {
                if self.load_error.is_some() {
                    set(h, 232, "配置文件损坏，请先备份并修复原文件");
                    return;
                }
                match draft(h, &self.cfg, false).and_then(|v| {
                    save(&self.path, &v, true)?;
                    Ok(v)
                }) {
                    Ok(v) => {
                        self.stop();
                        self.hide(h);
                        self.cfg = v;
                        self.refresh();
                        self.countdown();
                    }
                    Err(e) => set(h, 232, &e),
                }
            }
            _ => {}
        }
    }
    unsafe fn mouse(&mut self, msg: u32, p: POINT) {
        if msg == WM_MBUTTONDOWN && (self.capture || self.trans.is_some()) {
            return;
        }
        if matches!(msg, WM_LBUTTONDOWN | WM_RBUTTONDOWN) && self.capture {
            self.cancel()
        }
        if IsWindowVisible(self.popup) != 0 {
            let mut r = zeroed();
            GetWindowRect(self.popup, &mut r);
            if PtInRect(&r, p) == 0 {
                self.hide(self.popup)
            }
        }
    }
    unsafe fn gesture(&mut self, event: middle::Gesture) {
        match event {
            middle::Gesture::Click(target, at, time) => middle::replay(target, at, time),
            middle::Gesture::Translate(target, origin) => {
                if !self.enabled
                    || target.is_null()
                    || target != GetForegroundWindow()
                    || self.capture
                    || self.trans.is_some()
                {
                    return;
                }
                if self
                    .triggered
                    .is_some_and(|t| t.elapsed().as_millis() < 400)
                {
                    return;
                }
                self.triggered = Some(Instant::now());
                self.target = target as usize;
                self.point = origin;
                if let Err(e) = Provider::selected(&self.cfg).check_key(&self.cfg) {
                    self.error(self.popup, e);
                    return;
                }
                self.hide(self.popup);
                self.capture = true;
                self.request += 1;
                self.sink = self.popup;
                let (target, n, tx) = (self.target, self.request, self.tx.clone());
                SetTimer(self.manual, 3, 1100, None);
                std::thread::spawn(move || {
                    notify(&tx, Event::Captured(n, capture::capture(target)))
                });
            }
        }
    }
    unsafe fn timer(&mut self, h: HWND, id: usize) {
        KillTimer(h, id);
        match id {
            1 => {
                if let Some(event) = middle::timeout(h) {
                    self.gesture(event)
                }
            }
            2 if self.voice.0 != h && self.sink != h => self.hide(h),
            3 if self.capture => {
                self.cancel();
                self.error(self.popup, "获取选区超时，请使用手动翻译")
            }
            4 => set(h, 108, "复制"),
            _ => {}
        }
    }
}
unsafe fn message(s: &str) {
    MessageBoxW(
        null_mut(),
        w(s).as_ptr(),
        w("拾语 Shiyu").as_ptr(),
        MB_OK | MB_ICONINFORMATION,
    );
}
unsafe fn register() {
    let mut wc: WNDCLASSW = zeroed();
    wc.hInstance = GetModuleHandleW(null());
    wc.lpfnWndProc = Some(proc_win);
    wc.hCursor = LoadCursorW(null_mut(), IDC_ARROW);
    wc.hIcon = LoadIconW(wc.hInstance, 1 as _);
    let name = w(CLASS);
    wc.lpszClassName = name.as_ptr();
    RegisterClassW(&wc);
}
unsafe fn run() {
    let smoke = std::env::args().any(|a| a == "--smoke-test");
    let mutex = if smoke {
        null_mut()
    } else {
        let m = CreateMutexW(
            null(),
            0,
            w(r"Global\fanyi-app-single-instance-mutex").as_ptr(),
        );
        if m.is_null() || GetLastError() == ERROR_ALREADY_EXISTS {
            message("拾语已在运行，请查看系统托盘。");
            return;
        }
        m
    };
    register();
    let (tx, rx) = mpsc::channel();
    let mut a = App::new(tx, smoke);
    if smoke {
        load(a.settings, &a.cfg);
        assert!(draft(a.settings, &a.cfg, false).is_ok());
        set(a.manual, 101, "Good morning!");
        a.result(a.manual, "早上好！", true);
        assert_eq!(value(a.manual, 106), "早上好！");
        for h in [a.manual, a.settings, a.popup] {
            // Hidden windows on a noninteractive desktop may have no drawable screen DC.
            let mut r: RECT = zeroed();
            GetClientRect(h, &mut r);
            let dc = CreateCompatibleDC(null_mut());
            let bitmap = CreateBitmap(r.right, r.bottom, 1, 32, null());
            let prev = SelectObject(dc, bitmap);
            let result =
                paint::background(h, dc, r, scale(h), GetWindowLongPtrW(h, GWLP_USERDATA) as _);
            SelectObject(dc, prev);
            DeleteObject(bitmap);
            DeleteDC(dc);
            if let Err(err) = result {
                paint::release();
                std::process::exit(err.code().0)
            }
        }
        for h in [a.manual, a.popup, a.settings] {
            DestroyWindow(h);
        }
        paint::release();
        return;
    }
    TASKBAR_CREATED.store(
        RegisterWindowMessageW(w("TaskbarCreated").as_ptr()),
        Ordering::Relaxed,
    );
    a.tray = tray(a.manual, NIM_ADD);
    let listener = SetWindowsHookExW(WH_MOUSE_LL, Some(hook), GetModuleHandleW(null()), 0);
    if !a.tray {
        button_menu(a.manual);
        a.open(a.manual)
    }
    if Provider::selected(&a.cfg).check_key(&a.cfg).is_err() {
        a.open(a.settings);
        if a.load_error.is_none() {
            set(
                a.settings,
                232,
                "请选择翻译服务并填写对应的 API Key，朗读可单独设置。",
            )
        }
    }
    if listener.is_null() {
        message("未能监听中键，仍可使用手动翻译。")
    }
    let mut msg: MSG = zeroed();
    while GetMessageW(&mut msg, null_mut(), 0, 0) > 0 {
        let wp = msg.wParam;
        let lp = msg.lParam;
        if msg.hwnd == a.manual {
            match msg.message {
                WAKE => {
                    for e in rx.try_iter() {
                        a.event(e)
                    }
                    continue;
                }
                MIDDLE => {
                    if let Some(event) = middle::next() {
                        a.gesture(event)
                    }
                    continue;
                }
                MOUSE => {
                    a.mouse(
                        wp as _,
                        POINT {
                            x: lp as _,
                            y: (lp >> 32) as _,
                        },
                    );
                    continue;
                }
                ACTION => {
                    if wp == OPEN_MENU {
                        if let Some(command) = menu(a.manual, a.enabled) {
                            a.action(a.manual, command);
                        }
                    } else {
                        a.action(lp as _, wp)
                    }
                    continue;
                }
                LAYOUT => {
                    layout(lp as _, number(&a.cfg, "/popup/font_size"));
                    continue;
                }
                TIMER => {
                    a.timer(lp as _, wp);
                    continue;
                }
                REFRESH => {
                    paint::DARK.set(dark());
                    a.refresh();
                    continue;
                }
                RESTORE_TRAY => {
                    a.tray = tray(a.manual, NIM_ADD);
                    if !a.tray {
                        if GetDlgItem(a.manual, OPEN_MENU as i32).is_null() {
                            button_menu(a.manual)
                        }
                        a.open(a.manual)
                    }
                    continue;
                }
                _ => {}
            }
        }
        if msg.message == WM_KEYDOWN {
            let root = GetAncestor(msg.hwnd, GA_ROOT);
            if wp == VK_ESCAPE as usize {
                if root == a.settings
                    && [
                        PROVIDER_ID,
                        211,
                        OPENAI_MODEL_ID,
                        212,
                        213,
                        218,
                        221,
                        222,
                        223,
                    ]
                    .iter()
                    .any(|id| SendDlgItemMessageW(root, *id, CB_GETDROPPEDSTATE, 0, 0) != 0)
                {
                    DispatchMessageW(&msg);
                    continue;
                }
                a.hide(root);
                continue;
            }
            if wp == VK_RETURN as usize && root == a.manual && GetKeyState(VK_CONTROL as i32) < 0 {
                if lp & (1 << 30) == 0 {
                    a.action(a.manual, 105)
                }
                continue;
            }
            if wp == VK_TAB as usize && IsDialogMessageW(root, &msg) != 0 {
                continue;
            }
        }
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    a.cancel();
    a.stop();
    UnhookWindowsHookEx(listener);
    tray(a.manual, NIM_DELETE);
    for h in [a.manual, a.popup, a.settings] {
        DestroyWindow(h);
    }
    paint::release();
    CloseHandle(mutex);
}
unsafe fn button_menu(h: HWND) {
    add(h, OPEN_MENU as i32, "BUTTON", "菜单", BS_OWNERDRAW as _);
    post(LAYOUT, 0, h as _);
}
fn main() {
    unsafe { run() }
}
