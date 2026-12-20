use crate::{audio::Player, config::*};
use base64::{engine::general_purpose::STANDARD, Engine};
use reqwest::{Client, Response};
use serde_json::{json, Value};
use std::{
    net::{Ipv4Addr, SocketAddr},
    sync::{Mutex, OnceLock},
    time::{Duration, Instant},
};
use tokio::sync::oneshot;
type Answer = Result<String, String>;
pub type Cancel = oneshot::Sender<()>;
type Job = Box<dyn FnOnce() + Send>;
// A single persistent reactor keeps the HTTPS pool alive and owns the non-Send WinMM device.
fn worker() -> &'static tokio::sync::mpsc::UnboundedSender<Job> {
    static QUEUE: OnceLock<tokio::sync::mpsc::UnboundedSender<Job>> = OnceLock::new();
    QUEUE.get_or_init(|| {
        let (tx, mut rx) = tokio::sync::mpsc::unbounded_channel::<Job>();
        std::thread::spawn(move || {
            let rt = tokio::runtime::Builder::new_current_thread()
                .enable_all()
                .build()
                .expect("network runtime");
            tokio::task::LocalSet::new().block_on(&rt, async move {
                while let Some(job) = rx.recv().await {
                    job()
                }
            });
        });
        tx
    })
}
pub fn run<F: FnOnce(Answer) + Send + 'static>(
    cfg: Value,
    text: String,
    speech: Option<Voice>,
    done: F,
) -> Cancel {
    let (tx, rx) = oneshot::channel();
    let task = Box::new(move || {
        tokio::task::spawn_local(async move {
            let outcome = tokio::select! {biased;
            _=rx=>Err("已取消".into()),
            v=async{if let Some(voice)=speech{say(&cfg,&text,voice).await}else{translate(&cfg,&text).await}}=>v};
            done(outcome);
        });
    });
    worker().send(task).expect("network thread");
    tx
}
fn client(ip: Option<Ipv4Addr>) -> Result<Client, String> {
    static POOL: OnceLock<Client> = OnceLock::new();
    if ip.is_none() {
        if let Some(c) = POOL.get() {
            return Ok(c.clone());
        }
    }
    let mut b = Client::builder()
        .redirect(reqwest::redirect::Policy::none())
        .connect_timeout(Duration::from_secs(5))
        .read_timeout(Duration::from_secs(30));
    if let Some(addr) = ip {
        b = b
            .no_proxy()
            .resolve(HOST, SocketAddr::new(addr.into(), 443))
    }
    let built = b.build().map_err(|_| "无法初始化网络连接")?;
    if ip.is_none() {
        let _ = POOL.set(built.clone());
    }
    Ok(built)
}
pub fn model(name: &str) -> &str {
    match name {
        "deepseek-chat" | "deepseek-reasoner" | "" => "deepseek-flash",
        x => x,
    }
}
fn body(cfg: &Value, text: &str) -> Result<Value, String> {
    let text = text.trim();
    if text.is_empty() {
        return Err("请输入要翻译的文本".into());
    }
    if text.chars().count() > 5000 {
        return Err("文本过长，最多 5000 字".into());
    }
    let lang = string(cfg, "/target_language");
    let m = string(cfg, "/model");
    let mut body = json!({"model":model(m),"stream":false,"messages":[{"role":"system","content":format!("你是专业翻译，将用户输入翻译成{lang}，只返回译文，不加解释、不加引号。若输入已是{lang}，则翻译成英文。")},{"role":"user","content":text}]});
    if MODELS.contains(&m) || m.is_empty() {
        body["thinking"] = json!({"type":if m==MODELS[1]{"enabled"}else{"disabled"}})
    }
    if m == MODELS[0] {
        body["temperature"] = json!(1.3)
    }
    Ok(body)
}
fn http_err(status: u16) -> String {
    match status {
        400 | 404 | 422 => "请求参数或模型无效，请检查设置",
        401 | 403 => "API Key 无效或未授权",
        402 => "账号余额不足",
        429 => "请求过于频繁，请稍后重试",
        500..=599 => "服务暂不可用，请稍后重试",
        _ => "服务请求失败",
    }
    .into()
}
fn net(e: reqwest::Error) -> String {
    if e.is_timeout() {
        "请求超时，请稍后重试"
    } else {
        "网络连接失败，请检查网络"
    }
    .into()
}
async fn translate(cfg: &Value, text: &str) -> Answer {
    let b = body(cfg, text)?;
    let key = string(cfg, "/api_key").trim();
    if key.is_empty() {
        return Err("请在设置中填写 DeepSeek API Key".into());
    }
    send_translation(
        &client(None)?,
        "https://api.deepseek.com/chat/completions",
        key,
        &b,
    )
    .await
}
async fn send_translation(c: &Client, url: &str, key: &str, b: &Value) -> Answer {
    let res = c
        .post(url)
        .timeout(Duration::from_secs(60))
        .bearer_auth(key)
        .json(b)
        .send()
        .await
        .map_err(net)?;
    if !res.status().is_success() {
        return Err(http_err(res.status().as_u16()));
    }
    let v: Value = res.json().await.map_err(|_| "翻译响应格式错误")?;
    let result = string(&v, "/choices/0/message/content").trim();
    if result.is_empty() {
        Err("没有返回译文，请重试".into())
    } else {
        Ok(result.into())
    }
}
fn language(text: &str) -> &'static str {
    if text
        .chars()
        .any(|c| matches!(c,'\u{3040}'..='\u{30ff}'|'\u{ac00}'..='\u{d7af}'))
    {
        return "auto";
    }
    if text
        .chars()
        .any(|c| matches!(c,'\u{3400}'..='\u{9fff}'|'\u{f900}'..='\u{faff}'))
    {
        return "zh";
    }
    if !text.chars().any(char::is_alphabetic) {
        return "zh";
    }
    // Classify letters, not punctuation. Web selections often contain smart quotes,
    // a non-breaking space, emoji or a typographic dash. Keep the spoken text intact.
    let mut sample = String::new();
    let mut accented = false;
    for c in text.chars().take(2048) {
        if c.is_ascii_alphabetic() {
            sample.push(c.to_ascii_lowercase())
        } else if c.is_alphabetic() {
            if !matches!(c,'\u{00c0}'..='\u{024f}'|'\u{1e00}'..='\u{1eff}') {
                return "auto";
            }
            accented = true;
            sample.push(c);
        } else if !sample.ends_with(' ') {
            sample.push(' ')
        }
    }
    let sample = sample.trim();
    if sample.is_empty() {
        return "auto";
    }
    if sample.split_whitespace().any(|word| {
        matches!(
            word,
            "the"
                | "this"
                | "is"
                | "and"
                | "with"
                | "you"
                | "my"
                | "hello"
                | "world"
                | "english"
                | "i"
                | "your"
                | "we"
                | "they"
                | "please"
                | "don"
                | "let"
        )
    }) {
        return "en";
    }
    // Short Latin phrases are noisy. Keep clear non-English greetings on automatic
    // recognition, but do not send every low-confidence English phrase to the Chinese speaker.
    if sample.split_whitespace().any(|word| {
        matches!(
            word,
            "bonjour"
                | "merci"
                | "salut"
                | "hola"
                | "gracias"
                | "buenos"
                | "buenas"
                | "guten"
                | "danke"
                | "hallo"
                | "ciao"
                | "grazie"
                | "buongiorno"
                | "obrigado"
                | "bom"
        )
    }) {
        return "auto";
    }
    if !accented && !sample.contains(' ') {
        return "en";
    }
    use whatlang::Lang::{Deu, Eng, Fra, Ita, Por, Spa};
    let detected =
        whatlang::Detector::with_allowlist(vec![Eng, Fra, Spa, Deu, Ita, Por]).detect(sample);
    match detected {
        Some(info) if info.lang() == Eng => "en",
        Some(info) if info.confidence() >= 0.5 => "auto",
        _ if accented => "auto",
        _ => "en",
    }
}
#[derive(Clone, Copy)]
pub struct Voice {
    pub name: &'static str,
    speaker: &'static str,
    auto: bool,
    rate: i32,
}
impl Voice {
    pub fn select(cfg: &Value, text: &str, preview: &str) -> Self {
        let lang = if preview.is_empty() {
            language(text)
        } else {
            preview
        };
        let (options, field) = if lang == "en" {
            (&EN[..], "/speech/voice_en")
        } else {
            (&ZH[..], "/speech/voice_zh")
        };
        let (name, speaker) = options
            .iter()
            .copied()
            .find(|(_, id)| *id == string(cfg, field))
            .unwrap_or(options[0]);
        let rate = string(cfg, "/speech/rate")
            .trim_end_matches('%')
            .parse()
            .unwrap_or_default();
        Self {
            name,
            speaker,
            auto: lang == "auto",
            rate,
        }
    }
    pub(super) fn payload(self, part: &str) -> Value {
        let mut b = json!({"req_params":{"text":part,"speaker":self.speaker,"audio_params":{"format":"pcm","sample_rate":24000,"speech_rate":self.rate}}});
        if self.auto {
            b["req_params"]["additions"] = json!(r#"{"enable_auto_language_recognition":true}"#)
        }
        b
    }
}
fn split(mut text: &str) -> Vec<&str> {
    let mut parts = vec![];
    while text.len() > 1024 {
        let mut sentence = 0;
        let mut space = 0;
        let mut end = 0;
        for (i, c) in text.char_indices() {
            let pos = i + c.len_utf8();
            if pos > 1024 {
                break;
            }
            end = pos;
            if "。！？!?\n".contains(c)
                || (c == '.' && text[pos..].starts_with(char::is_whitespace))
            {
                sentence = pos
            }
            if c.is_whitespace() || "，,；;".contains(c) {
                space = pos
            }
        }
        let cut = if sentence > 0 {
            sentence
        } else if space > 0 {
            space
        } else {
            end
        };
        parts.push(&text[..cut]);
        text = &text[cut..];
    }
    parts.push(text);
    parts
}
const HOST: &str = "openspeech.bytedance.com";
fn request(c: &Client, key: &str, payload: &Value) -> reqwest::RequestBuilder {
    let uuid = unsafe { windows::Win32::System::Com::CoCreateGuid() }.unwrap_or_default();
    c.post("https://openspeech.bytedance.com/api/v3/tts/unidirectional")
        .header("X-Api-Key", key)
        .header("X-Api-Resource-Id", "seed-tts-2.0")
        .header("X-Api-Request-Id", format!("{uuid:?}"))
        .json(payload)
}
async fn connect(c: &Client, key: &str, b: &Value) -> Result<Response, String> {
    static ROUTE: OnceLock<Mutex<Option<(Ipv4Addr, Instant)>>> = OnceLock::new();
    let route = ROUTE.get_or_init(|| Mutex::new(None));
    let cached = *route.lock().unwrap();
    if let Some((ip, t)) = cached {
        if Instant::now() < t {
            match request(&client(Some(ip))?, key, b).send().await {
                Err(e) if e.is_connect() => *route.lock().unwrap() = None,
                v => return v.map_err(net),
            }
        }
    }
    match request(c, key, b).send().await {
        Err(e) if e.is_connect() => {}
        v => return v.map_err(net),
    }
    let dns: Value = c
        .get("https://dns.alidns.com/resolve")
        .query(&[("name", HOST), ("type", "A")])
        .timeout(Duration::from_secs(4))
        .send()
        .await
        .map_err(net)?
        .json()
        .await
        .map_err(net)?;
    for rec in dns["Answer"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|r| r["type"] == 1)
        .take(2)
    {
        let Ok(ip) = string(rec, "/data").parse::<Ipv4Addr>() else {
            continue;
        };
        if ip.is_loopback()
            || ip.is_private()
            || ip.is_link_local()
            || ip.is_multicast()
            || ip.is_documentation()
            || ip.octets()[0] == 0
            || ip.octets()[0] >= 240
        {
            continue;
        }
        match request(&client(Some(ip))?, key, b).send().await {
            Err(e) if e.is_connect() => continue,
            Ok(v) => {
                *route.lock().unwrap() = Some((
                    ip,
                    Instant::now()
                        + Duration::from_secs(rec["TTL"].as_u64().unwrap_or(10).clamp(1, 300)),
                ));
                return Ok(v);
            }
            Err(e) => return Err(net(e)),
        }
    }
    Err("豆包网络连接失败".into())
}
fn frame(buf: &mut Vec<u8>) -> Result<Option<Value>, String> {
    let mut stream = serde_json::Deserializer::from_slice(buf).into_iter::<Value>();
    match stream.next() {
        Some(Ok(v)) => {
            let n = stream.byte_offset();
            buf.drain(..n);
            Ok(Some(v))
        }
        Some(Err(e)) if !e.is_eof() => Err("语音响应格式错误".into()),
        _ => Ok(None),
    }
}
fn failure(v: &Value, status: u16) -> String {
    let msg = v.to_string().to_lowercase();
    if ["quota", "balance", "insufficient", "额度", "余额"]
        .iter()
        .any(|s| msg.contains(s))
    {
        "豆包额度不足".into()
    } else if msg.contains("speaker") || msg.contains("resource") || msg.contains("音色") {
        "请检查豆包音色权限".into()
    } else if msg.contains("auth") || msg.contains("api key") {
        http_err(401)
    } else if msg.contains("concurren") {
        http_err(429)
    } else if msg.contains("40402003") {
        "朗读文本过长".into()
    } else {
        http_err(status)
    }
}
async fn say(cfg: &Value, text: &str, voice: Voice) -> Answer {
    let key = secret(string(cfg, "/speech/key_dpapi"), false)?;
    if key.is_empty() {
        return Err("请在设置中填写豆包语音 API Key".into());
    }
    let c = client(None)?;
    static PLAY: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());
    let _guard = PLAY.lock().await;
    let mut player = Player::new();
    for part in split(text.trim()) {
        if part.trim().is_empty() {
            continue;
        }
        let b = voice.payload(part);
        let r = connect(&c, &key, &b).await?;
        receive_audio(r, &mut player).await?;
    }
    player.finish().await?;
    Ok(String::new())
}
trait AudioSink {
    async fn write(&mut self, bytes: Vec<u8>) -> Result<(), String>;
}
impl AudioSink for Player {
    async fn write(&mut self, bytes: Vec<u8>) -> Result<(), String> {
        self.push(bytes).await
    }
}
async fn receive_audio(mut r: Response, player: &mut impl AudioSink) -> Result<(), String> {
    let status = r.status().as_u16();
    if !r.status().is_success() {
        return Err(failure(&r.json().await.unwrap_or(Value::Null), status));
    }
    let mut buf = vec![];
    let mut received = false;
    'data: loop {
        let bytes = r.chunk().await.map_err(net)?.ok_or("豆包语音流中断")?;
        buf.extend_from_slice(&bytes);
        if buf.len() > 8 * 1024 * 1024 {
            return Err("语音响应过大".into());
        }
        while let Some(v) = frame(&mut buf)? {
            if !v.is_object() {
                return Err("语音响应格式错误".into());
            }
            let code = match v.get("code") {
                Some(x) => x.as_i64().ok_or("语音响应格式错误")?,
                None => 0,
            };
            if code != 0 && code != 20000000 {
                return Err(failure(&v, status));
            }
            if let Some(s) = v["data"].as_str().filter(|s| !s.is_empty()) {
                player
                    .write(STANDARD.decode(s).map_err(|_| "音频数据损坏")?)
                    .await?;
                received = true;
            }
            if code == 20000000 {
                if !received {
                    return Err("未返回音频".into());
                }
                break 'data;
            }
        }
    }
    Ok(())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn models() {
        let mut v = defaults();
        let b = body(&v, &"😀".repeat(5000)).unwrap();
        assert_eq!(b["model"], "deepseek-flash");
        assert_eq!(b["thinking"]["type"], "disabled");
        v["model"] = json!("deepseek-reasoner");
        assert_eq!(body(&v, "abc").unwrap()["thinking"]["type"], "enabled");
        assert!(body(&v, &"中".repeat(5001)).is_err());
        assert!(body(&v, " ").is_err())
    }
    #[test]
    fn chunks() {
        let s = "The sentence. 汉字。😀".repeat(500);
        let parts = split(&s);
        assert_eq!(parts.concat(), s);
        assert!(parts.iter().all(|p| p.len() <= 1024));
    }
    #[test]
    fn languages() {
        for (s, l) in [
            ("Hello world!", "en"),
            ("Don’t worry.", "en"),
            ("I’m fine.", "en"),
            ("Take care.", "en"),
            ("Great job!", "en"),
            ("Open settings", "en"),
            ("Machine learning", "en"),
            ("“Thanks a lot!”", "en"),
            ("Hello，world！", "en"),
            ("We’re ready — let’s begin. 😊", "en"),
            ("Bonjour le monde !", "auto"),
            ("Guten Morgen", "auto"),
            ("Привет", "auto"),
            ("한국어", "auto"),
            ("mixed中文", "zh"),
            ("Bonjour le monde", "auto"),
            ("こんにちは", "auto"),
            ("你好", "zh"),
            ("Hola mundo", "auto"),
        ] {
            assert_eq!(language(s), l, "{s}")
        }
    }
    #[test]
    fn voice_requests() {
        let mut cfg = defaults();
        cfg["speech"]["rate"] = json!("+50%");
        let c = Client::builder().no_proxy().build().unwrap();
        for (text, lang_hint, expected) in [
            ("Don’t worry.", "", EN[0]),
            ("不用担心。", "", ZH[0]),
            ("Take care.", "", EN[0]),
            ("保重。", "", ZH[0]),
            ("Hello", "zh", ZH[0]),
            ("你好", "en", EN[0]),
        ] {
            let v = Voice::select(&cfg, text, lang_hint);
            let req = request(&c, "example", &v.payload(text)).build().unwrap();
            let body: Value =
                serde_json::from_slice(req.body().unwrap().as_bytes().unwrap()).unwrap();
            assert_eq!(body["req_params"]["speaker"], expected.1);
            assert_eq!(v.name, expected.0);
            assert_eq!(body["req_params"]["text"], text);
            assert_eq!(body["req_params"]["audio_params"]["speech_rate"], 50);
            assert!(body["req_params"]["additions"].is_null());
        }
        cfg["speech"]["voice_en"] = json!(EN[1].1);
        cfg["speech"]["voice_zh"] = json!(ZH[3].1);
        for (text, expected) in [("Good night!", EN[1]), ("晚安！", ZH[3])] {
            let voice = Voice::select(&cfg, text, "");
            assert_eq!(voice.payload(text)["req_params"]["speaker"], expected.1);
            assert_eq!(voice.name, expected.0);
        }
        assert!(Voice::select(&cfg, "Hola mundo", "").auto);
    }
    #[test]
    fn frames() {
        let mut b = b"{\"code\":".to_vec();
        assert!(frame(&mut b).unwrap().is_none());
        b.extend_from_slice(b"0}{\"code\":20000000}");
        assert_eq!(frame(&mut b).unwrap().unwrap()["code"], 0);
        assert_eq!(frame(&mut b).unwrap().unwrap()["code"], 20000000)
    }

    use std::io::{Read, Write};
    use std::net::TcpListener;
    fn fixture(status: u16, first: &'static str, last: &'static str, delay: u64) -> String {
        let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
        let url = format!("http://{}", listener.local_addr().unwrap());
        std::thread::spawn(move || {
            let (mut stream, _) = listener.accept().unwrap();
            stream
                .set_read_timeout(Some(Duration::from_secs(2)))
                .unwrap();
            let mut buf = [0u8; 4096];
            let bytes = stream.read(&mut buf).unwrap();
            assert!(bytes > 0);
            let _ = write!(
                stream,
                "HTTP/1.1 {status} Test\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{first}",
                first.len() + last.len()
            );
            std::thread::sleep(Duration::from_millis(delay));
            let _ = stream.write_all(last.as_bytes());
        });
        url
    }
    #[tokio::test(flavor = "current_thread")]
    async fn translation_responses() {
        let c = Client::builder()
            .no_proxy()
            .read_timeout(Duration::from_millis(500))
            .build()
            .unwrap();
        let req = body(&defaults(), "sample").unwrap();
        let ok = r#"{"choices":[{"message":{"reasoning_content":"忽略","content":"你好"}}]}"#;
        assert_eq!(
            send_translation(&c, &fixture(200, ok, "", 0), "fixture", &req)
                .await
                .unwrap(),
            "你好"
        );
        for code in [401, 402, 429, 500, 503] {
            let error = send_translation(
                &c,
                &fixture(code, "private content", "", 0),
                "fixture",
                &req,
            )
            .await
            .unwrap_err();
            assert_eq!(error, http_err(code))
        }
        for data in ["{}", "<html>"] {
            assert!(
                send_translation(&c, &fixture(200, data, "", 0), "fixture", &req)
                    .await
                    .is_err()
            );
        }
        let url = fixture(200, "", ok, 800);
        assert!(send_translation(&c, &url, "fixture", &req).await.is_err());
    }
    struct Sink(Vec<u8>);
    impl AudioSink for Sink {
        async fn write(&mut self, v: Vec<u8>) -> Result<(), String> {
            self.0.extend(v);
            Ok(())
        }
    }
    #[tokio::test(flavor = "current_thread")]
    async fn speech_stream() {
        let c = Client::builder().no_proxy().build().unwrap();
        let audio = r#"{"code":0,"data":"AQI="}"#;
        let end = r#"{"code":20000000}"#;
        let r = c.get(fixture(200, audio, end, 800)).send().await.unwrap();
        let mut sink = Sink(vec![]);
        assert!(
            tokio::time::timeout(Duration::from_millis(300), receive_audio(r, &mut sink))
                .await
                .is_err()
        );
        assert_eq!(sink.0, [1, 2]);
        for malformed in [audio, end, "{{", r#"{"data":"!!!"}"#, "false"] {
            let r = c.get(fixture(200, malformed, "", 0)).send().await.unwrap();
            assert!(receive_audio(r, &mut Sink(vec![])).await.is_err());
        }
        let r = c.get(fixture(200, audio, end, 0)).send().await.unwrap();
        receive_audio(r, &mut Sink(vec![])).await.unwrap();
    }
    #[test]
    fn reactor() {
        let (tx, rx) = std::sync::mpsc::channel();
        let _task = run(defaults(), "sample".into(), None, move |r| {
            tx.send(r).unwrap()
        });
        let error = rx
            .recv_timeout(Duration::from_secs(2))
            .unwrap()
            .unwrap_err();
        assert!(error.contains("DeepSeek"));
    }
}
