//! 用多个 GitHub 代理地址检查上游更新、下载发布包。
//!
//! GitHub 的 API 和下载主机在国内网络经常连不上或慢得离谱，而同一个文件走镜像往往很快。
//! 这里的每一条请求都先直连、再按镜像顺序尝试：检查更新依次试 API 的各个候选，全都失败时
//! 退回 `releases/latest` 的跳转（同样走镜像）；下载则先给每个候选发一个很小的 Range 请求
//! 量速度，按实测速度排序，而且每个候选下完仍要通过发布包自带的 SHA-256 才算成功。
//!
//! 镜像列表可以用环境变量 `SPARTAN_GITHUB_MIRRORS` 覆盖（逗号分隔，例如
//! `https://ghfast.top,https://gh-proxy.org`）；留空则用下面的默认列表。
//!
//! 本文件在构建期写进启动器源码（`localization/zh-CN/build/apply.py`），不属于上游。

use std::io::Read;
use std::path::Path;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

use super::{
    get, http_error, release, release_checksum, UpdateError, RELEASES_API, RELEASES_PAGE, USER_AGENT,
};
use crate::core::release::ReleaseId;

/// 本汉化分支的仓库：更新从这里取，不再回上游。
pub(super) const FORK_REPO: &str = "nodesire7/SpartanPort";

/// 默认镜像顺序。探测会按实测速度重排下载顺序，这里只决定重试的先后。
const DEFAULT_MIRRORS: [&str; 4] = [
    "https://ghfast.top",
    "https://gh-proxy.org",
    "https://ghproxy.net",
    "https://github.moeyy.xyz",
];

/// 探测下载速度时读的前缀大小。
const SAMPLE: usize = 256 * 1024;

fn mirrors() -> &'static [String] {
    static MIRRORS: OnceLock<Vec<String>> = OnceLock::new();
    MIRRORS.get_or_init(|| {
        let configured = std::env::var("SPARTAN_GITHUB_MIRRORS").unwrap_or_default();
        let listed: Vec<String> = configured
            .split(',')
            .map(str::trim)
            .filter(|entry| entry.starts_with("http"))
            .map(|entry| entry.trim_end_matches('/').to_string())
            .collect();
        if listed.is_empty() {
            DEFAULT_MIRRORS.iter().map(|m| m.to_string()).collect()
        } else {
            listed
        }
    })
}

/// 一个 GitHub 地址的全部尝试顺序：直连在前，镜像在后。不是 GitHub 的地址原样返回。
pub(super) fn candidates(url: &str) -> Vec<String> {
    let mut urls = vec![url.to_owned()];
    if url.contains("://github.com/") || url.contains("://api.github.com/") {
        urls.extend(mirrors().iter().map(|base| format!("{base}/{url}")));
    }
    urls
}

fn body_text(url: &str, accept: Option<&str>, limit: Duration) -> Result<String, UpdateError> {
    let (mut reader, _) = get(url, accept, Some(limit))?;
    let mut text = String::new();
    reader.read_to_string(&mut text)?;
    Ok(text)
}

/// 发布包的名字，跟随平台。
fn asset(windows: bool) -> &'static str {
    if windows {
        "spartanport-windows.zip"
    } else {
        "spartanport-x86_64.AppImage"
    }
}

/// 最新版本，从发布页的跳转里读。
///
/// 匿名 API 按地址限流、国内还经常不可达；`github.com/.../releases/latest` 会 302 到同一个
/// 标签，镜像也转得动。包的校验和仍按正常发布去取，所以这条路装出来的东西一样验签。
fn latest_release(windows: bool) -> Result<release::Release, UpdateError> {
    let mut last = None;
    for url in candidates(RELEASES_PAGE) {
        match latest_from_page(&url, windows) {
            Ok(found) => return Ok(found),
            Err(error) => last = Some(error),
        }
    }
    Err(last.unwrap_or_else(|| UpdateError::Http("没有可用的发布页地址".into())))
}

