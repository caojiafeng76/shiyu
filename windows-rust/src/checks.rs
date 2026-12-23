use super::*;

// Explorer can send a callback directly into WndProc, even in a nested loop.
// Exercise both delivery mechanisms with the actual hidden tray owner.
unsafe fn tray_notifications(h: HWND) {
    let mut msg: MSG = zeroed();
    for (event, command) in [
        (WM_RBUTTONUP, 14),
        (WM_CONTEXTMENU, 14),
        (WM_LBUTTONDBLCLK, 12),
    ] {
        for sent in [true, false] {
            if sent {
                SendMessageW(h, TRAY, 1, event as _);
            } else {
                assert_ne!(PostMessageW(h, TRAY, 1, event as _), 0);
                assert_ne!(PeekMessageW(&mut msg, h, TRAY, TRAY, PM_REMOVE), 0);
                DispatchMessageW(&msg);
            }
            assert_ne!(
                PeekMessageW(&mut msg, h, ACTION, ACTION, PM_REMOVE),
                0,
                "tray event {event} sent={sent}"
            );
            assert_eq!((msg.wParam, msg.lParam), (command, h as isize));
            assert_eq!(PeekMessageW(&mut msg, h, ACTION, ACTION, PM_REMOVE), 0);
        }
    }
    SendMessageW(h, TRAY, 1, WM_MOUSEMOVE as _);
    SendMessageW(h, TRAY, 2, WM_RBUTTONUP as _);
    assert_eq!(PeekMessageW(&mut msg, h, ACTION, ACTION, PM_REMOVE), 0);
    let restart = RegisterWindowMessageW(w("TaskbarCreated").as_ptr());
    TASKBAR_CREATED.store(restart, Ordering::Relaxed);
    SendMessageW(h, restart, 0, 0);
    assert_ne!(
        PeekMessageW(&mut msg, h, RESTORE_TRAY, RESTORE_TRAY, PM_REMOVE),
        0
    );
}

// Only run on our private desktop. Use the menu's own message queue, never
// system-wide keyboard input or mouse clicks.
unsafe fn exercise_menu(h: HWND) {
    for command in [10, 11, 12, 13, 0] {
        let driver = 100 + command;
        SetTimer(h, driver, 35, Some(menu_driver));
        SetTimer(h, 90, 2500, Some(menu_watchdog));
        let choice = menu(h, true);
        KillTimer(h, driver);
        KillTimer(h, 90);
        assert_eq!(choice, (command != 0).then_some(command));
        let mut msg: MSG = zeroed();
        while PeekMessageW(&mut msg, h, WM_KEYFIRST, WM_KEYLAST, PM_REMOVE) != 0 {}
    }
}
unsafe extern "system" fn menu_driver(h: HWND, _: u32, id: usize, _: u32) {
    KillTimer(h, id);
    let press = |key: u16| {
        PostMessageW(h, WM_KEYDOWN, key as _, 1);
    };
    if id == 100 {
        press(VK_ESCAPE);
        return;
    }
    for _ in 110..=id {
        press(VK_DOWN);
    }
    press(VK_RETURN);
}

unsafe extern "system" fn menu_watchdog(_: HWND, _: u32, _: usize, _: u32) {
    EndMenu();
}

