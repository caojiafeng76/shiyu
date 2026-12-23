use super::*;
use serde_json::{json, Value};
use std::mem::{size_of, zeroed};
pub const PROVIDER_ID: i32 = 209;
pub const OPENAI_KEY_ID: i32 = 240;
pub const OPENAI_MODEL_ID: i32 = 241;
pub unsafe fn text(hwnd: HWND) -> String {
    let mut s = vec![0u16; GetWindowTextLengthW(hwnd) as usize + 1];
    let len = GetWindowTextW(hwnd, s.as_mut_ptr(), s.len() as i32);
    String::from_utf16_lossy(&s[..len as usize]).replace("\r\n", "\n")
}
pub unsafe fn set(h: HWND, id: i32, t: &str) {
    if id == 232 {
        show(h, id, !t.is_empty())
    }
    SetWindowTextW(
        GetDlgItem(h, id),
        w(&t.replace("\r\n", "\n").replace('\n', "\r\n")).as_ptr(),
    );
}
pub unsafe fn value(h: HWND, id: i32) -> String {
    text(GetDlgItem(h, id)).trim().into()
}
pub unsafe fn show(h: HWND, id: i32, on: bool) {
    ShowWindow(GetDlgItem(h, id), if on { SW_SHOWNA } else { SW_HIDE });
}
pub unsafe fn scale(h: HWND) -> f32 {
    GetDpiForWindow(h).max(96) as f32 / 96.
}
pub unsafe fn redraw(h: HWND) {
    RedrawWindow(h, null(), null_mut(), RDW_INVALIDATE | RDW_ALLCHILDREN);
}
pub unsafe fn resize(h: HWND, width: i32, height: i32) {
    let s = scale(h);
    let mut r = RECT {
        left: 0,
        top: 0,
        right: (width as f32 * s) as _,
        bottom: (height as f32 * s) as _,
    };
    AdjustWindowRectExForDpi(
        &mut r,
        GetWindowLongW(h, GWL_STYLE) as _,
        0,
        GetWindowLongW(h, GWL_EXSTYLE) as _,
        GetDpiForWindow(h),
    );
    let mut area: RECT = zeroed();
    SystemParametersInfoW(SPI_GETWORKAREA, 0, (&mut area as *mut RECT).cast(), 0);
    let width = (r.right - r.left).min(area.right - area.left);
    let height = (r.bottom - r.top).min(area.bottom - area.top);
    SetWindowPos(
        h,
        null_mut(),
        (area.right + area.left - width) / 2,
        (area.bottom + area.top - height) / 2,
        width,
        height,
        SWP_NOZORDER | SWP_NOACTIVATE,
    );
}
pub unsafe fn add(h: HWND, id: i32, class: &str, t: &str, style: u32) -> HWND {
    let ctrl = CreateWindowExW(
        0,
        w(class).as_ptr(),
        w(t).as_ptr(),
        WS_CHILD | WS_VISIBLE | style,
        0,
        0,
        0,
        0,
        h,
        id as _,
        GetModuleHandleW(null()),
        null(),
    );
    assert!(!ctrl.is_null(), "control {id} failed");
    ctrl
}
unsafe fn button(h: HWND, id: i32, t: &str) {
    add(h, id, "BUTTON", t, BS_OWNERDRAW as u32 | WS_TABSTOP);
}
unsafe fn combo(h: HWND, id: i32, options: &[&str], editable: bool) {
    let c = add(
        h,
        id,
        "COMBOBOX",
        "",
        WS_VSCROLL
            | WS_TABSTOP
            | if editable {
                CBS_DROPDOWN
            } else {
                CBS_DROPDOWNLIST | CBS_OWNERDRAWFIXED | CBS_HASSTRINGS
            } as u32,
    );
    for opt in options {
        SendMessageW(c, CB_ADDSTRING, 0, w(opt).as_ptr() as _);
    }
}
unsafe fn edit(h: HWND, id: i32, password: bool) {
    add(
        h,
        id,
        "EDIT",
        "",
        WS_TABSTOP
            | WS_BORDER
            | ES_AUTOHSCROLL as u32
            | if password { ES_PASSWORD as u32 } else { 0 },
    );
}
unsafe fn static_text(h: HWND, id: i32, t: &str) {
    add(h, id, "STATIC", t, 0x80);
}
pub unsafe fn create(kind: usize) -> HWND {
    let title = [
        "",
        "拾语 Shiyu · 手动翻译",
        "拾语 Shiyu · 划词翻译",
        "拾语 Shiyu · 设置",
    ][kind];
    let (ex, style) = match kind {
        2 => (
            WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_LAYERED,
            WS_POPUP,
        ),
        1 => (0, WS_OVERLAPPEDWINDOW),
        _ => (0, WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX),
    };
    let h = CreateWindowExW(
        ex,
        w(CLASS).as_ptr(),
        w(title).as_ptr(),
        style | WS_CLIPCHILDREN,
        CW_USEDEFAULT,
        CW_USEDEFAULT,
        540,
        420,
        null_mut(),
        null_mut(),
        GetModuleHandleW(null()),
        null(),
    );
    assert!(!h.is_null());
    SetWindowLongPtrW(h, GWLP_USERDATA, kind as _);
    if kind == 3 {
        button(h, 200, "翻译与外观");
        button(h, 201, "豆包朗读");
        static_text(h, 309, "翻译服务");
        combo(h, PROVIDER_ID, &["DeepSeek", "OpenAI"], false);
        for (i, t) in [
            "DeepSeek 密钥",
            "翻译模型",
            "目标语言",
            "中键长按",
            "浮窗宽度 (px)",
            "字号 (px)",
            "不透明度",
            "自动关闭 (秒)",
            "开机自启",
        ]
        .iter()
        .enumerate()
        {
            static_text(h, 310 + i as i32, t)
        }
        edit(h, 210, true);
        combo(h, 211, &["Flash · 普通翻译", "Flash · 思考模式"], false);
        // 两组控件各自保留未保存的输入，切换服务时只改变可见性。
        edit(h, OPENAI_KEY_ID, true);
        combo(h, OPENAI_MODEL_ID, &[OPENAI_DEFAULT, "gpt-6.2-sol"], true);
        combo(h, 212, &LANGS, true);
        combo(h, 213, &["200 ms", "300 ms", "500 ms"], false);
        for id in 214..=217 {
            edit(h, id, false)
        }
        combo(h, 218, &["关闭", "开启"], false);
        for (i, t) in ["豆包语音密钥", "中文音色", "英文音色", "朗读速度"]
            .iter()
            .enumerate()
        {
            static_text(h, 320 + i as i32, t)
        }
        edit(h, 220, true);
        combo(h, 221, &ZH.map(|a| a.0), false);
        combo(h, 222, &EN.map(|a| a.0), false);
        combo(
            h,
            223,
            &["0.5 ×", "0.75 ×", "1.0 ×", "1.25 ×", "1.5 ×", "2.0 ×"],
            false,
        );
        button(h, 224, "试听");
        button(h, 225, "试听");
        static_text(
            h,
            226,
            "试听使用当前填写的音色和语速。朗读和试听会将文字发送至火山引擎，可能消耗额度。",
        );
        static_text(h,227,"浮窗宽度 240–900，字号 10–28，不透明度 0.5–1。\r\n自动关闭 0–60 秒，设为 0 时保持显示。");
        button(h, 230, "保 存");
        button(h, 231, "取消");
        static_text(h, 232, "");
        resize(h, 510, 610);
        tab(h, false)
    } else {
        if kind == 1 {
            static_text(h, 100, "");
            add(
                h,
                101,
                "EDIT",
                "",
                WS_TABSTOP | (ES_MULTILINE | ES_WANTRETURN | ES_AUTOVSCROLL) as u32 | WS_VSCROLL,
            );
            static_text(h, 102, "0 / 5000");
            button(h, 103, "清空");
            button(h, 105, "翻译");
            resize(h, 560, 460);
        } else {
            static_text(h, 101, "");
            button(h, 110, "×");
            SetLayeredWindowAttributes(h, 0, 242, LWA_ALPHA);
        }
        button(h, 104, "朗读原文");
        button(h, 107, "朗读译文");
        button(h, 108, "复制");
        add(
            h,
            106,
            "EDIT",
            "",
            WS_VSCROLL | (ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL) as u32,
        );
        static_text(h, 109, "");
        show(h, 107, false);
        show(h, 108, false);
        show(h, 106, false);
    }
    h
}
pub unsafe fn tab(h: HWND, speech: bool) {
    let openai = idx(h, PROVIDER_ID) == 1;
    for id in (212..=218).chain(309..=318).chain([PROVIDER_ID, 227]) {
        show(h, id, !speech)
    }
    for id in [210, 211] {
        show(h, id, !speech && !openai);
    }
    for id in [OPENAI_KEY_ID, OPENAI_MODEL_ID] {
        show(h, id, !speech && openai);
    }
    set(
        h,
        310,
        if openai {
            "OpenAI 密钥"
        } else {
            "DeepSeek 密钥"
        },
    );
    set(
        h,
        311,
        if openai {
            "模型（可自填）"
        } else {
            "翻译模型"
        },
    );
    for id in (220..=226).chain(320..=323) {
        show(h, id, speech)
    }
    for id in [200, 201] {
        SetWindowLongPtrW(
            GetDlgItem(h, id),
            GWLP_USERDATA,
            ((id == 201) == speech) as _,
        );
    }
    redraw(h)
}
unsafe fn select(h: HWND, id: i32, index: usize) {
    SendDlgItemMessageW(h, id, CB_SETCURSEL, index, 0);
}
unsafe fn idx(h: HWND, id: i32) -> usize {
    SendDlgItemMessageW(h, id, CB_GETCURSEL, 0, 0).max(0) as _
}
pub unsafe fn load(h: HWND, v: &Value) {
    select(
        h,
        PROVIDER_ID,
        usize::from(Provider::selected(v) == Provider::OpenAI),
    );
    tab(h, false);
    let openai_key = secret(string(v, "/openai/key_dpapi"), false);
    set(h, OPENAI_KEY_ID, openai_key.as_deref().unwrap_or_default());
    SendDlgItemMessageW(h, OPENAI_KEY_ID, EM_SETMODIFY, 0, 0);
    set(h, OPENAI_MODEL_ID, Provider::OpenAI.model(v));
    set(h, 210, string(v, "/api_key"));
    let m = string(v, "/model");
    let c = GetDlgItem(h, 211);
    SendMessageW(c, CB_DELETESTRING, 2, 0);
    if !MODELS.contains(&m) {
        SendMessageW(c, CB_ADDSTRING, 0, w(m).as_ptr() as _);
    }
    select(h, 211, MODELS.iter().position(|x| *x == m).unwrap_or(2));
    set(h, 212, string(v, "/target_language"));
    select(
        h,
        213,
        match number(v, "/hook/long_press_ms") {
            200 => 0,
            300 => 1,
            _ => 2,
        },
    );
    for (i, key) in ["width", "font_size", "opacity", "auto_close_seconds"]
        .iter()
        .enumerate()
    {
        set(h, 214 + i as i32, &v["popup"][key].to_string())
    }
    select(h, 218, autostart() as usize);
    let k = secret(string(v, "/speech/key_dpapi"), false);
    set(
        h,
        232,
        if openai_key.is_err() {
            "OpenAI 密钥无法解密，请重新填写"
        } else if k.is_err() {
            "豆包密钥无法解密，请重新填写"
        } else {
            ""
        },
    );
    set(h, 220, &k.unwrap_or_default());
    SendDlgItemMessageW(h, 220, EM_SETMODIFY, 0, 0);
    select(
        h,
        221,
        ZH.iter()
            .position(|a| v["speech"]["voice_zh"] == a.1)
            .unwrap_or(0),
    );
    select(
        h,
        222,
        EN.iter()
            .position(|a| v["speech"]["voice_en"] == a.1)
            .unwrap_or(0),
    );
    select(
        h,
        223,
        RATES
            .iter()
            .position(|a| v["speech"]["rate"] == *a)
            .unwrap_or(2),
    );
}
pub unsafe fn draft(h: HWND, old: &Value, preview: bool) -> Result<Value, String> {
    let mut v = old.clone();
    if SendDlgItemMessageW(h, 220, EM_GETMODIFY, 0, 0) != 0 {
        v["speech"]["key_dpapi"] = json!(secret(&value(h, 220), true)?)
    }
    v["speech"]["voice_zh"] = json!(ZH[idx(h, 221)].1);
    v["speech"]["voice_en"] = json!(EN[idx(h, 222)].1);
    v["speech"]["rate"] = json!(RATES[idx(h, 223)]);
    if preview {
        return Ok(v);
    }
    let openai = idx(h, PROVIDER_ID) == 1;
    v["translation_provider"] = json!(if openai { "openai" } else { "deepseek" });
    if SendDlgItemMessageW(h, OPENAI_KEY_ID, EM_GETMODIFY, 0, 0) != 0 {
        v["openai"]["key_dpapi"] = json!(secret(&value(h, OPENAI_KEY_ID), true)?);
    }
    let model = value(h, OPENAI_MODEL_ID);
    if openai && model.is_empty() {
        tab(h, false);
        SetFocus(GetDlgItem(h, OPENAI_MODEL_ID));
        return Err("请选择或填写 OpenAI 翻译模型".into());
    }
    if !model.is_empty() {
        v["openai"]["model"] = json!(model);
    }
    v["api_key"] = json!(value(h, 210));
    v["target_language"] = json!(value(h, 212));
    if value(h, 212).is_empty() {
        return Err("请填写目标语言".into());
    }
    if let Some(m) = MODELS.get(idx(h, 211)) {
        v["model"] = json!(m)
    }
    v["hook"]["long_press_ms"] = json!([200, 300, 500][idx(h, 213)]);
    v["autostart"] = json!(idx(h, 218) == 1);
    for (id, key, min, max) in [
        (214, "width", 240, 900),
        (215, "font_size", 10, 28),
        (217, "auto_close_seconds", 0, 60),
    ] {
        let n = value(h, id).parse::<i32>().unwrap_or(-1);
        if !(min..=max).contains(&n) {
            tab(h, false);
            SetFocus(GetDlgItem(h, id));
            return Err(format!("请输入 {min} 至 {max} 之间的整数"));
        }
        v["popup"][key] = json!(n)
    }
    let opacity = value(h, 216).parse::<f64>().unwrap_or_default();
    if !(0.5..=1.).contains(&opacity) {
        return Err("不透明度范围为 0.5 至 1".into());
    }
    v["popup"]["opacity"] = json!(opacity);
    Ok(v)
}
pub unsafe fn update_scrollbar(h: HWND, id: i32) {
    let c = GetDlgItem(h, id);
    let mut r: RECT = zeroed();
    GetClientRect(c, &mut r);
    if r.bottom == 0 {
        return;
    }
    let lines = SendMessageW(c, EM_GETLINECOUNT, 0, 0);
    let dc = GetDC(c);
    let old = SelectObject(dc, SendMessageW(c, WM_GETFONT, 0, 0) as _);
    let mut metric: TEXTMETRICW = zeroed();
    GetTextMetricsW(dc, &mut metric);
    SelectObject(dc, old);
    ReleaseDC(c, dc);
    ShowScrollBar(
        c,
        SB_VERT,
        (lines * metric.tmHeight as isize > r.bottom as isize) as _,
    );
}
pub unsafe fn layout(h: HWND, font: i32) {
    let kind = GetWindowLongPtrW(h, GWLP_USERDATA);
    let mut r: RECT = zeroed();
    GetClientRect(h, &mut r);
    let s = scale(h);
    let px = |x: i32| (x as f32 * s).round() as i32;
    let (x, y) = ((r.right as f32 / s) as i32, (r.bottom as f32 / s) as i32);
    if x < 100 || y < 80 {
        return;
    }
    let place = |id: i32, l: i32, t: i32, width: i32, height: i32| {
        let c = GetDlgItem(h, id);
        if c.is_null() {
            return;
        }
        let size = if id == 106 || id == 101 {
            font
        } else if id == 102 || id == 109 || id == 100 {
            12
        } else {
            14
        };
        let fs = px(size);
        if GetWindowLongPtrW(c, GWLP_USERDATA) != fs as isize && !(id == 200 || id == 201) {
            let f = CreateFontW(
                -fs,
                0,
                0,
                0,
                400,
                0,
                0,
                0,
                1,
                0,
                0,
                5,
                0,
                w("Microsoft YaHei UI").as_ptr(),
            );
            let old = SendMessageW(c, WM_GETFONT, 0, 0);
            SendMessageW(c, WM_SETFONT, f as _, 1);
            if GetWindowLongPtrW(c, GWLP_USERDATA) > 0 && old != 0 {
                DeleteObject(old as _);
            }
            SetWindowLongPtrW(c, GWLP_USERDATA, fs as _);
        }
        if matches!(id, PROVIDER_ID | 211 | 213 | 218 | 221 | 222 | 223) {
            SendMessageW(c, CB_SETITEMHEIGHT, usize::MAX, px(21) as _);
            SendMessageW(c, CB_SETITEMHEIGHT, 0, px(25) as _);
        }
        MoveWindow(c, px(l), px(t), px(width.max(1)), px(height.max(1)), 1);
    };
    place(OPEN_MENU as i32, 6, 11, 50, 35);
    match kind {
        1 => {
            let m = (y * 47) / 100;
            show(h, 100, false);
            place(101, 32, 72, x - 64, m - 130);
            place(102, 32, m - 46, x - 310, 23);
            place(103, x - 216, m - 56, 56, 34);
            place(104, x - 152, m - 56, 42, 34);
            place(105, x - 102, m - 56, 70, 34);
            place(106, 32, m + 16, x - 64, y - m - 111);
            place(109, 32, y - 79, x - 244, 23);
            place(107, x - 150, y - 82, 42, 32);
            place(108, x - 100, y - 84, 68, 31);
        }
        2 => {
            let head = if font > 19 { 82 } else { 62 };
            place(101, 14, 12, x - 65, head - 16);
            place(110, x - 42, 9, 30, 27);
            place(106, 14, head, x - 28, y - head - 54);
            if x >= 360 {
                place(109, 14, y - 38, x - 279, 23);
                show(h, 109, true)
            } else {
                show(h, 109, false)
            }
            let bw = ((x - 46) / 3).min(77);
            place(104, x - 3 * bw - 28, y - 43, bw, 30);
            place(107, x - 2 * bw - 20, y - 43, bw, 30);
            place(108, x - bw - 12, y - 43, bw, 30);
        }
        3 => {
            place(200, 20, 60, 150, 35);
            place(201, 179, 60, 150, 35);
            let hint = y >= 565;
            // 高缩放下工作区较矮，把后六项两两并排，给底部错误提示留出空间。
            let compact = y < 500;
            let rows = if compact { 7 } else { 10 };
            let step = ((y - if hint { 265 } else { 214 }) / rows).clamp(27, 40);
            for i in 0..10 {
                let (row, left, label, width) = if compact && i >= 4 {
                    let half = (x - 86) / 2;
                    (4 + (i - 4) / 2, 34 + i % 2 * (half + 16), 112, half - 112)
                } else {
                    (i, 34, 139, x - 210)
                };
                let top = 118 + row * step;
                place(309 + i, left, top + 3, label - 2, 23);
                place(
                    PROVIDER_ID + i,
                    left + label,
                    top,
                    width,
                    if matches!(i, 0 | 2 | 3 | 4 | 9) {
                        230
                    } else {
                        26
                    },
                );
            }
            place(OPENAI_KEY_ID, 173, 118 + step, x - 210, 26);
            place(OPENAI_MODEL_ID, 173, 118 + 2 * step, x - 210, 230);
            if hint {
                place(227, 34, y - 145, x - 68, 48)
            } else {
                place(227, 0, 0, 1, 1)
            }
            for i in 0..4 {
                let top = 130 + i * 57;
                place(320 + i, 34, top + 4, 132, 24);
                place(
                    220 + i,
                    171,
                    top,
                    if i == 1 || i == 2 { x - 290 } else { x - 209 },
                    if i == 0 { 27 } else { 240 },
                );
            }
            place(224, x - 105, 184, 70, 31);
            place(225, x - 105, 241, 70, 31);
            place(226, 34, 354, x - 68, (y - 448).clamp(1, 70));
            place(232, 26, y - 79, x - 52, 26);
            place(231, x - 212, y - 49, 86, 34);
            place(230, x - 115, y - 49, 94, 34);
        }
        _ => (),
    }
    if kind == 1 {
        update_scrollbar(h, 101)
    }
    if kind != 3 {
        update_scrollbar(h, 106)
    }
    redraw(h)
}
pub unsafe fn position(h: HWND, cfg: &Value, p: POINT) {
    let mon = MonitorFromPoint(p, MONITOR_DEFAULTTONEAREST);
    let mut m: MONITORINFO = zeroed();
    m.cbSize = size_of::<MONITORINFO>() as _;
    GetMonitorInfoW(mon, &mut m);
    let a = m.rcWork;
    let mut dpi = 96;
    let mut dy = 96;
    GetDpiForMonitor(mon, MDT_EFFECTIVE_DPI, &mut dpi, &mut dy);
    let s = dpi as f32 / 96.;
    let width = number(cfg, "/popup/width").min(((a.right - a.left - 12) as f32 / s) as i32);
    let fs = number(cfg, "/popup/font_size");
    let result = text(GetDlgItem(h, 106));
    let lines = result
        .lines()
        .map(|l| 1 + l.chars().count() as i32 * fs / (width - 51).max(1))
        .sum::<i32>();
    let height = (if fs > 19 { 154 } else { 133 } + lines.clamp(1, 12) * (fs + 9))
        .min(((a.bottom - a.top - 12) as f32 / s) as i32);
    let (width, height) = ((width as f32 * s) as i32, (height as f32 * s) as i32);
    let x = (p.x + 12).min(a.right - width - 6).max(a.left + 6);
    let y = if p.y + height + 22 < a.bottom {
        p.y + 17
    } else {
        (p.y - height - 12).max(a.top + 6)
    };
    SetWindowPos(h, HWND_TOPMOST, x, y, width, height, SWP_NOACTIVATE);
    SetLayeredWindowAttributes(
        h,
        0,
        (cfg["popup"]["opacity"].as_f64().unwrap_or(0.95) * 255.) as u8,
        LWA_ALPHA,
    );
    SetWindowRgn(
        h,
        CreateRoundRectRgn(0, 0, width + 1, height + 1, (s * 24.) as _, (s * 24.) as _),
        1,
    );
    layout(h, fs);
    ShowWindow(h, SW_SHOWNOACTIVATE);
}
