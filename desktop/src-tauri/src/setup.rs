//! Data contract for the bundled first-run setup page. No shell commands or
//! filesystem writes originate from frontend input.
use serde::Serialize;
use serde_json::Value;

#[derive(Clone, Debug, Serialize)]
pub(crate) struct Preview {
    pub hardware: Value,
    pub models: Vec<Value>,
    pub storage: String,
    pub backend: String,
    pub preferred: Option<String>,
}

pub(crate) fn valid_backend(backend: &str) -> bool {
    matches!(backend, "auto" | "cpu" | "vulkan" | "cuda")
}

pub(crate) fn valid_storage(storage: &str) -> bool {
    !storage.trim().is_empty() && !storage.starts_with('-') && !storage.contains('\0')
}

pub(crate) fn preview(
    hardware: Value,
    models: Value,
    backend: String,
    preferred: Option<String>,
) -> Result<Preview, String> {
    let storage = hardware["disk"]["path"]
        .as_str()
        .filter(|p| valid_storage(p))
        .ok_or("Hardware detection returned no model storage path")?
        .to_string();
    let models = models.as_array().ok_or("Model catalog is not a JSON array")?.clone();
    Ok(Preview { hardware, models, storage, backend, preferred })
}

/// Only a text model from the scanned, fitting catalog can be installed. A
/// caller cannot pass extra options, shell syntax, arbitrary model repos or
/// skip verification. Args are passed individually to the Python launcher.
pub(crate) fn install_args(p: &Preview, model: &str, ctx: u32, consent: bool) -> Result<Vec<String>, String> {
    if !consent {
        return Err("Approve the selected model download first.".into());
    }
    if !valid_backend(&p.backend) || !valid_storage(&p.storage) {
        return Err("Scan a valid storage path and backend first.".into());
    }
    if !matches!(ctx, 0 | 2048 | 4096 | 8192 | 16384 | 32768) {
        return Err("Choose a supported context setting.".into());
    }
    if model.is_empty() || !model.bytes().all(|c| c.is_ascii_alphanumeric() || matches!(c, b'-' | b'_' | b'.'))
        || !p.models.iter().any(|m| m["id"].as_str() == Some(model)
            && m["fits"].as_bool() == Some(true) && m["kind"].as_str() == Some("text")) {
        return Err("Select a compatible text model from the detected catalog.".into());
    }
    Ok(vec!["setup".into(), "--yes".into(), "--no-start".into(), "--no-browser".into(),
        "--model".into(), model.into(), "--dir".into(), p.storage.clone(),
        "--backend".into(), p.backend.clone(), "--host".into(), "127.0.0.1".into(),
        "--ctx".into(), ctx.to_string()])
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    fn fixture() -> Preview {
        preview(json!({"disk":{"path":"/home/user/My Models"}}), json!([
            {"id":"qwen3-coder", "fits":true, "kind":"text"},
            {"id":"large", "fits":false, "kind":"text"},
            {"id":"picture", "fits":true, "kind":"image"}
        ]), "auto".into(), None).unwrap()
    }
    #[test]
    fn preserves_path_and_localhost() {
        let args = install_args(&fixture(), "qwen3-coder", 8192, true).unwrap();
        assert!(args.windows(2).any(|a| a[0] == "--dir" && a[1] == "/home/user/My Models"));
        assert!(args.windows(2).any(|a| a[0] == "--host" && a[1] == "127.0.0.1"));
        assert!(args.contains(&"--no-start".to_string()));
        assert!(!args.contains(&"--no-verify".to_string()));
    }
    #[test]
    fn rejects_unapproved_or_unfit() {
        for model in ["large", "picture", "--no-verify", "unknown"] {
            assert!(install_args(&fixture(), model, 0, true).is_err());
        }
        assert!(install_args(&fixture(), "qwen3-coder", 0, false).is_err());
        assert!(install_args(&fixture(), "qwen3-coder", 99, true).is_err());
    }
    #[test]
    fn malformed_probe_rejected() {
        assert!(preview(json!({}), json!([]), "auto".into(), None).is_err());
        assert!(preview(json!({"disk":{"path":"/tmp"}}), json!({}), "auto".into(), None).is_err());
    }
}
