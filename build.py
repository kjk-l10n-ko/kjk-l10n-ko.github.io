#!/usr/bin/env python3
"""Build dist/ for kjk-l10n-ko.github.io from the kjk-l10n-ko org's public repos."""
import html
import json
import os
import pathlib
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request

ORG = "kjk-l10n-ko"
ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "dist"
OVERRIDES_PATH = ROOT / "overrides.json"
STEAM_CDN = "https://shared.fastly.steamstatic.com/store_item_assets/"
TAG_RE = re.compile(r"^(v|b)?(.+?)-(\d{2})(\d{2})(\d{2})$")
APPID_RE = re.compile(r"(?m)^\s*steam_appid\s*=\s*(\d+)\s*$")


def fetch_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def gh_api(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "kjk-l10n-ko-site"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    return fetch_json(f"https://api.github.com/{path}", headers)


def fetch_steam_appid(repo):
    branch = repo.get("default_branch", "main")
    url = f"https://raw.githubusercontent.com/{ORG}/{repo['name']}/{branch}/game.toml"
    req = urllib.request.Request(url, headers={"User-Agent": "kjk-l10n-ko-site"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            text = r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    m = APPID_RE.search(text)
    return int(m.group(1)) if m else None


def fetch_steam_items(appids):
    if not appids:
        return {}
    payload = json.dumps({
        "ids": [{"appid": a} for a in sorted(set(appids))],
        "context": {"country_code": "KR"},
        "data_request": {"include_assets": True},
    })
    url = (
        "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
        f"?input_json={urllib.parse.quote(payload)}"
    )
    data = fetch_json(url, {"User-Agent": "kjk-l10n-ko-site"}) or {}
    items = {}
    for item in data.get("response", {}).get("store_items", []):
        appid = item.get("appid")
        if not appid:
            continue
        assets = item.get("assets") or {}
        fmt = assets.get("asset_url_format", f"steam/apps/{appid}/${{FILENAME}}")
        fname = (
            assets.get("library_capsule_2x")
            or assets.get("library_capsule")
            or assets.get("header_2x")
            or assets.get("header")
        )
        cover = (
            STEAM_CDN + fmt.replace("${FILENAME}", fname)
            if fname
            else f"{STEAM_CDN}steam/apps/{appid}/library_600x900_2x.jpg"
        )
        items[appid] = {"name": item.get("name"), "cover": cover}
    return items


def load_overrides():
    if not OVERRIDES_PATH.exists():
        return {}
    raw = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
    return {str(k): str(v) for k, v in raw.items() if not str(k).startswith("_") and v}


def clean_title(repo, steam_name):
    if steam_name:
        return steam_name
    desc = (repo.get("description") or "").strip()
    if desc:
        desc = re.sub(r"\s*(\([^)]*\)\s*)?(비공식\s*)?(한글\s*패치|Korean patch).*$", "", desc, flags=re.I)
        if desc:
            return desc.strip()
    return repo["name"].removesuffix("-l10n-ko")


def parse_release(rel, repo):
    if not rel:
        return "", (repo.get("pushed_at") or "")[:10]
    tag = (rel.get("tag_name") or "").strip()
    pub_date = (rel.get("published_at") or "")[:10]
    if m := TAG_RE.match(tag):
        prefix = m.group(1) or "v"
        ver = f"{prefix}{m.group(2)}"
        date = f"20{m.group(3)}-{m.group(4)}-{m.group(5)}"
        return ver, date
    return tag, pub_date


def render_card(entry):
    e = html.escape
    title = e(entry["title"])
    href = e(entry["url"])
    meta_parts = [p for p in (entry["version"], entry["date"]) if p]
    meta = e(" · ".join(meta_parts))
    search_blob = e(
        " ".join(
            str(x) for x in (entry["title"], entry["repo"], entry["desc"], entry["appid"] or "")
            if x
        ).lower()
    )
    if entry["cover"]:
        media = f'<img src="{e(entry["cover"])}" alt="{title}" loading="lazy">'
    else:
        media = f'<div class="fallback">{title}</div>'
    return (
        f'<a class="card" href="{href}" title="{title} ({meta})" data-search="{search_blob}">'
        f"{media}"
        f'<div class="badge">'
        f'<div class="title">{title}</div>'
        f'<div class="meta">{meta}</div>'
        f"</div>"
        f"</a>"
    )


def write_redirect(key, url, title=""):
    e = html.escape
    target_dir = OUT / str(key)
    target_dir.mkdir(parents=True, exist_ok=True)
    js_url = json.dumps(url)
    label = e(title or url)
    (target_dir / "index.html").write_text(
        f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="0;url={e(url)}">
<link rel="canonical" href="{e(url)}">
<title>{label}</title>
<script>location.replace({js_url});</script>
</head><body style="background:#171d25;color:#cbd5e1;font-family:system-ui,sans-serif;padding:2rem">
<p><a href="{e(url)}" style="color:#66c0f4">{label}</a>(으)로 이동 중...</p>
</body></html>
""",
        encoding="utf-8",
    )


def main():
    overrides = load_overrides()
    repos = [
        r for r in (gh_api(f"orgs/{ORG}/repos?per_page=100&type=public") or [])
        if not r.get("archived") and r["name"] != f"{ORG}.github.io"
    ]
    patches = [r for r in repos if r["name"].endswith("-l10n-ko")]
    others = [r for r in repos if r not in patches]

    raw_entries = []
    for r in patches:
        rel = gh_api(f"repos/{ORG}/{r['name']}/releases/latest")
        appid = fetch_steam_appid(r)
        sort_key = (rel["published_at"] if rel else None) or r.get("pushed_at") or ""
        raw_entries.append((sort_key, r, rel, appid))

    raw_entries.sort(key=lambda x: x[0], reverse=True)
    steam_items = fetch_steam_items([a for _, _, _, a in raw_entries if a])

    entries = []
    redirects = {}
    for _, r, rel, appid in raw_entries:
        info = steam_items.get(appid, {})
        title = clean_title(r, info.get("name"))
        version, date = parse_release(rel, r)
        default_url = f"{r['html_url']}/releases/latest" if rel else r["html_url"]
        url = (
            (overrides.get(str(appid)) if appid else None)
            or overrides.get(r["name"])
            or default_url
        )
        card_href = f"https://{ORG}.github.io/{appid}" if appid else url
        entries.append({
            "title": title,
            "repo": r["name"],
            "desc": r.get("description") or "",
            "version": version,
            "date": date,
            "cover": info.get("cover"),
            "url": card_href,
            "appid": appid,
        })
        if appid:
            redirects[str(appid)] = (url, title)

    for key, url in overrides.items():
        if key not in redirects and re.fullmatch(r"[A-Za-z0-9._-]+", key):
            redirects[key] = (url, key)

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    icon_src = ROOT / "icon.png"
    has_icon = icon_src.exists()
    if has_icon:
        shutil.copy2(icon_src, OUT / "icon.png")

    favicon_tag = '<link rel="icon" href="icon.png" type="image/png">' if has_icon else ""
    logo_tag = '<img class="logo" src="icon.png" alt="KJK-KPT" width="42" height="42">' if has_icon else ""

    cards_html = "\n".join(render_card(en) for en in entries)
    others_html = ""
    if others:
        others.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
        items = "".join(
            f'<li><a href="{html.escape(r["html_url"])}">{html.escape(r["name"])}</a>'
            f'<span>{html.escape(r.get("description") or "")}</span></li>'
            for r in others
        )
        others_html = f'<section class="others"><h2>기타 프로젝트</h2><ul>{items}</ul></section>'

    (OUT / "index.html").write_text(
        f"""<!doctype html>
<html lang="ko"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>KJK-KPT 한글패치</title>
{favicon_tag}
<style>
:root{{--bg:#171d25;--surface:#1f2733;--text:#e5ecf4;--muted:#94a3b8;--accent:#66c0f4}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,"Segoe UI",sans-serif;min-height:100vh}}
.wrap{{max-width:1120px;margin:0 auto;padding:2rem 1.25rem 3rem}}
header{{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:1rem;margin-bottom:1.75rem;padding-bottom:1rem;border-bottom:1px solid rgba(255,255,255,.08)}}
.brand{{display:flex;align-items:center;gap:.75rem}}
.logo{{width:42px;height:42px;border-radius:50%;flex:none;display:block}}
header h1{{margin:0;font-size:1.35rem;letter-spacing:.02em}}
header p{{margin:.15rem 0 0;color:var(--muted);font-size:.88rem}}
.controls{{display:flex;align-items:center;gap:.85rem;flex-wrap:wrap}}
#q{{width:220px;max-width:100%;padding:.45rem .75rem;border-radius:6px;border:1px solid rgba(255,255,255,.14);background:var(--surface);color:var(--text);font-size:.88rem;outline:none;transition:border-color .15s ease}}
#q::placeholder{{color:var(--muted)}}
#q:focus{{border-color:var(--accent)}}
header a{{color:var(--accent);text-decoration:none;font-size:.88rem;white-space:nowrap}}
header a:hover{{text-decoration:underline}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:18px}}
.card{{position:relative;display:block;aspect-ratio:2/3;border-radius:6px;overflow:hidden;background:var(--surface);color:var(--text);text-decoration:none;box-shadow:0 6px 18px rgba(0,0,0,.45);transition:transform .16s ease,box-shadow .16s ease}}
.card[hidden]{{display:none}}
.card:hover{{transform:translateY(-4px);box-shadow:0 12px 26px rgba(0,0,0,.65),0 0 0 1px rgba(102,192,244,.45)}}
.card img{{width:100%;height:100%;object-fit:cover;display:block}}
.fallback{{width:100%;height:100%;display:grid;place-items:center;padding:1rem;text-align:center;font-weight:700;color:var(--muted)}}
.badge{{position:absolute;left:8px;right:8px;bottom:8px;padding:6px 8px;border-radius:6px;background:rgba(16,21,28,.88);backdrop-filter:blur(6px);border:1px solid rgba(255,255,255,.12);text-align:center;line-height:1.3}}
.badge .title{{font-size:.82rem;font-weight:600;color:#f8fafc;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}
.badge .meta{{margin-top:2px;font-size:.73rem;color:#cbd5e1;font-variant-numeric:tabular-nums}}
#empty{{text-align:center;color:var(--muted);padding:3rem 1rem;font-size:.95rem}}
.others{{margin-top:3rem;padding-top:1.25rem;border-top:1px solid rgba(255,255,255,.08)}}
.others h2{{margin:0 0 .75rem;font-size:.95rem;color:var(--muted);font-weight:600}}
.others ul{{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:.45rem}}
.others li{{display:flex;flex-wrap:wrap;gap:.35rem .75rem;font-size:.88rem}}
.others a{{color:var(--accent);text-decoration:none;font-weight:500}}
.others a:hover{{text-decoration:underline}}
.others span{{color:var(--muted)}}
</style>
</head><body>
<div class="wrap">
<header>
  <div class="brand">{logo_tag}<div><h1>KJK-KPT</h1><p>게임을 즐기기 위한 장벽을 허무는 중...</p></div></div>
  <div class="controls">
    <input id="q" type="search" placeholder="게임명 · AppID 검색..." aria-label="패치 검색" autocomplete="off">
    <a href="https://github.com/{ORG}">github.com/{ORG}</a>
  </div>
</header>
<main class="grid">
{cards_html}
</main>
<p id="empty" hidden>검색 결과가 없습니다.</p>
{others_html}
</div>
<script>
(() => {{
  const input = document.getElementById("q");
  const cards = [...document.querySelectorAll(".card")];
  const empty = document.getElementById("empty");
  const filter = () => {{
    const terms = input.value.trim().toLowerCase().split(/\\s+/).filter(Boolean);
    let visible = 0;
    for (const c of cards) {{
      const text = c.dataset.search || "";
      const hit = terms.every(t => text.includes(t));
      c.hidden = !hit;
      if (hit) visible++;
    }}
    empty.hidden = visible > 0;
  }};
  input.addEventListener("input", filter);
  document.addEventListener("keydown", e => {{
    if (e.key === "/" && document.activeElement !== input) {{
      e.preventDefault();
      input.focus();
    }} else if (e.key === "Escape" && document.activeElement === input) {{
      input.value = "";
      filter();
      input.blur();
    }}
  }});
}})();
</script>
</body></html>
""",
        encoding="utf-8",
    )

    (OUT / "404.html").write_text(
        """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>404 — KJK-KPT</title>
</head><body style="background:#171d25;color:#e5ecf4;font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0">
<div style="text-align:center"><h1 style="margin:0 0 .5rem">페이지를 찾을 수 없습니다</h1>
<p><a href="/" style="color:#66c0f4;text-decoration:none">KJK-KPT 목록으로 돌아가기</a></p></div>
</body></html>
""",
        encoding="utf-8",
    )

    for key, (url, title) in redirects.items():
        write_redirect(key, url, title)

    print(f"Built {len(entries)} patch cards and {len(redirects)} redirect(s) in {OUT}")


if __name__ == "__main__":
    main()
