use super::*;
use base64::{engine::general_purpose::STANDARD, Engine};
use serde_json::{json, Value};
use std::{
    env, fs,
    path::{Path, PathBuf},
};
use windows_sys::Win32::{Security::Cryptography::*, System::Registry::*};
pub const ZH: [(&str, &str); 4] = [
    ("甜美桃子", "zh_female_tianmeitaozi_uranus_bigtts"),
    ("小何", "zh_female_xiaohe_uranus_bigtts"),
    ("Vivi", "zh_female_vv_uranus_bigtts"),
    ("云舟", "zh_male_m191_uranus_bigtts"),
];
pub const EN: [(&str, &str); 3] = [
    ("Dacey", "en_female_dacey_uranus_bigtts"),
    ("Tim", "en_male_tim_uranus_bigtts"),
    ("Stokie", "en_female_stokie_uranus_bigtts"),
];
pub const RATES: [&str; 6] = ["-50%", "-25%", "+0%", "+25%", "+50%", "+100%"];
pub const LANGS: [&str; 5] = ["简体中文", "繁體中文", "English", "日本語", "한국어"];
pub const MODELS: [&str; 2] = ["deepseek-chat", "deepseek-reasoner"];
pub const OPENAI_DEFAULT: &str = "gpt-6-luna";

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Provider {
    DeepSeek,
    OpenAI,
}
impl Provider {
    pub fn selected(cfg: &Value) -> Self {
        match string(cfg, "/translation_provider") {
            "openai" => Self::OpenAI,
            _ => Self::DeepSeek,
        }
    }
    pub fn check_key(self, cfg: &Value) -> Result<(), &'static str> {
        match self {
            Self::OpenAI if string(cfg, "/openai/key_dpapi").trim().is_empty() => {
                Err("请在设置中填写 OpenAI API Key")
            }
            Self::DeepSeek if string(cfg, "/api_key").trim().is_empty() => {
                Err("请在设置中填写 DeepSeek API Key")
            }
            _ => Ok(()),
        }
    }
    pub fn model(self, cfg: &Value) -> &str {
        match self {
            Self::OpenAI => match string(cfg, "/openai/model").trim() {
                "" => OPENAI_DEFAULT,
                name => name,
            },
            Self::DeepSeek => match string(cfg, "/model") {
                "deepseek-chat" | "deepseek-reasoner" | "" => "deepseek-flash",
                name => name,
            },
        }
    }
}
pub fn defaults() -> Value {
    let mut v: Value = serde_json::from_str(include_str!("../../config.example.json")).unwrap();
    v["api_key"] = json!("");
    v["translation_provider"] = json!("deepseek");
    v["openai"] = json!({"model":OPENAI_DEFAULT,"key_dpapi":""});
    v
}
pub fn string<'a>(v: &'a Value, p: &str) -> &'a str {
    v.pointer(p).and_then(Value::as_str).unwrap_or_default()
}
pub fn number(v: &Value, p: &str) -> i32 {
    v.pointer(p).and_then(Value::as_i64).unwrap_or_default() as i32
}
fn merge(dst: &mut Value, src: &Value) {
    if let (Some(a), Some(b)) = (dst.as_object_mut(), src.as_object()) {
        for (k, v) in b {
            match a.get_mut(k) {
                Some(x) => merge(x, v),
                None => {
                    a.insert(k.clone(), v.clone());
                }
            }
        }
    } else if std::mem::discriminant(dst) == std::mem::discriminant(src) {
        *dst = src.clone()
    }
}
pub fn read(path: &Path) -> Result<Value, String> {
    let mut cfg = defaults();
    if !path.try_exists().map_err(|_| "无法访问配置")? {
        return Ok(cfg);
    }
    let old: Value = serde_json::from_str(
        fs::read_to_string(path)
            .map_err(|_| "无法读取配置")?
            .trim_start_matches('\u{feff}'),
    )
    .map_err(|_| "配置损坏，原文件已保留")?;
    if !old.is_object() {
        return Err("配置格式错误".into());
    }
    if old.get("translation_provider").is_some()
        && !matches!(string(&old, "/translation_provider"), "deepseek" | "openai")
    {
        return Err("无法识别翻译服务商，原配置已保留".into());
    }
    merge(&mut cfg, &old);
    if cfg["api_key"] == "your-deepseek-api-key-here" {
        cfg["api_key"] = json!("")
    }
    cfg["speech"].as_object_mut().unwrap().remove("voice");
    for (p, l, h, d) in [
        ("/popup/font_size", 10, 28, 14),
        ("/popup/width", 240, 900, 380),
        ("/popup/auto_close_seconds", 0, 60, 8),
    ] {
        if !matches!(cfg.pointer(p).and_then(Value::as_i64),Some(n) if (l..=h).contains(&n)) {
            *cfg.pointer_mut(p).unwrap() = json!(d)
        }
    }
    if !matches!(number(&cfg, "/hook/long_press_ms"), 200 | 300 | 500) {
        cfg["hook"]["long_press_ms"] = json!(500)
    }
    if !RATES.contains(&string(&cfg, "/speech/rate")) {
        cfg["speech"]["rate"] = json!("+0%")
    }
    for (k, list) in [("voice_zh", &ZH[..]), ("voice_en", &EN[..])] {
        if !list.iter().any(|x| cfg["speech"][k] == x.1) {
            cfg["speech"][k] = json!(list[0].1)
        }
    }
    cfg["popup"]["opacity"] = json!(cfg["popup"]["opacity"]
        .as_f64()
        .unwrap_or(0.95)
        .clamp(0.5, 1.0));
    Ok(cfg)
}
pub fn paths() -> (PathBuf, PathBuf) {
    let exe = env::current_exe().unwrap();
    let root = exe.parent().unwrap();
    let legacy = root.join("config.json");
    if ["ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"]
        .iter()
        .filter_map(env::var_os)
        .any(|pf| {
            root.to_string_lossy()
                .to_lowercase()
                .as_str()
                .starts_with(&(pf.to_string_lossy().to_lowercase() + "\\"))
        })
    {
        if let Some(local) = env::var_os("LOCALAPPDATA") {
            let file = PathBuf::from(local).join("fanyi-app/config.json");
            return installed_paths(legacy, file);
        }
    }
    (legacy.clone(), legacy)
}
fn installed_paths(legacy: PathBuf, file: PathBuf) -> (PathBuf, PathBuf) {
    let source = if matches!(file.try_exists(), Ok(false)) {
        legacy
    } else {
        file.clone()
    };
    (source, file)
}
pub fn secret(token: &str, encrypt: bool) -> Result<String, String> {
    if token.is_empty() {
        return Ok(String::new());
    }
    let mut data = if encrypt {
        token.as_bytes().to_vec()
    } else {
        STANDARD.decode(token).map_err(|_| "无效密文")?
    };
    unsafe {
        let input = CRYPT_INTEGER_BLOB {
            cbData: data.len() as u32,
            pbData: data.as_mut_ptr(),
        };
        let mut out = std::mem::zeroed();
        let ok = if encrypt {
            CryptProtectData(
                &input,
                w("fanyi-app").as_ptr(),
                null(),
                null(),
                null(),
                1,
                &mut out,
            )
        } else {
            CryptUnprotectData(&input, null_mut(), null(), null(), null(), 1, &mut out)
        };
        if ok == 0 {
            return Err("Windows 密钥处理失败，请重新填写".into());
        }
        let bytes = std::slice::from_raw_parts(out.pbData, out.cbData as usize);
        let result = if encrypt {
            Ok(STANDARD.encode(bytes))
        } else {
            String::from_utf8(bytes.to_vec()).map_err(|_| "无效密文".into())
        };
        LocalFree(out.pbData.cast());
        result
    }
}
const RUN: &str = r"Software\Microsoft\Windows\CurrentVersion\Run";
pub fn autostart() -> bool {
    unsafe {
        let mut n = 0;
        RegGetValueW(
            HKEY_CURRENT_USER,
            w(RUN).as_ptr(),
            w("Shiyu").as_ptr(),
            RRF_RT_REG_SZ,
            null_mut(),
            null_mut(),
            &mut n,
        ) == 0
            && n > 2
    }
}
pub fn dark() -> bool {
    unsafe {
        let mut n = 4;
        let mut val = 1u32;
        RegGetValueW(
            HKEY_CURRENT_USER,
            w(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize").as_ptr(),
            w("AppsUseLightTheme").as_ptr(),
            RRF_RT_REG_DWORD,
            null_mut(),
            (&mut val as *mut u32).cast(),
            &mut n,
        ) == 0
            && val == 0
    }
}
fn set_run(on: bool) -> bool {
    unsafe {
        let mut key = null_mut();
        if RegCreateKeyW(HKEY_CURRENT_USER, w(RUN).as_ptr(), &mut key) != 0 {
            return false;
        }
        let name = w("Shiyu");
        let status = if on {
            let arg = w(&format!("\"{}\"", env::current_exe().unwrap().display()));
            RegSetValueExW(
                key,
                name.as_ptr(),
                0,
                REG_SZ,
                arg.as_ptr().cast(),
                (arg.len() * 2) as u32,
            )
        } else {
            RegDeleteValueW(key, name.as_ptr())
        };
        RegCloseKey(key);
        status == 0 || (!on && status == ERROR_FILE_NOT_FOUND)
    }
}
pub fn save(path: &Path, v: &Value, system: bool) -> Result<(), String> {
    let tmp = path.with_extension(format!("{}.tmp", std::process::id()));
    let before = autostart();
    let after = v["autostart"] == true;
    let changed = system && before != after;
    fs::create_dir_all(path.parent().unwrap()).map_err(|_| "无法创建配置目录")?;
    let mut file = fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(&tmp)
        .map_err(|_| "无法创建临时配置")?;
    let result = (|| {
        use std::io::Write;
        file.write_all(&serde_json::to_vec_pretty(v).unwrap())
            .and_then(|_| file.sync_all())
            .map_err(|_| "无法写入配置")?;
        drop(file);
        if changed && !set_run(after) {
            return Err("无法修改开机自启".into());
        }
        if fs::rename(&tmp, path).is_err() {
            if changed && !set_run(before) {
                return Err("保存失败，请检查开机自启".into());
            }
            return Err("保存失败，已保留原配置".into());
        }
        Ok(())
    })();
    if result.is_err() {
        let _ = fs::remove_file(tmp);
    }
    result
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn damaged_and_legacy() {
        let dir = env::temp_dir().join(format!("shiyu-config-{}", std::process::id()));
        fs::create_dir(&dir).unwrap();
        let old = dir.join("old.json");
        let local = dir.join("user.json");
        fs::write(
            &old,
            r#"{"popup":{"width":624},"speech":{"rate":"bad","key_dpapi":"broken!"}}"#,
        )
        .unwrap();
        let (read_path, write_path) = installed_paths(old.clone(), local.clone());
        assert_eq!(read_path, old);
        assert_eq!(write_path, local);
        let v = read(&read_path).unwrap();
        assert_eq!(v["popup"]["width"], 624);
        assert_eq!(v["speech"]["rate"], "+0%");
        save(&local, &v, false).unwrap();
        assert_eq!(read(&local).unwrap()["speech"]["key_dpapi"], "broken!");
        assert_eq!(installed_paths(old.clone(), local.clone()).0, local);
        let before = fs::read(&local).unwrap();
        let mut perm = fs::metadata(&local).unwrap().permissions();
        let orig = perm.clone();
        perm.set_readonly(true);
        fs::set_permissions(&local, perm).unwrap();
        assert!(save(&local, &defaults(), false).is_err());
        assert_eq!(fs::read(&local).unwrap(), before);
        fs::set_permissions(&local, orig).unwrap();
        fs::write(&local, r#"{"translation_provider":"unknown"}"#).unwrap();
        assert!(read(&local).is_err());
        fs::write(&local, "{").unwrap();
        assert!(read(&local).is_err());
        fs::remove_file(old).unwrap();
        fs::remove_file(local).unwrap();
        fs::remove_dir(dir).unwrap();
    }
    #[test]
    #[ignore = "run python -m scripts.test_windows_config"]
    fn python_round_trip() {
        let dir = env::var_os("SHIYU_LEGACY_FIXTURE").unwrap();
        let dir = PathBuf::from(dir);
        let mut v = read(&dir.join("legacy.json")).unwrap();
        assert_eq!(v["api_key"], "example-deepseek");
        assert_eq!(
            secret(string(&v, "/speech/key_dpapi"), false).unwrap(),
            "example-speech"
        );
        v["speech"]["key_dpapi"] = json!(secret("second-speech", true).unwrap());
        v["popup"]["width"] = json!(568);
        save(&dir.join("rust.json"), &v, false).unwrap();
    }
    #[test]
    fn migration() {
        let file = env::temp_dir().join(format!("shiyu-test-{}.json", std::process::id()));
        fs::write(
            &file,
            r#"{"api_key":"sample","extra":23,"speech":{"rate":"+25%","voice":"old"}}"#,
        )
        .unwrap();
        let mut c = read(&file).unwrap();
        assert!(Provider::selected(&c) == Provider::DeepSeek);
        assert_eq!(Provider::OpenAI.model(&c), OPENAI_DEFAULT);
        c["translation_provider"] = json!("openai");
        c["openai"]["key_dpapi"] = json!(secret("fixture-openai", true).unwrap());
        c["openai"]["model"] = json!("custom-text");
        assert_eq!(c["extra"], 23);
        assert_eq!(c["speech"]["rate"], "+25%");
        assert!(c["speech"]["voice"].is_null());
        c["speech"]["key_dpapi"] = json!(secret("test-token", true).unwrap());
        save(&file, &c, false).unwrap();
        let raw = fs::read_to_string(&file).unwrap();
        assert!(!raw.contains("fixture-openai"));
        let reloaded = read(&file).unwrap();
        assert!(Provider::selected(&reloaded) == Provider::OpenAI);
        assert_eq!(reloaded["api_key"], "sample");
        assert_eq!(Provider::OpenAI.model(&reloaded), "custom-text");
        assert_eq!(
            secret(string(&reloaded, "/openai/key_dpapi"), false).unwrap(),
            "fixture-openai"
        );
        assert!(!raw.contains("test-token"));
        assert_eq!(
            secret(string(&read(&file).unwrap(), "/speech/key_dpapi"), false).unwrap(),
            "test-token"
        );
        assert!(secret("!!!", false).is_err());
        fs::remove_file(file).unwrap();
    }
}
