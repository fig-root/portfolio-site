"""静的サイトを生成するスクリプト。

使い方:  python3 tools/build.py
- tools/content.py の内容から index.html / about.html / works/*.html を書き出します。
- _src/img/ の元画像を、表示サイズに合わせて縮小した WebP に変換し assets/img/ に書き出します。
  （_src/ はアンダースコアで始まるため GitHub Pages では公開されません）
"""
from __future__ import annotations

import html
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from content import ABOUT, CATEGORIES, SITE, WORKS  # noqa: E402

SRC = ROOT / "_src" / "img"
OUT = ROOT / "assets" / "img"
MAX_W = 1600
_dims: dict[str, tuple[int, int]] = {}


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def image(name: str) -> tuple[str, int, int]:
    """元画像を WebP に変換して (相対パス, 幅, 高さ) を返す。"""
    if name not in _dims:
        src = next((SRC / f"{name}{ext}" for ext in (".png", ".jpg", ".jpeg", ".webp") if (SRC / f"{name}{ext}").exists()), None)
        if src is None:
            raise SystemExit(f"画像が見つかりません: _src/img/{name}.*")
        dst = OUT / f"{name}.webp"
        dst.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(src)
        im = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") else im.convert("RGB")
        if im.width > MAX_W:
            im = im.resize((MAX_W, round(im.height * MAX_W / im.width)), Image.LANCZOS)
        if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
            im.save(dst, "WEBP", quality=82, method=6)
        _dims[name] = (im.width, im.height)
    w, h = _dims[name]
    return f"assets/img/{name}.webp", w, h


def img_tag(name: str, alt: str, base: str, cls: str = "", eager: bool = False) -> str:
    path, w, h = image(name)
    loading = 'fetchpriority="high"' if eager else 'loading="lazy"'
    c = f' class="{cls}"' if cls else ""
    return f'<img src="{base}{path}" alt="{esc(alt)}" width="{w}" height="{h}" {loading} decoding="async"{c}>'