// Render only the test window and its children to a memory DC, never the desktop.
unsafe fn snapshot(h: HWND, name: &str) {
    let mut r: RECT = zeroed();
    GetClientRect(h, &mut r);
    let dc = CreateCompatibleDC(null_mut());
    let mut bits = null_mut();
    let mut info: BITMAPINFO = zeroed();
    info.bmiHeader.biSize = 40;
    info.bmiHeader.biWidth = r.right;
    info.bmiHeader.biHeight = r.bottom;
    info.bmiHeader.biPlanes = 1;
    info.bmiHeader.biBitCount = 32;
    let bmp = CreateDIBSection(dc, &info, DIB_RGB_COLORS, &mut bits, null_mut(), 0);
    assert!(!bits.is_null());
    let prev = SelectObject(dc, bmp);
    SendMessageW(h, WM_PRINTCLIENT, dc as _, PRF_CLIENT as _);
    let mut c = GetWindow(h, GW_CHILD);
    while !c.is_null() {
        if GetWindowLongW(c, GWL_STYLE) as u32 & WS_VISIBLE != 0 {
            let mut pos: RECT = zeroed();
            GetWindowRect(c, &mut pos);
            let mut p = POINT {
                x: pos.left,
                y: pos.top,
            };
            ScreenToClient(h, &mut p);
            let ctx = SaveDC(dc);
            SetViewportOrgEx(dc, p.x, p.y, null_mut());
            SendMessageW(
                c,
                WM_PRINT,
                dc as _,
                (PRF_NONCLIENT | PRF_CLIENT | PRF_CHILDREN | PRF_ERASEBKGND) as _,
            );
            RestoreDC(dc, ctx);
        }
        c = GetWindow(c, GW_HWNDNEXT);
    }
    GdiFlush();
    if matches!(GetWindowLongPtrW(h, GWLP_USERDATA), 1 | 3) {
        // Transparent areas between the bubbles must show the surrounding gradient.
        let px = |n: f32| (n * scale(h)).round() as i32;
        let pixel = |x, y| GetPixel(dc, px(x), px(y)).to_le_bytes();
        for (x, y, adjacent) in [(48., 18., 55.), (25., 40., 19.)] {
            let inner = pixel(x, y);
            let outer = pixel(adjacent, y);
            assert!(
                (0..3).all(|i| inner[i].abs_diff(outer[i]) <= 4),
                "{name}: icon background {inner:?} differs from {outer:?}"
            );
        }
        // Also catch accidentally removing the artwork itself.
        let [red, green, _, _] = pixel(43., 31.);
        assert!(
            green > red.saturating_add(40),
            "{name}: missing teal bubble"
        );
    }
    let n = (r.right * r.bottom * 4) as u32;
    let mut v = b"BM".to_vec();
    v.extend((54 + n).to_le_bytes());
    v.extend([0u8; 4]);
    v.extend(54u32.to_le_bytes());
    v.extend_from_slice(std::slice::from_raw_parts(
        (&info.bmiHeader as *const BITMAPINFOHEADER).cast(),
        40,
    ));
    v.extend_from_slice(std::slice::from_raw_parts(bits.cast(), n as usize));
    std::fs::write(format!("target/{name}.bmp"), v).unwrap();
    SelectObject(dc, prev);
    DeleteObject(bmp);
    DeleteDC(dc);
}
unsafe fn provider_settings(a: &mut App) {
    let s = a.settings;
    let select = |app: &mut App, index| {
        SendDlgItemMessageW(s, PROVIDER_ID, CB_SETCURSEL, index, 0);
        app.action(s, PROVIDER_ID as usize | ((CBN_SELCHANGE as usize) << 16));
    };
    let visible = |id| GetWindowLongW(GetDlgItem(s, id), GWL_STYLE) as u32 & WS_VISIBLE != 0;
    assert_eq!(value(s, PROVIDER_ID), "DeepSeek");
    set(s, 210, "deepseek-test");
    select(a, 1);
    assert!(visible(OPENAI_KEY_ID) && !visible(210));
    assert_eq!(value(s, OPENAI_KEY_ID), "");
    assert_eq!(value(s, OPENAI_MODEL_ID), OPENAI_DEFAULT);
    assert_ne!(
        GetWindowLongW(GetDlgItem(s, OPENAI_KEY_ID), GWL_STYLE) & ES_PASSWORD,
        0
    );
    set(s, OPENAI_KEY_ID, "openai-test");
    SendDlgItemMessageW(s, OPENAI_KEY_ID, EM_SETMODIFY, 1, 0);
    set(s, OPENAI_MODEL_ID, "custom-text");
    select(a, 0);
    assert_eq!(value(s, 210), "deepseek-test");
    assert!(visible(211) && !visible(OPENAI_MODEL_ID));
    select(a, 1);
    assert_eq!(value(s, OPENAI_KEY_ID), "openai-test");
    assert_eq!(value(s, OPENAI_MODEL_ID), "custom-text");
    let saved = draft(s, &a.cfg, false).unwrap();
    assert_eq!(saved["api_key"], "deepseek-test");
    assert_eq!(saved["openai"]["model"], "custom-text");
    assert!(!saved.to_string().contains("openai-test"));
    assert!(Provider::selected(&saved) == Provider::OpenAI);
    set(s, OPENAI_MODEL_ID, "");
    assert!(draft(s, &saved, false).is_err());
    load(s, &saved);
    assert_eq!(value(s, OPENAI_KEY_ID), "openai-test");
    assert_eq!(value(s, OPENAI_MODEL_ID), "custom-text");
    assert_eq!(draft(s, &saved, false).unwrap()["openai"], saved["openai"]);
    set(s, OPENAI_KEY_ID, "");
    SendDlgItemMessageW(s, OPENAI_KEY_ID, EM_SETMODIFY, 1, 0);
    let mut damaged = draft(s, &saved, false).unwrap();
    assert_eq!(damaged["openai"]["key_dpapi"], "");
    damaged["openai"]["key_dpapi"] = serde_json::json!("damaged!");
    load(s, &damaged);
    assert!(value(s, 232).contains("OpenAI"));
    select(a, 0);
    assert_eq!(
        draft(s, &damaged, false).unwrap()["openai"],
        damaged["openai"]
    );
    load(s, &a.cfg);
    assert_eq!(value(s, PROVIDER_ID), "DeepSeek");
    assert_eq!(value(s, 210), "");
    select(a, 1);
    for dark in [false, true] {
        paint::DARK.set(dark);
        snapshot(s, &format!("openai-{dark}"));
    }
    resize(s, 510, 420);
    layout(s, 14);
    set(
        s,
        232,
        "请选择翻译服务并填写对应的 API Key，朗读可单独设置。",
    );
    snapshot(s, "openai-compact");
    let mut last = zeroed();
    let mut message = zeroed();
    GetWindowRect(GetDlgItem(s, 218), &mut last);
    GetWindowRect(GetDlgItem(s, 232), &mut message);
    assert!(last.bottom <= message.top);
    resize(s, 510, 610);
    layout(s, 14);
    load(s, &a.cfg);
}

