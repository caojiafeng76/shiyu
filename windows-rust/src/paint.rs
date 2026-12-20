use super::*;
use std::cell::Cell;
use windows::{
    core::{Result, PCWSTR},
    Win32::{
        Foundation::RECT as Wr,
        Graphics::{
            Direct2D::{Common::*, *},
            DirectWrite::*,
            Dxgi::Common::DXGI_FORMAT_B8G8R8A8_UNORM,
        },
    },
};
thread_local! {pub static DARK:Cell<bool>=const{Cell::new(false)};}
pub fn palette(light: u32, dark: u32) -> u32 {
    if DARK.get() {
        dark
    } else {
        light
    }
}
pub fn rgb(v: u32) -> u32 {
    v.swap_bytes() >> 8
}
pub fn card() -> u32 {
    palette(0xeffaff, 0x172e42)
}
pub fn ink() -> u32 {
    palette(0x17354a, 0xe5f6ff)
}
fn accent() -> u32 {
    palette(0x087eac, 0x43d8d0)
}
fn color(v: u32) -> D2D1_COLOR_F {
    D2D1_COLOR_F {
        r: (v >> 16) as f32 / 255.,
        g: ((v >> 8) & 255) as f32 / 255.,
        b: (v & 255) as f32 / 255.,
        a: 1.,
    }
}
struct Canvas {
    target: ID2D1DCRenderTarget,
    write: IDWriteFactory,
}
thread_local! { static CACHE: Cell<Option<Canvas>> = const {Cell::new(None)}; }
// Release the WARP thread pool before Windows starts tearing down the process.
pub fn release() {
    CACHE.set(None)
}
fn rect(x: f32, y: f32, w: f32, h: f32) -> D2D_RECT_F {
    D2D_RECT_F {
        left: x,
        top: y,
        right: x + w,
        bottom: y + h,
    }
}
impl Canvas {
    unsafe fn create() -> Result<Self> {
        let f: ID2D1Factory = D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, None)?;
        let target = f.CreateDCRenderTarget(&D2D1_RENDER_TARGET_PROPERTIES {
            r#type: D2D1_RENDER_TARGET_TYPE_SOFTWARE,
            pixelFormat: D2D1_PIXEL_FORMAT {
                format: DXGI_FORMAT_B8G8R8A8_UNORM,
                alphaMode: D2D1_ALPHA_MODE_IGNORE,
            },
            ..Default::default()
        })?;
        let write = DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED)?;
        Ok(Self { target, write })
    }
    unsafe fn open(dc: HDC, r: RECT, scale: f32) -> Result<Self> {
        let c = match CACHE.take() {
            Some(c) => c,
            None => Self::create()?,
        };
        c.target.BindDC(
            windows::Win32::Graphics::Gdi::HDC(dc),
            &Wr {
                left: r.left,
                top: r.top,
                right: r.right,
                bottom: r.bottom,
            },
        )?;
        c.target.SetDpi(96. * scale, 96. * scale);
        c.target.BeginDraw();
        Ok(c)
    }
    unsafe fn panel(&self, r: D2D_RECT_F, fill: u32, radius: f32, border: u32) -> Result<()> {
        let shape = D2D1_ROUNDED_RECT {
            rect: r,
            radiusX: radius,
            radiusY: radius,
        };
        let brush = self.target.CreateSolidColorBrush(&color(fill), None)?;
        self.target.FillRoundedRectangle(&shape, &brush);
        brush.SetColor(&color(border));
        self.target.DrawRoundedRectangle(&shape, &brush, 1., None);
        Ok(())
    }
    unsafe fn label(
        &self,
        msg: &str,
        r: D2D_RECT_F,
        size: f32,
        fg: u32,
        bold: bool,
        center: bool,
    ) -> Result<()> {
        let font = self.write.CreateTextFormat(
            PCWSTR(
                w(if matches!(msg, "\u{e767}" | "\u{e71a}") {
                    "Segoe MDL2 Assets"
                } else {
                    "Microsoft YaHei UI"
                })
                .as_ptr(),
            ),
            None,
            if bold {
                DWRITE_FONT_WEIGHT_SEMI_BOLD
            } else {
                DWRITE_FONT_WEIGHT_NORMAL
            },
            DWRITE_FONT_STYLE_NORMAL,
            DWRITE_FONT_STRETCH_NORMAL,
            size,
            PCWSTR(w("zh-CN").as_ptr()),
        )?;
        font.SetWordWrapping(DWRITE_WORD_WRAPPING_NO_WRAP)?;
        font.SetParagraphAlignment(DWRITE_PARAGRAPH_ALIGNMENT_CENTER)?;
        if center {
            font.SetTextAlignment(DWRITE_TEXT_ALIGNMENT_CENTER)?
        }
        let brush = self.target.CreateSolidColorBrush(&color(fg), None)?;
        self.target.DrawText(
            &msg.encode_utf16().collect::<Vec<_>>(),
            &font,
            &r,
            &brush,
            D2D1_DRAW_TEXT_OPTIONS_CLIP,
            DWRITE_MEASURING_MODE_NATURAL,
        );
        Ok(())
    }
    unsafe fn finish(self) -> Result<()> {
        self.target.EndDraw(None, None)?;
        CACHE.set(Some(self));
        Ok(())
    }
}
pub unsafe fn background(hwnd: HWND, dc: HDC, r: RECT, scale: f32, kind: usize) -> Result<()> {
    let c = Canvas::open(dc, r, scale)?;
    let (x, y) = (r.right as f32 / scale, r.bottom as f32 / scale);
    let stops = [
        D2D1_GRADIENT_STOP {
            position: 0.,
            color: color(palette(0xe2f1ff, 0x101d32)),
        },
        D2D1_GRADIENT_STOP {
            position: 1.,
            color: color(palette(0x86e8d9, 0x104341)),
        },
    ];
    let collection =
        c.target
            .CreateGradientStopCollection(&stops, D2D1_GAMMA_2_2, D2D1_EXTEND_MODE_CLAMP)?;
    let brush = c.target.CreateLinearGradientBrush(
        &D2D1_LINEAR_GRADIENT_BRUSH_PROPERTIES {
            startPoint: Default::default(),
            endPoint: D2D_POINT_2F { x: x * 0.45, y },
        },
        None,
        &collection,
    )?;
    c.target.FillRectangle(&rect(0., 0., x, y), &brush);
    let glow = c.target.CreateSolidColorBrush(
        &D2D1_COLOR_F {
            r: 1.,
            g: 1.,
            b: 1.,
            a: if DARK.get() { 0.04 } else { 0.34 },
        },
        None,
    )?;
    for (cx, cy) in [(x, -x * 0.25), (-x * 0.25, y)] {
        c.target.FillEllipse(
            &D2D1_ELLIPSE {
                point: D2D_POINT_2F { x: cx, y: cy },
                radiusX: x * 0.72,
                radiusY: x * 0.72,
            },
            &glow,
        )
    }
    let edge = palette(0xffffff, 0x345266);
    if kind == 1 {
        let mid = (y * 0.47).floor();
        let direction = crate::ui::text(GetDlgItem(hwnd, 100));
        let pill = (direction.chars().count() as f32 * 11. + 26.).min(x - 218.);
        c.panel(rect(x - pill - 22., 15., pill, 32.), card(), 14., card())?;
        c.label(
            &direction,
            rect(x - pill - 16., 15., pill - 12., 32.),
            12.,
            ink(),
            false,
            true,
        )?;
        c.panel(
            rect(18., 58., x - 36., mid - 68.),
            card(),
            17.,
            if GetFocus() == GetDlgItem(hwnd, 101) {
                accent()
            } else {
                edge
            },
        )?;
        c.panel(
            rect(18., mid + 2., x - 36., y - mid - 44.),
            card(),
            17.,
            edge,
        )?;
        if GetWindowLongW(GetDlgItem(hwnd, 106), GWL_STYLE) as u32 & WS_VISIBLE == 0 {
            c.label(
                "译文将在这里显示",
                rect(20., mid + 2., x - 40., y - mid - 44.),
                15.,
                palette(0x54788c, 0x91b3c6),
                false,
                true,
            )?;
        }
        c.label(
            "Ctrl + Enter  翻译     ·     Esc  关闭",
            rect(0., y - 40., x, 36.),
            12.,
            ink(),
            false,
            true,
        )?;
    } else if kind == 2 {
        c.panel(rect(1., 1., x - 2., y - 2.), card(), 12., accent())?;
    } else {
        c.panel(rect(18., 106., x - 36., y - 195.), card(), 16., edge)?;
    }
    if kind != 2 {
        c.label(
            if kind == 1 {
                "拾语 Shiyu"
            } else {
                "拾语 Shiyu   /   设置"
            },
            rect(62., 8., x - 76., 43.),
            19.,
            ink(),
            true,
            false,
        )?;
    }
    c.finish()?;
    // Composite the ICO's alpha over the finished gradient. A separate SS_ICON
    // control would paint an opaque rectangle instead of inheriting this DC.
    if matches!(kind, 1 | 3) && GetDlgItem(hwnd, OPEN_MENU as i32).is_null() {
        let px = |n: f32| (n * scale).round() as i32;
        let size = px(32.);
        let icon = GetClassLongPtrW(hwnd, GCLP_HICON) as HICON;
        DrawIconEx(
            dc,
            px(21.),
            px(14.),
            icon,
            size,
            size,
            0,
            null_mut(),
            DI_NORMAL,
        );
    }
    Ok(())
}
pub unsafe fn button(item: &DRAWITEMSTRUCT, scale: f32) -> Result<()> {
    if item.CtlType == ODT_COMBOBOX {
        let mut r = item.rcItem;
        let selected = item.itemState & ODS_SELECTED != 0;
        let dc = item.hDC;
        SetDCBrushColor(dc, rgb(if selected { accent() } else { card() }));
        FillRect(dc, &r, GetStockObject(DC_BRUSH));
        if item.itemID != u32::MAX {
            let n = SendMessageW(item.hwndItem, CB_GETLBTEXTLEN, item.itemID as _, 0);
            if n >= 0 {
                let mut s = vec![0u16; n as usize + 1];
                SendMessageW(
                    item.hwndItem,
                    CB_GETLBTEXT,
                    item.itemID as _,
                    s.as_mut_ptr() as _,
                );
                SetBkMode(dc, TRANSPARENT as _);
                SetTextColor(
                    dc,
                    rgb(if selected {
                        palette(0xffffff, 0x072632)
                    } else {
                        ink()
                    }),
                );
                r.left += (5. * scale) as i32;
                DrawTextW(
                    dc,
                    s.as_ptr(),
                    n as _,
                    &mut r,
                    DT_LEFT | DT_SINGLELINE | DT_VCENTER | DT_NOPREFIX,
                );
            }
        }
        return Ok(());
    }
    let r = item.rcItem;
    let width = (r.right - r.left) as f32 / scale;
    let height = (r.bottom - r.top) as f32 / scale;
    let c = Canvas::open(item.hDC, r, scale)?;
    let active = matches!(item.CtlID, 105 | 230)
        || (matches!(item.CtlID, 200 | 201)
            && GetWindowLongPtrW(item.hwndItem, GWLP_USERDATA) == 1);
    let down = item.itemState & ODS_SELECTED != 0;
    let disabled = item.itemState & ODS_DISABLED != 0;
    let icon = matches!(item.CtlID, 104 | 107) && width < 52.;
    let fg = if icon && !down {
        accent()
    } else if disabled {
        0x8299a7
    } else if active || down {
        palette(0xffffff, 0x072632)
    } else {
        ink()
    };
    let bg = if active || down {
        accent()
    } else if icon {
        card()
    } else {
        palette(0xffffff, 0x244356)
    };
    c.target.Clear(Some(&color(card())));
    c.panel(
        rect(1., 1., width - 2., height - 2.),
        bg,
        8.,
        if item.itemState & ODS_FOCUS != 0 {
            accent()
        } else {
            bg
        },
    )?;
    let caption = crate::ui::text(item.hwndItem);
    let label = if icon {
        if caption == "停止" {
            "\u{e71a}"
        } else {
            "\u{e767}"
        }
    } else {
        &caption
    };
    c.label(
        label,
        rect(0., 0., width, height),
        if icon { 17. } else { 13. },
        fg,
        !icon,
        true,
    )?;
    c.finish()
}
