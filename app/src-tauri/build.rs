fn main() { println!("cargo:rerun-if-env-changed=FRAPELAGO_SERVER"); tauri_build::build() }