unsafe fn translation_windows(a: &mut App, rx: &mpsc::Receiver<Event>) {
    let original = a.cfg.clone();
    let s = a.settings;
    load(s, &a.cfg);
    SendDlgItemMessageW(s, PROVIDER_ID, CB_SETCURSEL, 1, 0);
    a.action(s, PROVIDER_ID as usize | ((CBN_SELCHANGE as usize) << 16));
    set(s, OPENAI_KEY_ID, "fixture-openai");
    SendDlgItemMessageW(s, OPENAI_KEY_ID, EM_SETMODIFY, 1, 0);
    a.cfg = draft(s, &a.cfg, false).unwrap();
    assert!(string(&a.cfg, "/api_key").is_empty());

    for window in [a.manual, a.popup] {
        if window == a.manual {
            set(window, 101, "Good morning!");
            a.action(window, 105);
        } else {
            a.capture = true;
            a.target = GetForegroundWindow() as usize;
            a.event(Event::Captured(a.request, Ok("Good morning!".into())));
        }
        a.event(rx.recv_timeout(std::time::Duration::from_secs(5)).unwrap());
        assert_eq!(value(window, 106), "早上好！");
        assert_eq!(value(window, 109), OPENAI_DEFAULT);
    }
    a.cfg["translation_provider"] = serde_json::json!("deepseek");
    a.cfg["api_key"] = serde_json::json!("fixture-deepseek");
    a.translate(a.popup, "早上好！".into());
    a.event(rx.recv_timeout(std::time::Duration::from_secs(5)).unwrap());
    assert_eq!(value(a.popup, 106), "Good morning!");
    assert_eq!(value(a.popup, 109), "deepseek-flash");
    a.cfg = original;
    a.hide(a.popup);
    a.action(a.manual, 103);
}
#[test]
fn native_windows() {
    unsafe {
        use windows_sys::Win32::System::StationsAndDesktops::*;
        let isolated = std::env::var_os("SHIYU_TEST_DESKTOP").is_some();
        let original = GetThreadDesktop(GetCurrentThreadId());
        let desktop = if isolated {
            let d = CreateDesktopW(
                w(&format!("ShiyuTest{}", GetCurrentProcessId())).as_ptr(),
                null(),
                null(),
                0,
                0x01ff,
                null(),
            );
            assert!(!d.is_null() && SetThreadDesktop(d) != 0);
            d
        } else {
            null_mut()
        };
        register();
        let (tx, rx) = mpsc::channel();
        let mut a = App::new(tx, true);
        let h = a.manual;
        let s = a.settings;
        tray_notifications(h);
        if isolated {
            exercise_menu(h);
            ShowWindow(h, SW_SHOWNOACTIVATE);
            ShowWindow(s, SW_SHOWNOACTIVATE);
        }
        load(s, &a.cfg);
        assert_eq!(
            draft(s, &a.cfg, false).unwrap()["target_language"],
            "简体中文"
        );
        assert_eq!(value(s, 211), "Flash · 普通翻译");
        assert_eq!(value(s, 221), "甜美桃子");
        provider_settings(&mut a);
        for (id, min, max) in [(214, 240, 900), (215, 10, 28), (217, 0, 60)] {
            for n in [min - 1, min, max, max + 1] {
                set(s, id, &n.to_string());
                assert_eq!(draft(s, &a.cfg, false).is_ok(), (min..=max).contains(&n));
            }
            load(s, &a.cfg);
        }
        for (n, valid) in [
            ("0.49", false),
            ("0.5", true),
            ("1", true),
            ("1.01", false),
            ("NaN", false),
        ] {
            set(s, 216, n);
            assert_eq!(draft(s, &a.cfg, false).is_ok(), valid);
        }
        load(s, &a.cfg);
        for lang in LANGS.into_iter().chain(["Español"]) {
            set(s, 212, lang);
            assert_eq!(draft(s, &a.cfg, false).unwrap()["target_language"], lang);
        }
        set(s, 210, "sample-key");
        let sample = draft(s, &a.cfg, false).unwrap();
        assert_eq!(sample["api_key"], "sample-key");
        assert_eq!(a.cfg["api_key"], "");
        set(s, 210, "");
        assert_eq!(draft(s, &sample, false).unwrap()["api_key"], "");
        set(s, 214, "20");
        assert!(draft(s, &a.cfg, false).is_err());
        load(s, &a.cfg);
        set(
            h,
            101,
            "The tide is coming in. Let's head back before sunset.",
        );
        a.action(h, 101 | (EN_CHANGE as usize) << 16);
        a.model = "deepseek-flash".into();
        a.result(h, "涨潮了，我们赶在日落前回去吧。", true);
        for dark in [false, true] {
            paint::DARK.set(dark);
            snapshot(h, &format!("manual-{dark}"));
            tab(s, false);
            snapshot(s, &format!("settings-{dark}"));
            tab(s, true);
            snapshot(s, &format!("voice-{dark}"));
            if isolated {
                set(a.popup, 101, &value(h, 101));
                a.point = POINT { x: 10, y: 10 };
                a.result(a.popup, "涨潮了，我们赶在日落前回去吧。", true);
                snapshot(a.popup, &format!("popup-{dark}"));
            }
        }
        a.sink = h;
        // A pending manual translation owns the request slot across both entry points.
        a.trans = Some(tokio::sync::oneshot::channel().0);
        let previous = a.request;
        a.translate(h, "again".into());
        a.translate(a.popup, "duplicate".into());
        assert_eq!(a.request, previous);
        assert_eq!(a.sink, h);
        assert_eq!(value(h, 109), "请等待上次翻译完成");
        a.request = 8;
        a.event(Event::Translated(7, Ok("stale".into())));
        assert_eq!(value(h, 106), "涨潮了，我们赶在日落前回去吧。");
        a.action(h, 103);
        a.event(Event::Translated(8, Ok("stale".into())));
        assert!(value(h, 106).is_empty());
        snapshot(h, "empty");
        let mut damaged = a.cfg.clone();
        damaged["speech"]["key_dpapi"] = serde_json::json!("damaged!");
        load(s, &damaged);
        assert_eq!(
            draft(s, &damaged, false).unwrap()["speech"]["key_dpapi"],
            "damaged!"
        );
        set(s, 220, "test-new");
        SendDlgItemMessageW(s, 220, EM_SETMODIFY, 1, 0);
        let changed = draft(s, &damaged, true).unwrap();
        assert_eq!(
            secret(string(&changed, "/speech/key_dpapi"), false).unwrap(),
            "test-new"
        );
        set(s, 220, "");
        SendDlgItemMessageW(s, 220, EM_SETMODIFY, 1, 0);
        assert_eq!(
            draft(s, &changed, false).unwrap()["speech"]["key_dpapi"],
            ""
        );
        load(s, &a.cfg);
        let mut sample: MSLLHOOKSTRUCT = zeroed();
        sample.pt = POINT { x: 1, y: 1 };
        assert!(middle::intercept(h, WM_MBUTTONDOWN, &sample));
        sample.time = 80;
        assert!(middle::intercept(h, WM_MBUTTONUP, &sample));
        assert!(matches!(middle::next(), Some(middle::Gesture::Click(..))));
        assert!(middle::intercept(h, WM_MBUTTONDOWN, &sample));
        sample.time = 650;
        assert!(middle::intercept(h, WM_MBUTTONUP, &sample));
        assert!(matches!(
            middle::next(),
            Some(middle::Gesture::Translate(..))
        ));
        a.action(h, 10);
        assert!(!a.enabled);
        a.action(h, 10);
        if isolated {
            translation_windows(&mut a, &rx);
            // No key is present. Check both popup buttons before processing callbacks.
            assert!(string(&a.cfg, "/speech/key_dpapi").is_empty());
            a.model = OPENAI_DEFAULT.into();
            for (source, result, first, second) in [
                ("Don’t worry.", "不用担心。", "Dacey", "甜美桃子"),
                ("保重。", "Take care.", "甜美桃子", "Dacey"),
            ] {
                a.source = source.into();
                set(a.popup, 101, source);
                a.result(a.popup, result, true);
                a.action(a.popup, 104);
                assert_eq!(value(a.popup, 109), first);
                a.action(a.popup, 107);
                assert_eq!(value(a.popup, 109), second);
                a.action(a.popup, 107);
                assert_eq!(value(a.popup, 109), a.model);
            }
            let before = GetForegroundWindow();
            for i in 0..100 {
                a.point = POINT { x: 5, y: 5 };
                a.result(a.popup, "固定样例", true);
                a.mouse(WM_LBUTTONDOWN, POINT { x: 0, y: 0 });
                assert_eq!(IsWindowVisible(a.popup), 0);
                a.request += 1;
                a.sink = h;
                a.event(Event::Translated(a.request, Ok(i.to_string())));
                assert_eq!(value(h, 106), i.to_string());
                a.action(h, 103);
            }
            assert_eq!(before, GetForegroundWindow());
        }
        assert_eq!(
            GetWindowLongW(a.popup, GWL_EXSTYLE) as u32 & WS_EX_NOACTIVATE,
            WS_EX_NOACTIVATE
        );
        for window in [a.manual, a.popup, a.settings] {
            DestroyWindow(window);
        }
        paint::release();
        if isolated {
            SetThreadDesktop(original);
            CloseDesktop(desktop);
        }
    }
}
