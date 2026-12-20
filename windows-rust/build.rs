fn main() {
    println!("cargo:rerun-if-changed=../assets/icon.ico");
    println!("cargo:rerun-if-changed=app.manifest");
    let mut r = winresource::WindowsResource::new();
    r.set_icon("../assets/icon.ico")
        .set_manifest_file("app.manifest")
        .set("ProductName", "拾语 Shiyu")
        .set("FileDescription", "拾语 Shiyu 划词翻译工具")
        .set("OriginalFilename", "shiyu.exe")
        .set("CompanyName", "Shiyu");
    if std::env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("gnu") {
        r.set_windres_path("windres").set_ar_path("ar");
    }
    r.compile().expect("Windows resources");
}