fn latest_from_page(url: &str, windows: bool) -> Result<release::Release, UpdateError> {
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .max_redirects(0)
        .timeout_global(Some(Duration::from_secs(12)))
        .build()
        .into();
    let response = agent
        .head(url)
        .header("User-Agent", USER_AGENT)
        .call()
        .map_err(http_error)?;
    let page = response
        .headers()
        .get("Location")
        .and_then(|value| value.to_str().ok())
        .ok_or_else(|| UpdateError::Http("GitHub 没有给出最新版本".into()))?;
    let tag = page.trim_end_matches('/').rsplit('/').next().unwrap_or_default();
    if tag.is_empty()
        || !tag
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || byte == b'.' || byte == b'-')
    {
        return Err(UpdateError::Http(format!("发布页跳转异常：{tag}")));
    }
    let id = ReleaseId::parse(tag, false)
        .ok_or_else(|| UpdateError::Http(format!("看不懂的发布标签：{tag}")))?;
    Ok(release::Release {
        id,
        published: String::new(),
        url: format!(
            "https://github.com/{FORK_REPO}/releases/download/{tag}/{}",
            asset(windows)
        ),
        page: page.to_owned(),
    })
}

/// 发布列表：API 直连与各镜像依次尝试，都失败时退回发布页跳转。
pub(super) fn list_releases(windows: bool) -> Result<Vec<release::Release>, UpdateError> {
    let mut first_error = None;
    for url in candidates(RELEASES_API) {
        let attempt = body_text(&url, Some("application/vnd.github+json"), Duration::from_secs(15))
            .and_then(|text| {
                let json = serde_json::from_str(&text)
                    .map_err(|error| UpdateError::Json(error.to_string()))?;
                release::parse_releases(&json, windows)
            });
        match attempt {
            Ok(list) if !list.is_empty() => return Ok(list),
            Ok(_) => {
                first_error.get_or_insert_with(|| {
                    UpdateError::Http("发布列表为空".to_string())
                });
            }
            Err(error) => {
                first_error.get_or_insert(error);
            }
        }
    }
    match latest_release(windows) {
        Ok(latest) => Ok(vec![latest]),
        Err(error) => Err(first_error.unwrap_or(error)),
    }
}

/// 发布包的校验和：同样按候选顺序取，第一个带有效摘要的为准。
pub(super) fn checksum(urls: &[String]) -> Result<String, UpdateError> {
    let mut last = None;
    for url in urls {
        match release_checksum(url) {
            Ok(digest) => return Ok(digest),
            Err(error) => last = Some(error),
        }
    }
    Err(last.unwrap_or_else(|| UpdateError::BadChecksum("发布包没有校验和".into())))
}

fn probe(url: &str) -> Option<f64> {
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .timeout_global(Some(Duration::from_secs(5)))
        .build()
        .into();
    let start = Instant::now();
    let response = agent
        .get(url)
        .header("User-Agent", USER_AGENT)
        .header("Range", format!("bytes=0-{}", SAMPLE - 1))
        .header("Accept-Encoding", "identity")
        .call()
        .ok()?;
    let mut body = Vec::with_capacity(SAMPLE);
    response
        .into_body()
        .into_reader()
        .take(SAMPLE as u64)
        .read_to_end(&mut body)
        .ok()?;
    // 镜像返回的 HTML 错误页再快也不是候选。
    if body.len() < 4 || &body[..4] != b"PK\x03\x04" {
        return None;
    }
    let seconds = start.elapsed().as_secs_f64();
    (seconds > 0.0).then(|| body.len() as f64 / seconds)
}

fn ranked(urls: &[String]) -> Vec<&str> {
    let mut measured = std::thread::scope(|scope| {
        let probes: Vec<_> = urls
            .iter()
            .map(|url| (url.as_str(), scope.spawn(move || probe(url))))
            .collect();
        probes
            .into_iter()
            .filter_map(|(url, worker)| worker.join().ok().flatten().map(|speed| (url, speed)))
            .collect::<Vec<_>>()
    });
    measured.sort_by(|a, b| b.1.total_cmp(&a.1));
    let mut order: Vec<&str> = measured.into_iter().map(|(url, _)| url).collect();
    // 探测失败的候选仍值得完整试一次，排在最后。
    let unprobed: Vec<&str> = urls
        .iter()
        .map(String::as_str)
        .filter(|url| !order.contains(url))
        .collect();
    order.extend(unprobed);
    order
}

/// 按速度顺序逐个下载，第一个通过校验和的即成功；全失败时把每条错误一起报出来。
pub(super) fn download_zip(
    urls: &[String],
    target: &Path,
    digest: Option<&str>,
    progress: &mut dyn FnMut(u8),
) -> Result<(), UpdateError> {
    let mut errors = Vec::new();
    for url in ranked(urls) {
        match super::download(url, target, digest, progress) {
            Ok(()) => return Ok(()),
            Err(error) => errors.push(format!("{url}: {error}")),
        }
    }
    Err(UpdateError::Http(errors.join("\n")))
}