def page(title: str, body: str, base: str, current: str, description: str = "") -> str:
    robots = '\n<meta name="robots" content="noindex, nofollow">' if SITE["noindex"] else ""
    full_title = f"{title} | {SITE['title']}" if title else SITE["title"]
    desc = description or SITE["description"]

    def nav(href: str, label: str, key: str) -> str:
        cur = ' aria-current="page"' if key == current else ""
        return f'<a href="{base}{href}"{cur}>{label}</a>'

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">{robots}
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(full_title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500&family=Zen+Kaku+Gothic+New:wght@400;500;700&display=swap">
<link rel="stylesheet" href="{base}assets/css/style.css">
</head>
<body>
<a class="skip" href="#main">本文へ移動</a>
<header class="site-header">
  <a class="wordmark" href="{base}index.html">{SITE['name_en']}</a>
  <nav class="site-nav" aria-label="メインメニュー">
    {nav('index.html#works', 'Works', 'works')}
    {nav('about.html', 'About', 'about')}
    {nav('index.html#contact', 'Contact', 'contact')}
  </nav>
</header>
<main id="main">
{body}
</main>
<footer class="site-footer">
  <p>&copy; {SITE['year']} {SITE['name_en']}</p>
  <a href="#main">ページの先頭へ</a>
</footer>
<script src="{base}assets/js/main.js" defer></script>
</body>
</html>
"""


def work_card(w: dict, base: str) -> str:
    kind = w.get("cover_kind", "wide")
    period = next((v for k, v in w["meta"] if k == "期間"), "")
    return f"""<li class="card card--{kind}">
  <a href="{base}works/{w['slug']}.html">
    <span class="plate">{img_tag(w['cover'], '', base)}</span>
    <span class="card-title">{esc(w['title'])}</span>
    <span class="card-meta">{esc(period)}</span>
  </a>
</li>"""


def contact_block() -> str:
    fid = SITE["formspree_id"]
    action = f"https://formspree.io/f/{fid}" if fid else ""
    notice = "" if fid else '<p class="form-note">送信フォームは準備中です。</p>'
    return f"""<section id="contact" class="contact">
  <h2 class="section-title">Contact</h2>
  <div class="contact-body">
    <p class="contact-lead">お仕事のご相談やカジュアル面談のご依頼は、こちらのフォームからご連絡ください。内容を確認のうえ、3営業日以内にお返事します。</p>
    <form class="form" action="{action}" method="POST" data-form{'' if fid else ' data-disabled'}>
      <label class="field"><span>お名前</span><input type="text" name="name" autocomplete="name" required></label>
      <label class="field"><span>メールアドレス</span><input type="email" name="email" autocomplete="email" required></label>
      <label class="field"><span>会社名・所属 <small>任意</small></span><input type="text" name="company" autocomplete="organization"></label>
      <label class="field"><span>ご用件</span><textarea name="message" rows="6" required></textarea></label>
      <input type="text" name="_gotcha" class="hp" tabindex="-1" autocomplete="off" aria-hidden="true">
      <button type="submit" class="button">送信する</button>
      <p class="form-status" role="status" aria-live="polite"></p>
      {notice}
    </form>
  </div>
</section>"""


def build_index() -> str:
    base = ""
    intro = "".join(f"<p>{esc(p)}</p>" for p in SITE["intro"])
    groups = []
    for c in CATEGORIES:
        items = [w for w in WORKS if w["category"] == c["id"]]
        if not items:
            continue
        cards = "\n".join(work_card(w, base) for w in items)
        groups.append(f"""<section class="works-group" id="works-{c['id']}" aria-labelledby="h-{c['id']}">
  <h3 class="group-title" id="h-{c['id']}">{esc(c['label'])}<span>{len(items)}</span></h3>
  <ul class="cards">
{cards}
  </ul>
</section>""")
    body = f"""<section class="intro">
  <h1 class="intro-name">{esc(SITE['name_ja'])}</h1>
  <p class="intro-lead">{esc(SITE['lead'])}</p>
  <div class="intro-text">{intro}<p><a class="text-link" href="about.html">経歴と考え方を見る</a></p></div>
  <figure class="intro-photo">{img_tag('profile', SITE['name_ja'], base, eager=True)}</figure>
</section>
<section id="works" class="works">
  <h2 class="section-title">Works</h2>
  <div class="works-body">
{''.join(groups)}
  </div>
</section>
{contact_block()}"""
    return page("", body, base, "works")


def build_about() -> str:
    base = ""
    career = "".join(f"<div><dt>{esc(y)}</dt><dd>{esc(t)}</dd></div>" for y, t in ABOUT["career"])
    principles = "".join(f"<li><h3>{esc(h)}</h3><p>{esc(t)}</p></li>" for h, t in ABOUT["principles"])
    roles = "".join(f"<div><dt>{esc(h)}</dt><dd>{esc(t)}</dd></div>" for h, t in ABOUT["roles"])
    tools = "".join(f"<div><dt>{esc(h)}</dt><dd>{esc(t)}</dd></div>" for h, t in ABOUT["tools"])
    lic = "".join(f"<div><dt>{esc(y)}</dt><dd>{esc(t)}</dd></div>" for y, t in ABOUT["licenses"])
    intro = "".join(f"<p>{esc(p)}</p>" for p in SITE["intro"])
    body = f"""<article class="about">
  <header class="about-head">
    <h1 class="page-title">About</h1>
    <figure class="about-photo">{img_tag('profile', SITE['name_ja'], base, eager=True)}</figure>
    <div class="about-intro">
      <p class="about-name">{esc(SITE['name_ja'])}<span>{esc(SITE['role'])}</span></p>
      {intro}
    </div>
  </header>
  <section class="block"><h2 class="block-title">デザインで大切にしていること</h2><ol class="principles">{principles}</ol></section>
  <section class="block"><h2 class="block-title">経歴</h2><dl class="rows">{career}</dl></section>
  <section class="block"><h2 class="block-title">担当領域</h2><dl class="rows rows--wide">{roles}</dl></section>
  <section class="block"><h2 class="block-title">ツール</h2><dl class="rows rows--wide">{tools}</dl></section>
  <section class="block"><h2 class="block-title">資格</h2><dl class="rows">{lic}</dl></section>
</article>"""
    return page("About", body, base, "about", "小池菜月の経歴、デザインで大切にしていること、担当領域、使用ツール、資格。")


def grid(items: list, base: str) -> str:
    cells = "".join(f'<li><button type="button" class="zoom" data-zoom>{img_tag(n, a, base)}</button></li>' for n, a in items)
    return f'<ul class="grid">{cells}</ul>'


def build_work(i: int, w: dict) -> str:
    base = "../"
    cat = next(c for c in CATEGORIES if c["id"] == w["category"])
    meta = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in w["meta"])
    if w.get("url"):
        label = w["url"].split("//", 1)[-1].rstrip("/")
        meta += f'<div><dt>URL</dt><dd><a href="{esc(w["url"])}" target="_blank" rel="noopener">{esc(label)}</a></dd></div>'
    sections = "".join(f'<section class="block"><h2 class="block-title">{esc(h)}</h2><p>{esc(t)}</p></section>' for h, t in w["sections"])
    results = "".join(f"<li>{esc(r)}</li>" for r in w["results"])
    parts = [f"""<section class="block"><h2 class="block-title">成果</h2><ul class="results">{results}</ul></section>"""]
    if w.get("gallery"):
        figs = "".join(f'<figure>{img_tag(n, a, base)}<figcaption>{esc(a)}</figcaption></figure>' for n, a in w["gallery"])
        parts.append(f'<section class="block block--media"><h2 class="block-title">{esc(w["gallery_title"])}</h2><div class="stack">{figs}</div></section>')
    if w.get("extra"):
        e = w["extra"]
        parts.append(f'<section class="block block--media"><h2 class="block-title">{esc(e["title"])}</h2><p>{esc(e["text"])}</p><figure class="plate plate--detail">{img_tag(e["image"][0], e["image"][1], base)}</figure></section>')
    for key in ("gallery_grid", "gallery2_grid"):
        if w.get(key):
            t = w[key.replace("_grid", "_title")]
            parts.append(f'<section class="block block--media"><h2 class="block-title">{esc(t)}</h2>{grid(w[key], base)}</section>')

    prev_w, next_w = WORKS[i - 1] if i > 0 else None, WORKS[i + 1] if i + 1 < len(WORKS) else None
    pager = '<nav class="pager" aria-label="作品の移動">'
    pager += f'<a class="pager-prev" href="{prev_w["slug"]}.html"><small>前の作品</small>{esc(prev_w["title"])}</a>' if prev_w else "<span></span>"
    pager += f'<a class="pager-index" href="../index.html#works-{cat["id"]}">一覧へ戻る</a>'
    pager += f'<a class="pager-next" href="{next_w["slug"]}.html"><small>次の作品</small>{esc(next_w["title"])}</a>' if next_w else "<span></span>"
    pager += "</nav>"

    kind = w.get("cover_kind", "wide")
    body = f"""<article class="work">
  <header class="work-head">
    <p class="work-cat"><a href="../index.html#works-{cat['id']}">{esc(cat['label'])}</a></p>
    <h1 class="page-title">{esc(w['title'])}</h1>
    <p class="work-summary">{esc(w['summary'])}</p>
    <dl class="work-meta">{meta}</dl>
  </header>
  <figure class="plate plate--hero plate--{kind}">{img_tag(w['cover'], w['title'], base, eager=True)}</figure>
  <div class="work-body">
    {sections}
    {''.join(parts)}
  </div>
  {pager}
</article>
<dialog class="lightbox" aria-label="拡大表示"><button type="button" class="lightbox-close" aria-label="閉じる">閉じる</button><img alt=""></dialog>"""
    return page(w["title"], body, base, "works", w["summary"])


def main() -> None:
    (ROOT / "index.html").write_text(build_index(), encoding="utf-8")
    (ROOT / "about.html").write_text(build_about(), encoding="utf-8")
    (ROOT / "works").mkdir(exist_ok=True)
    for old in (ROOT / "works").glob("*.html"):
        old.unlink()
    for i, w in enumerate(WORKS):
        (ROOT / "works" / f"{w['slug']}.html").write_text(build_work(i, w), encoding="utf-8")
    used = {f"{n}.webp" for n in _dims}
    for f in OUT.rglob("*.webp"):
        if str(f.relative_to(OUT)) not in used:
            f.unlink()
    print(f"built {2 + len(WORKS)} pages, {len(_dims)} images")


if __name__ == "__main__":
    main()
