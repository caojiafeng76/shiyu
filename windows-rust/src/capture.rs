use super::*;
use std::{
    mem::{size_of, zeroed},
    time::Instant,
};
use windows::Win32::{System::Com::*, UI::Accessibility::*};
use windows_sys::Win32::System::{DataExchange::*, Memory::*};
const MANUAL: &str = "无法安全获取选区，请使用手动翻译";
const EMPTY: &str = "请先选中文字";
const UNICODE: u32 = 13;
struct Clipboard;
impl Clipboard {
    unsafe fn open(owner: HWND) -> Option<Self> {
        for _ in 0..6 {
            if OpenClipboard(owner) != 0 {
                return Some(Self);
            }
            std::thread::sleep(std::time::Duration::from_millis(5))
        }
        None
    }
    unsafe fn set(&self, text: &str) -> bool {
        let s = w(text);
        let data = GlobalAlloc(GMEM_MOVEABLE, s.len() * 2);
        if data.is_null() {
            return false;
        }
        let dst = GlobalLock(data);
        if !dst.is_null() {
            std::ptr::copy_nonoverlapping(s.as_ptr(), dst.cast(), s.len());
            GlobalUnlock(data);
            if EmptyClipboard() != 0 && !SetClipboardData(UNICODE, data).is_null() {
                return true;
            }
        }
        GlobalFree(data);
        false
    }
}
impl Drop for Clipboard {
    fn drop(&mut self) {
        unsafe {
            CloseClipboard();
        }
    }
}
pub unsafe fn copy(hwnd: HWND, text: &str) -> bool {
    Clipboard::open(hwnd).is_some_and(|c| c.set(text))
}
fn clean(text: &str) -> String {
    let mut out = String::new();
    for line in text.lines().map(str::trim).filter(|s| !s.is_empty()) {
        if out.ends_with('-') {
            out.pop();
        } else if !out.is_empty() {
            out.push(' ')
        }
        out.push_str(line)
    }
    out
}
unsafe fn focus() -> HWND {
    let mut info: GUITHREADINFO = zeroed();
    info.cbSize = size_of::<GUITHREADINFO>() as _;
    if GetGUIThreadInfo(0, &mut info) == 0 {
        return null_mut();
    }
    info.hwndFocus
}
unsafe fn selected(hwnd: HWND) -> Option<(usize, usize)> {
    let mut first = 0u32;
    let mut last = 0u32;
    if SendMessageTimeoutW(
        hwnd,
        0xb0,
        &mut first as *mut _ as _,
        &mut last as *mut _ as _,
        SMTO_ABORTIFHUNG,
        100,
        null_mut(),
    ) == 0
    {
        return None;
    }
    Some((first as usize, last as usize))
}
// EM_GETSEL uses UTF-16 offsets in standard Edit controls. RichEdit uses different
// line endings, so do not guess there. Never issue WM_COPY or synthesize Ctrl+C.
unsafe fn fallback(target: HWND, focused: HWND, started: Instant) -> Result<String, &'static str> {
    let mut class = [0u16; 128];
    let len = GetClassNameW(focused, class.as_mut_ptr(), 128);
    if !String::from_utf16_lossy(&class[..len as usize]).eq_ignore_ascii_case("edit")
        || GetWindowLongW(focused, GWL_STYLE) as u32 & ES_PASSWORD as u32 != 0
    {
        return Err(MANUAL);
    }
    let (first, last) = selected(focused).ok_or(MANUAL)?;
    if first == last {
        return Err(EMPTY);
    }
    if first > last
        || last > 1_000_000
        || last - first > 10000
        || started.elapsed().as_millis() > 600
    {
        return Err(MANUAL);
    }
    let mut buf = vec![0u16; last + 1];
    let mut n = 0;
    if SendMessageTimeoutW(
        focused,
        WM_GETTEXT,
        buf.len(),
        buf.as_mut_ptr() as _,
        SMTO_ABORTIFHUNG,
        120,
        &mut n,
    ) == 0
        || n < last
        || GetForegroundWindow() != target
        || focus() != focused
        || selected(focused) != Some((first, last))
    {
        return Err(MANUAL);
    }
    String::from_utf16(&buf[first..last]).map_err(|_| MANUAL)
}
unsafe fn read_selection(target: HWND, started: Instant) -> Result<String, &'static str> {
    let focused = focus();
    if focused.is_null() || target != GetForegroundWindow() {
        return Err(MANUAL);
    }
    let automation: IUIAutomation =
        CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER).map_err(|_| MANUAL)?;
    let element = automation.GetFocusedElement().map_err(|_| MANUAL)?;
    if element.CurrentIsPassword().map_err(|_| MANUAL)?.as_bool() {
        return Err(MANUAL);
    }
    let mut pid = 0;
    GetWindowThreadProcessId(focused, &mut pid);
    if pid == 0 || pid == GetCurrentProcessId() {
        return Err(MANUAL);
    }
    let mut node = element.clone();
    for _ in 0..8 {
        if let Ok(pattern) = node.GetCurrentPatternAs::<IUIAutomationTextPattern>(UIA_TextPatternId)
        {
            if let Ok(ranges) = pattern.GetSelection() {
                let count = ranges.Length().map_err(|_| MANUAL)?;
                if !(1..=64).contains(&count) {
                    return Err(EMPTY);
                }
                let mut result = vec![];
                for i in 0..count {
                    let range = ranges.GetElement(i).map_err(|_| MANUAL)?;
                    let text = range.GetText(10002).map_err(|_| MANUAL)?.to_string();
                    if text.trim().is_empty() {
                        continue;
                    }
                    if text.chars().count() > 5000 {
                        return Err("文本过长，最多 5000 字");
                    }
                    let hidden = range
                        .GetAttributeValue(UIA_IsHiddenAttributeId)
                        .map_err(|_| MANUAL)?;
                    if bool::try_from(&hidden).unwrap_or(true) {
                        return Err(MANUAL);
                    }
                    result.push(text);
                }
                if result.is_empty() {
                    return Err(EMPTY);
                }
                if focus() != focused
                    || !automation
                        .CompareElements(
                            &element,
                            &automation.GetFocusedElement().map_err(|_| MANUAL)?,
                        )
                        .map_err(|_| MANUAL)?
                        .as_bool()
                {
                    return Err(MANUAL);
                }
                return Ok(result.join("\n"));
            }
        }
        let Ok(parent) = automation
            .ControlViewWalker()
            .and_then(|walker| walker.GetParentElement(&node))
        else {
            break;
        };
        if parent.CurrentProcessId().ok() != element.CurrentProcessId().ok() {
            break;
        }
        node = parent;
    }
    fallback(target, focused, started)
}
pub fn capture(target: usize) -> Result<String, String> {
    static CAPTURE: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let _guard = CAPTURE.try_lock().map_err(|_| MANUAL)?;
    unsafe {
        CoInitializeEx(None, COINIT_MULTITHREADED)
            .ok()
            .map_err(|_| MANUAL)?;
        let result = read_selection(target as HWND, Instant::now());
        CoUninitialize();
        if GetForegroundWindow() as usize != target {
            return Err(MANUAL.into());
        }
        let s = clean(&result?);
        if s.is_empty() {
            Err(EMPTY.into())
        } else {
            Ok(s)
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn normalize() {
        assert_eq!(clean("  Test\r\nfoo-\nbar\n\n 谢谢  "), "Test foobar 谢谢")
    }
}
