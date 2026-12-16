"""Step 0 auto-asset self-healing for leo-studio episodes.

When `script.json` declares `assetSource` (`github` repo or explicit `urls` map)
and any referenced local image under `public/episodes/<slug>/images/` is missing,
automatically fetches, filters, and resizes (<=1280px JPEG) the real assets
before TTS and Remotion rendering begin.
"""

from __future__ import annotations

import json
import re
import subprocess
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PUBLIC_DIR = ROOT_DIR / "public"
_UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
_SKIP_HINTS = (
    "shields.io",
    "badge",
    "star-history",
    "trendshift",
    ".svg",
    "avatar",
    "sponsor",
    "logo",
    "icon",
    "qrcode",
)


def _collect_local_image_refs(ep: dict) -> list[str]:
    refs: list[str] = []
    if ep.get("coverImage"):
        refs.append(str(ep["coverImage"]))
    for sc in ep.get("scenes") or []:
        v = sc.get("visual") or {}
        if v.get("bgImage"):
            refs.append(str(v["bgImage"]))
        if isinstance(v.get("media"), dict) and v["media"].get("src"):
            refs.append(str(v["media"]["src"]))
        if isinstance(v.get("video"), dict):
            if v["video"].get("fallbackImage"):
                refs.append(str(v["video"]["fallbackImage"]))
            for fi in v["video"].get("fallbackImages") or []:
                if fi:
                    refs.append(str(fi))
        if isinstance(v.get("collage"), dict):
            for it in v["collage"].get("items") or []:
                if isinstance(it, dict) and it.get("src"):
                    refs.append(str(it["src"]))
    seen: list[str] = []
    for r in refs:
        if r.startswith(("http://", "https://")) or not r.strip():
            continue
        if Path(r).suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            continue
        if r not in seen:
            seen.append(r)
    return seen


def _fetch_bytes(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _save_as_1280_jpeg(raw_bytes: bytes, target: Path) -> bool:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp_dl")
    try:
        tmp.write_bytes(raw_bytes)
        res = subprocess.run(
            ["sips", "-s", "format", "jpeg", "-Z", "1280", str(tmp), "--out", str(target)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if res.returncode == 0 and target.is_file() and target.stat().st_size > 5000:
            return True
    finally:
        tmp.unlink(missing_ok=True)
    return False


def _discover_github_readme_images(repo: str) -> list[str]:
    clean = re.sub(r"^https?://github\.com/", "", repo.strip()).strip("/").removesuffix(".git")
    readme, default_branch = "", "main"
    for branch in ("main", "master"):
        try:
            readme = _fetch_bytes(f"https://raw.githubusercontent.com/{clean}/{branch}/README.md").decode(
                "utf-8", "ignore"
            )
            default_branch = branch
            break
        except Exception:
            continue

    urls = re.findall(r'(?:!\[[^\]]*\]\(|src=["\'])([^)"\'\s]+)', readme)
    imgs: list[str] = []
    for u in urls:
        lu = u.lower()
        if any(b in lu for b in _SKIP_HINTS):
            continue
        if not any(ext in lu for ext in (".png", ".jpg", ".jpeg", ".webp", "github.com/user-attachments/assets")):
            continue
        if not u.startswith("http"):
            u = f"https://raw.githubusercontent.com/{clean}/{default_branch}/{u.lstrip('./')}"
        if u not in imgs:
            imgs.append(u)
    imgs.append(f"https://opengraph.githubassets.com/1/{clean}")
    return imgs


def ensure_episode_assets(script_path: Path) -> int:
    """Ensure local image assets exist in public/ for script_path. Returns count of synced/fetched files."""
    ep = json.loads(script_path.read_text(encoding="utf-8"))
    refs = _collect_local_image_refs(ep)
    missing = [r for r in refs if not (PUBLIC_DIR / r).is_file() or (PUBLIC_DIR / r).stat().st_size < 5000]
    if not missing:
        return 0

    fetched = 0
    still_missing: list[str] = []
    for rel in missing:
        local_src = ROOT_DIR / rel
        if local_src.is_file() and local_src.stat().st_size >= 5000:
            target = PUBLIC_DIR / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(local_src.read_bytes())
            print(f"  📁 [Step 0] 自动同步本地素材至 public/: {rel}", flush=True)
            fetched += 1
        else:
            still_missing.append(rel)

    if not still_missing:
        return fetched

    asset_src = ep.get("assetSource")
    if not isinstance(asset_src, dict):
        return fetched

    url_map = asset_src.get("urls") if isinstance(asset_src.get("urls"), dict) else {}
    remaining_missing: list[str] = []
    for rel in still_missing:
        fname = Path(rel).name
        direct_url = url_map.get(fname) or url_map.get(rel)
        if direct_url:
            try:
                data = _fetch_bytes(str(direct_url))
                if len(data) >= 10000 and _save_as_1280_jpeg(data, PUBLIC_DIR / rel):
                    print(f"  🖼️ [Step 0] 自动拉取素材: {rel}", flush=True)
                    fetched += 1
                    continue
            except Exception as exc:
                print(f"  ⚠️ [Step 0] 拉取失败 {rel}: {exc}", flush=True)
        remaining_missing.append(rel)

    gh_repo = str(asset_src.get("github") or "").strip()
    if remaining_missing and gh_repo:
        print(f"  🔎 [Step 0] 检测到 {len(remaining_missing)} 张缺失素材，自动从 GitHub ({gh_repo}) 拉取官方截图...", flush=True)
        candidates = _discover_github_readme_images(gh_repo)
        saved_paths: list[Path] = []
        idx = 0
        for rel in remaining_missing:
            target = PUBLIC_DIR / rel
            ok = False
            while idx < len(candidates):
                u = candidates[idx]
                idx += 1
                try:
                    data = _fetch_bytes(u)
                    if len(data) >= 20000 and _save_as_1280_jpeg(data, target):
                        print(f"  ✅ [Step 0] 已保存 {rel}", flush=True)
                        saved_paths.append(target)
                        fetched += 1
                        ok = True
                        break
                except Exception:
                    continue
            if not ok and saved_paths:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(saved_paths[0].read_bytes())
                fetched += 1

    return fetched
