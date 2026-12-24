fn main() {
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("windows") {
        winresource::WindowsResource::new()
            .set_icon("assets/app.ico")
            .set("ProductName", "URV Cards")
            .set("FileDescription", "URV Cards")
            .compile()
            .expect("failed to embed Windows icon");
    }
}
