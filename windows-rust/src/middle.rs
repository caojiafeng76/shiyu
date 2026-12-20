//! The low-level hook and the window loop run on the same thread. Suppress
//! the original down/up as a pair: browsers can start scrolling on DOWN.
use super::*;
use std::{
    cell::{Cell, RefCell},
    collections::VecDeque,
    time::Duration,
};

// Some Windows input paths keep only the low DWORD of dwExtraInfo, even on x64.
// Never let a replayed pair re-enter the long-press state machine.
const REPLAY_TAG: u32 = 0x554D_4944;
pub(super) fn is_replay(data: &MSLLHOOKSTRUCT) -> bool {
    data.dwExtraInfo as u32 == REPLAY_TAG
}
#[derive(Clone, Copy)]
struct Hold {
    origin: POINT,
    foreground: HWND,
    start: Instant,
    event_time: u32,
    delay: u32,
    consumed: bool,
}

#[derive(Clone, Copy)]
pub(super) enum Gesture {
    Click(HWND, POINT, Instant),
    Translate(HWND, POINT),
}
thread_local! {
    static DELAY:Cell<u32> = const { Cell::new(0) };
    static HELD:Cell<Option<Hold>> = const { Cell::new(None) };
    static READY:RefCell<VecDeque<Gesture>> = const {RefCell::new(VecDeque::new())};
    static LAST_REPLAY: Cell<Option<Instant>> = const {Cell::new(None)};
}
pub(super) fn configure(enabled: bool, delay: u32) {
    DELAY.set(if enabled { delay } else { 0 });
    if !enabled {
        // The application never received DOWN. Still consume the matching UP.
        cancel();
        READY.with_borrow_mut(|events| events.clear());
    }
}
fn cancel() {
    if let Some(mut press) = HELD.get() {
        press.consumed = true;
        HELD.set(Some(press));
    }
}
fn nearby(a: POINT, b: POINT) -> bool {
    a.x.abs_diff(b.x) <= 6 && a.y.abs_diff(b.y) <= 6
}
impl Hold {
    fn finish(self, at: POINT, time: u32) -> Option<Gesture> {
        if self.consumed {
            return None;
        }
        // A release can be delivered before a low-priority WM_TIMER message.
        if time.wrapping_sub(self.event_time) >= self.delay {
            Some(Gesture::Translate(self.foreground, self.origin))
        } else if nearby(self.origin, at) {
            Some(Gesture::Click(self.foreground, at, Instant::now()))
        } else {
            None
        }
    }
}
pub(super) unsafe fn intercept(root: HWND, msg: u32, data: &MSLLHOOKSTRUCT) -> bool {
    if is_replay(data) {
        return false;
    }
    match msg {
        WM_MBUTTONDOWN => {
            if HELD.get().is_some() {
                return true;
            }
            let delay = DELAY.get();
            if delay == 0 || SetTimer(root, 1, delay, None) == 0 {
                return false;
            }
            HELD.set(Some(Hold {
                origin: data.pt,
                foreground: GetForegroundWindow(),
                start: Instant::now(),
                event_time: data.time,
                delay,
                consumed: false,
            }));
            true
        }
        WM_MBUTTONUP => {
            let Some(press) = HELD.take() else {
                return false;
            };
            KillTimer(root, 1);
            if let Some(event) = press.finish(data.pt, data.time) {
                READY.with_borrow_mut(|events| events.push_back(event));
                post(MIDDLE, 0, 0);
            }
            true
        }
        WM_MOUSEWHEEL | WM_MOUSEHWHEEL => HELD.get().is_some(),
        WM_LBUTTONDOWN | WM_RBUTTONDOWN => {
            cancel();
            false
        }
        _ => false,
    }
}
pub(super) fn next() -> Option<Gesture> {
    READY.with_borrow_mut(VecDeque::pop_front)
}
pub(super) unsafe fn timeout(root: HWND) -> Option<Gesture> {
    let mut press = HELD.get()?;
    if press.consumed {
        return None;
    }
    let elapsed = press.start.elapsed().as_millis();
    if elapsed < u128::from(press.delay) {
        // A queued timer from a previous click must not trigger a new hold early.
        SetTimer(root, 1, press.delay - elapsed as u32, None);
        return None;
    }
    press.consumed = true;
    HELD.set(Some(press));
    Some(Gesture::Translate(press.foreground, press.origin))
}
pub(super) unsafe fn replay(target: HWND, at: POINT, released: Instant) {
    // Do not click an unrelated target after a focus change, a drag or a blocked UI loop.
    let mut now = zeroed();
    if released.elapsed() > Duration::from_millis(200)
        || target.is_null()
        || target != GetForegroundWindow()
        || GetCursorPos(&mut now) == 0
        || !nearby(at, now)
    {
        return;
    }
    // Bound retries even if another input driver strips the marker completely.
    if LAST_REPLAY
        .get()
        .is_some_and(|last| last.elapsed() < Duration::from_millis(30))
    {
        return;
    }
    LAST_REPLAY.set(Some(Instant::now()));
    let inputs = [MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP].map(|flags| {
        let mut input: INPUT = zeroed();
        input.r#type = INPUT_MOUSE;
        input.Anonymous.mi.dwFlags = flags;
        input.Anonymous.mi.dwExtraInfo = REPLAY_TAG as usize;
        input
    });
    if SendInput(2, inputs.as_ptr(), size_of::<INPUT>() as _) == 1 {
        SendInput(1, &inputs[1], size_of::<INPUT>() as _);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn sample(delay: u32) -> Hold {
        Hold {
            origin: POINT { x: 30, y: 50 },
            foreground: null_mut(),
            start: Instant::now(),
            event_time: u32::MAX - 100,
            delay,
            consumed: false,
        }
    }
    #[test]
    fn boundary_and_wraparound() {
        for delay in [200, 300, 500] {
            let mut h = sample(delay);
            let end = h.event_time.wrapping_add(delay);
            assert!(matches!(
                h.finish(h.origin, end - 1),
                Some(Gesture::Click(..))
            ));
            assert!(matches!(
                h.finish(h.origin, end),
                Some(Gesture::Translate(..))
            ));
            assert!(h.finish(POINT { x: 100, y: 90 }, end - 1).is_none());
            h.consumed = true;
            assert!(h.finish(h.origin, end + 1).is_none());
        }
    }
    #[test]
    fn wheel_passthrough_and_pause() {
        unsafe {
            let mut data: MSLLHOOKSTRUCT = zeroed();
            let root = null_mut();
            configure(false, 200);
            assert!(!intercept(root, WM_MBUTTONDOWN, &data));
            assert!(!intercept(root, WM_MOUSEWHEEL, &data));
            configure(true, 200);
            HELD.set(Some(sample(200)));
            assert!(intercept(root, WM_MOUSEWHEEL, &data));
            assert!(intercept(root, WM_MOUSEHWHEEL, &data));
            data.dwExtraInfo = 0x5348_4959_554D_4944;
            assert!(is_replay(&data));
            data.dwExtraInfo &= u32::MAX as usize;
            assert!(is_replay(&data));
            assert!(!intercept(root, WM_MBUTTONDOWN, &data));
            assert!(!intercept(root, WM_MBUTTONUP, &data));
            data.dwExtraInfo = 0;
            configure(false, 200);
            assert!(intercept(root, WM_MBUTTONUP, &data));
            assert!(next().is_none());
            assert!(!intercept(root, WM_MOUSEWHEEL, &data));
            assert!(!intercept(root, WM_MBUTTONUP, &data));
        }
    }
}
