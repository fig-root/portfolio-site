"""静的サイトを生成するスクリプト。

使い方:  python3 tools/build.py
- tools/content.py の内容から index.html / about.html / works/*.html を書き出します。
- _src/img/ の元画像を、表示サイズに合わせて縮小した WebP に変換し assets/img/ に書き出します。
  （_src/ はアンダースコアで始まるため GitHub Pages では公開されません）
"""
from __future__ import annotations

import html
import datetime
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from content import ABOUT, CATEGORIES, OTHER_WORKS, SITE, WORKS  # noqa: E402

SRC = ROOT / "_src" / "img"
OUT = ROOT / "assets" / "img"
MAX_W = 1600
_dims: dict[str, tuple[int, int]] = {}


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def _kind(ch: str) -> str:
    o = ord(ch)
    if 0x3041 <= o <= 0x309F:
        return "hira"
    if 0x30A0 <= o <= 0x30FF or ch == "ー":
        return "kata"
    if 0x4E00 <= o <= 0x9FFF or ch in "々〆":
        return "kanji"
    if ch in "（「『【〈(":
        return "open"
    if ch in "）」』】〉)、。・，．！？!?:：／":
        return "close"
    if ch.isspace():
        return "space"
    return "latin"


_PARTICLES = set("はがをにでともへや")
# 意味のまとまりとして途中で改行しない言い回し
_KEEP_TOGETHER = ("誰が見ても", "誰が使っても", "誰が担当しても")


def jpb(text: str) -> str:
    """本文用。見出しと同じ区切りに加えて、名詞のすぐ後の助詞（「数を」「入口が」など）の後ろでも区切れるようにする。
    「大変でした」「できる」のように助詞ではない「で」「と」は区切らない。"""
    out, prev, chars = [], None, list(text)
    keep = set()
    for w in _KEEP_TOGETHER:
        j = text.find(w)
        while j >= 0:
            keep.update(range(j + 1, j + len(w)))
            j = text.find(w, j + 1)
    for i, ch in enumerate(chars):
        k = _kind(ch)
        brk = prev and k != prev and prev not in ("open", "space") and k not in ("close", "space") \
            and k != "hira" and not (prev == "latin" and k == "latin") \
            and not (prev == "latin" and chars[i - 1].isdigit())
        if not brk and k == "hira" and i >= 2 and chars[i - 1] in _PARTICLES \
                and _kind(chars[i - 2]) in ("kanji", "kata", "latin") \
                and not (chars[i - 1] in "でと" and ch in "しすきあ") and ch not in "もはのにで":
            brk = True
        if not brk and i >= 1 and chars[i - 1] in "、。" and k not in ("close", "space"):
            brk = True
        # 「知って|もらい」「まとまって|いた」のように、て形の後ろ（「ても」「ては」以外）と「こと」の前でも区切る
        if not brk and k == "hira" and i >= 2 and chars[i - 1] == "て" and _kind(chars[i - 2]) == "hira" \
                and ch not in "もはにのる":
            brk = True
        if not brk and text.startswith("こと", i) and i >= 1 and _kind(chars[i - 1]) == "hira":
            brk = True
        # 「悩み|ありませんか」「親しみ|やすく」のように、漢字＋送りがなの後ろに長いひらがなが続くときはそこで区切る
        if not brk and k == "hira" and i >= 2 and chars[i - 1] in "いりきしちみめえけせれ" \
                and _kind(chars[i - 2]) == "kanji" and ch not in "まただてでなすにのはをがともへやみさくけ":
            run = 0
            while i + run < len(chars) and _kind(chars[i + run]) == "hira":
                run += 1
            if run >= 3:
                brk = True
        # 「ご相談」「お悩み」は接頭の「ご」「お」の前で区切り、後ろでは区切らない
        if k == "kanji" and i >= 1 and chars[i - 1] in "ごお":
            brk = False
        if ch in "ごお" and i + 1 < len(chars) and _kind(chars[i + 1]) == "kanji" and prev == "hira":
            brk = True
        # 「問い合わせ」「寄り添う」のように、漢字の間に送りがな1文字が挟まる語は区切らない
        if brk and k == "kanji" and i >= 2 and chars[i - 1] in "いりきしちみめえけせれ" \
                and _kind(chars[i - 2]) == "kanji":
            brk = False
        # 「更新ミス」「広告バナー」のような漢字＋カタカナの語は区切らない
        if brk and prev == "kanji" and k == "kata":
            brk = False
        # 「AI査定」「PDF変換」のような英字＋漢字・カタカナの語は途中で区切らない
        if brk and prev == "latin" and k in ("kanji", "kata") and chars[i - 1].isascii() and chars[i - 1].isalpha():
            j = i - 1
            while j > 0 and _kind(chars[j - 1]) == "latin":
                j -= 1
            # 「UI/UX|デザイン」のようにスラッシュを含む英字のまとまりの後ろは区切ってよい
            brk = "/" in text[j:i]
        if brk and i not in keep:
            out.append("<wbr>")
        out.append(html.escape(ch, quote=True))
        prev = k
    return "".join(out)


def jp(text: str) -> str:
    """見出し用。日本語の文節の切れ目らしい所に <wbr> を入れる（CSSの keep-all と組み合わせて、単語の途中で改行しない）。
    文字の種類が変わる所で区切る。ただし漢字の後に続くひらがな（送りがな）や、閉じかっこ・句読点の前では区切らない。"""
    out, prev = [], None
    for ch in text:
        k = _kind(ch)
        if prev and k != prev and prev not in ("open", "space") and k not in ("close", "space") \
                and k != "hira" and not (prev == "latin" and k == "latin") \
                and not (prev == "latin" and out[-1].isdigit()):
            out.append("<wbr>")
        out.append(html.escape(ch, quote=True))
        prev = k
    # 「（営業用）」のような短いかっこ書きは、かっこの途中で改行しないようひとかたまりにする
    return re.sub(r"（([^（）]{1,12})）", lambda m: '<span class="nw">（' + m[1].replace("<wbr>", "") + "）</span>", "".join(out))


def image(name: str, crop: float | None = None) -> tuple[str, int, int]:
    """元画像を WebP に変換して (相対パス, 幅, 高さ) を返す。crop は 高さ/幅 の比率で、上端から切り出す。"""
    key = f"{name}-cover" if crop else name
    if key not in _dims:
        src = next((SRC / f"{name}{ext}" for ext in (".png", ".jpg", ".jpeg", ".webp") if (SRC / f"{name}{ext}").exists()), None)
        if src is None:
            raise SystemExit(f"画像が見つかりません: _src/img/{name}.*")
        dst = OUT / f"{key}.webp"
        dst.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(src)
        im = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") else im.convert("RGB")
        if crop:
            im = im.crop((0, 0, im.width, min(im.height, round(im.width * crop))))
        max_w = 800 if (name.startswith("lp/") and not crop) else 2400 if name.startswith("uiux/web3_ds_") else MAX_W
        if im.width > max_w:
            im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
        if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
            # チラシなど文字の多い印刷物は圧縮で文字がにじむので、ロスレスで保存する
            if name.startswith(("flyer/", "graphic/ptl_guide", "other/")):
                im.save(dst, "WEBP", lossless=True, quality=100, method=6)
            elif name.startswith("graphic/nenga"):
                # 年賀状は写真や手描きの質感が中心なので、高めの画質の非可逆圧縮で軽くする
                im.save(dst, "WEBP", quality=90, method=6)
            else:
                im.save(dst, "WEBP", quality=80, method=6)
        _dims[key] = (im.width, im.height)
    w, h = _dims[key]
    return f"assets/img/{key}.webp", w, h


def img_tag(name: str, alt: str, base: str, cls: str = "", eager: bool = False, crop: float | None = None) -> str:
    path, w, h = image(name, crop)
    loading = 'loading="eager" fetchpriority="high"' if eager else 'loading="lazy"'
    # ファーストビューの画像はフェード演出をかけず、最初から鮮明に出す
    cls = " ".join(x for x in (cls, "is-eager" if eager else "") if x)
    c = f' class="{cls}"' if cls else ""
    decoding = "" if eager else ' decoding="async"'
    return f'<img src="{base}{path}" alt="{esc(alt)}" width="{w}" height="{h}" {loading}{decoding}{c}>'


def page(title: str, body: str, base: str, current: str, description: str = "", preload: list[str] | None = None) -> str:
    robots = '\n<meta name="robots" content="noindex, nofollow">' if SITE["noindex"] else ""
    full_title = f"{title} | {SITE['title']}" if title else SITE["title"]
    desc = description or SITE["description"]

    # ファーストビューの画像はHTMLを読み始めた時点で取りに行く
    pre = "".join(f'\n<link rel="preload" as="image" href="{base}{p}" fetchpriority="high">' for p in (preload or []))

    def nav(href: str, label: str, key: str) -> str:
        cur = ' aria-current="page"' if key == current else ""
        return f'<a href="{base}{href}"{cur}>{label}</a>'

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<script>document.documentElement.classList.add("js")</script>
<meta name="viewport" content="width=device-width, initial-scale=1">{robots}
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(full_title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{esc(SITE['title'])}">
<meta property="og:image" content="{SITE['url']}assets/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{base}assets/favicon.ico" sizes="any">
<link rel="icon" type="image/png" href="{base}assets/favicon.png">
<link rel="apple-touch-icon" href="{base}assets/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=Zen+Kaku+Gothic+New:wght@400;500;700&display=swap">
<link rel="stylesheet" href="{base}assets/css/style.css">{pre}
</head>
<body>
<a class="skip" href="#main">本文へ移動</a>
<header class="site-header">
  <a class="wordmark" href="{base}index.html">{SITE['name_en']}</a>
  <nav class="site-nav" aria-label="メインメニュー">
    {nav('about.html', 'About', 'about')}
    {nav('index.html#works', 'Works', 'works')}
    {nav('index.html#contact', 'Contact', 'contact')}
  </nav>
</header>
<main id="main">
{body}
</main>
<footer class="site-footer">
  <p>&copy; {SITE['year']} {SITE['name_en']}</p>
  <p class="footer-links"><a href="/privacy/">プライバシーポリシー</a><a href="#main">ページの先頭へ</a></p>
</footer>
<script src="{base}assets/js/main.js" defer></script>
</body>
</html>
"""


def work_card(w: dict, base: str, eager: bool = False) -> str:
    # thumb があればTOP画面を台紙いっぱいに見せ、なければ cover を台紙に載せる
    if w.get("thumb"):
        plate = f'<span class="plate plate--fill">{img_tag(w["thumb"], "", base, eager=eager)}</span>'
    else:
        plate = f'<span class="plate">{img_tag(w["cover"], "", base, eager=eager, crop=w.get("cover_crop"))}</span>'
    return f"""<li class="card">
  <a href="{base}works/{w['slug']}.html">
    {plate}
    <span class="card-title">{jp(w['title'])}</span>
    <span class="card-meta">{esc(w.get('tags', ''))}</span>
  </a>
</li>"""


def contact_block() -> str:
    mail = SITE["email"]
    fid = SITE.get("formspree_id", "")
    action = f"https://formspree.io/f/{esc(fid)}" if fid else ""
    return f"""<section id="contact" class="contact">
  <h2 class="section-title">Contact<span>お問い合わせ</span></h2>
  <div class="contact-body">
    <p class="contact-lead">お仕事のご相談は、下のフォームからご連絡ください。</p>
    <form class="contact-form" action="{action}" method="POST" novalidate>
      <div class="field"><label for="cf-name">お名前<span class="req">必須</span></label><input id="cf-name" name="name" type="text" autocomplete="name" required></div>
      <div class="field"><label for="cf-company">会社名<span class="opt">任意</span></label><input id="cf-company" name="company" type="text" autocomplete="organization"></div>
      <div class="field"><label for="cf-email">メールアドレス<span class="req">必須</span></label><input id="cf-email" name="email" type="email" autocomplete="email" required></div>
      <div class="field"><label for="cf-message">ご相談内容<span class="req">必須</span></label><textarea id="cf-message" name="message" rows="6" required></textarea></div>
      <input type="text" name="_gotcha" class="hp" tabindex="-1" autocomplete="off" aria-hidden="true">
      <input type="hidden" name="_subject" value="ポートフォリオサイトからのお問い合わせ">
      <button type="submit" class="form-submit">送信する</button>
      <p class="form-status" role="status" aria-live="polite"></p>
    </form>
    <p class="contact-alt">メールでも受け付けています：<a href="mailto:{esc(mail)}">{esc(mail)}</a></p>
  </div>
</section>"""


def build_index() -> str:
    base = ""
    groups = []
    for c in CATEGORIES:
        items = [w for w in WORKS if w["category"] == c["id"]]
        if not items:
            continue
        # 最初の分類の1段目（2枚）はファーストビューに入りうるので先に読む
        cards = "\n".join(work_card(w, base, eager=not groups and i < 2) for i, w in enumerate(items))
        groups.append(f"""<section class="works-group" id="works-{c['id']}" aria-labelledby="h-{c['id']}">
  <h3 class="group-title" id="h-{c['id']}">{esc(c['label'])}</h3>
  <ul class="cards{' cards--3' if len(items) == 3 else ''}">
{cards}
  </ul>
</section>""")
    nav = "".join(
        f'<a href="#works-{c["id"]}">{esc(c["label"])}</a>'
        for c in CATEGORIES if any(w["category"] == c["id"] for w in WORKS))
    body = f"""<section class="intro">
  <h1 class="intro-name">{esc(SITE['name_en'])}</h1>
  <div class="intro-body">
    <p class="intro-lead">{esc(SITE['name_ja'])}<span>{esc(SITE['role'])}</span></p>
    <div class="intro-text"><p>{jp(SITE['lead'])}</p><p>{jpb(SITE['top_intro']).replace('｜', '<br class="br-pc">')}</p><p><a class="text-link" href="about.html">経歴と考え方を見る</a></p></div>
  </div>
</section>
<section id="works" class="works">
  <h2 class="section-title">Works<span>制作物</span></h2>
  <div class="works-body">
  <nav class="works-nav" aria-label="作品の分類">{nav}</nav>
{''.join(groups)}
  </div>
</section>
{other_block(base)}
{contact_block()}"""
    return page("", body, base, "works")


def other_block(base: str) -> str:
    """Other Works：詳細ページを持たない制作物。小さめのグリッドに一言を添え、クリックで拡大する。"""
    if not OTHER_WORKS:
        return ""
    cells = "".join(f'<li><button type="button" class="zoom" data-zoom>{img_tag(n, a, base)}</button><p class="other-caption">{jpb(a)}</p></li>' for n, a in OTHER_WORKS)
    return f"""<section id="other-works" class="works works--other">
  <h2 class="section-title">Other Works<span>その他の制作物</span></h2>
  <div class="works-body"><ul class="grid grid--other">{cells}</ul></div>
</section>
<dialog class="lightbox" aria-label="拡大表示"><button type="button" class="lightbox-close" aria-label="閉じる">閉じる</button><img alt=""></dialog>"""


def _year(y: str) -> str:
    """「2022.4 – 2024.5（2年2ヶ月）」の在籍期間だけを小さく添える。"""
    if "（" in y:
        d, dur = y.split("（", 1)
        return f'{esc(d.strip())}<small class="timeline-dur">{esc(dur.rstrip("）"))}</small>'
    return esc(y)


def _nth_year() -> str:
    """在籍中の会社（「2024.6 – 現在」）の「◯年目」。Now の横に添える。
    ビルド時に計算し、表示時にも main.js が今日の日付で更新する。"""
    for y, _, _ in ABOUT["career"]:
        m = re.match(r"(\d{4})\.(\d{1,2}) – 現在$", y)
        if m:
            sy, sm = int(m[1]), int(m[2])
            today = datetime.date.today()
            nth = ((today.year - sy) * 12 + today.month - sm) // 12 + 1
            return f'<small class="timeline-dur" data-since="{sy}-{sm}">{nth}年目</small>'
    return ""


def build_about() -> str:
    base = ""
    chips = lambda xs: "".join(f"<li>{esc(x)}</li>" for x in xs)
    career = "".join(f'<li class="timeline-item"><span class="timeline-year">{_year(y)}</span><h3>{jp(org)}</h3><p>{jpb(t)}</p></li>' for y, org, t in ABOUT["career"])
    career += f'<li class="timeline-item timeline-item--now"><span class="timeline-year">Now{_nth_year()}</span><h3>デザイナー／ディレクター</h3><p>{jpb("不動産の現場を知る立場から、Webとグラフィックの両方を担当")}</p></li>'
    principles = "".join(
        f'<li><figure class="principle-art">{img_tag(f"about/principle{i}", "", base)}</figure><h3>{jp(h)}</h3><p>{jpb(t)}</p><p class="principle-example"><span>実例</span>{jpb(ex)}</p></li>'
        for i, (h, t, ex) in enumerate(ABOUT["principles"], 1))
    roles = "".join(f'<li class="role"><h3>{esc(h)}</h3><ul class="chips">{chips(xs)}</ul></li>' for h, xs in ABOUT["roles"])
    tools = "".join(f'<div class="toolset"><dt>{esc(h)}</dt><dd><ul class="chips chips--quiet">{chips(xs)}</ul></dd></div>' for h, xs in ABOUT["tools"])
    lic = "".join(f'<li>{f"<span>{esc(y)}</span>" if y else ""}{esc(t)}</li>' for y, t in ABOUT["licenses"])
    intro = "".join(f"<p>{jpb(p)}</p>" for p in SITE["intro"])
    photo = f'<figure class="about-photo">{img_tag(SITE["photo"], SITE["name_ja"], base, eager=True)}</figure>' if SITE.get("photo") else ""
    body = f"""<article class="about">
  <header class="about-head">
    <h1 class="page-title">About<span>わたしについて</span></h1>
    {photo}
    <div class="about-intro">
      <p class="about-name">{esc(SITE['name_ja'])}<span>{esc(SITE['role'])}</span></p>
      {intro}
    </div>
  </header>
  <section class="block block--media"><h2 class="block-title">デザインで大切にしていること</h2><ul class="principles">{principles}</ul></section>
  <section class="block block--media"><h2 class="block-title">経歴</h2><ol class="timeline">{career}</ol></section>
  <section class="block block--media"><h2 class="block-title">担当領域</h2><ul class="roles">{roles}</ul></section>
  <section class="block block--media"><h2 class="block-title">ツール</h2><dl class="toolsets">{tools}</dl></section>
  <section class="block block--media"><h2 class="block-title">資格</h2><ul class="licenses">{lic}</ul></section>
  <nav class="about-next" aria-label="次に見るページ">
    <a href="index.html#works"><small>次に見る</small>作品を見る</a>
    <a href="index.html#contact"><small>お仕事のご相談</small>お問い合わせ</a>
  </nav>
</article>"""
    pre = [image(SITE["photo"])[0]] if SITE.get("photo") else []
    return page("About", body, base, "about", "小池菜月の経歴、デザインで大切にしていること、担当領域、使用ツール、資格。", preload=pre)


def grid(items: list, base: str) -> str:
    cls = "grid grid--2" if len(items) in (2, 4) else "grid grid--4" if len(items) == 8 else "grid"
    # 全部が横長の画像なら、正方形のマスではなく横長のマスにして上下の余白を詰める
    ratios = [image(n)[1] / image(n)[2] for n, _ in items]
    if min(ratios) >= 1.3:
        cls += " grid--wide"
    cells = "".join(f'<li><button type="button" class="zoom" data-zoom>{img_tag(n, a, base)}</button><p class="grid-caption">{jpb(a)}</p></li>' for n, a in items)
    return f'<ul class="{cls}">{cells}</ul>'


def ba(x: dict, base: str) -> str:
    """改善事例 1件。before/after が揃っていれば左右に並べ、説明はテキストで添える。"""
    if not x.get("after"):
        return f'<article class="ba ba--single"><h3 class="ba-title">{jp(x["title"])}</h3><button type="button" class="zoom" data-zoom>{img_tag(x["image"], x["title"], base)}</button></article>'
    sides = ""
    for key, label, mark in (("before", "Before", "✕"), ("after", "After", "✓")):
        if not x.get(key):
            continue
        notes = "".join(f'<li><span aria-hidden="true">{mark}</span>{jpb(n)}</li>' for n in x.get(f"{key}_notes", []))
        sides += f'<figure class="ba-side ba-side--{key}"><p class="ba-label">{label}</p><button type="button" class="zoom" data-zoom>{img_tag(x[key], f"{x['title']}（{label}）", base)}</button><figcaption><ul class="ba-notes">{notes}</ul></figcaption></figure>'
    return f'<article class="ba"><h3 class="ba-title">{jp(x["title"])}</h3><div class="ba-pair">{sides}</div></article>'


def build_work(i: int, w: dict) -> str:
    base = "../"
    cat = next(c for c in CATEGORIES if c["id"] == w["category"])
    meta = "".join(f"<div><dt>{esc(k)}</dt><dd>{jpb(v)}</dd></div>" for k, v in w["meta"])
    if w.get("url"):
        label = w["url"].split("//", 1)[-1].rstrip("/")
        meta += f'<div><dt>URL</dt><dd><a href="{esc(w["url"])}" target="_blank" rel="noopener">{esc(label)}</a></dd></div>'
    sections = "".join(f'<section class="block"><h2 class="block-title">{esc(h)}</h2><p>{jpb(t)}</p></section>' for h, t in w["sections"])
    if w.get("compare"):
        c = w["compare"]
        cols = ""
        for label, vals in c["cols"]:
            rows = "".join(f"<div><dt>{esc(r)}</dt><dd>{jpb(v)}</dd></div>" for r, v in zip(c["rows"], vals))
            cols += f'<article class="compare-col"><h3>{esc(label)}</h3><dl>{rows}</dl></article>'
        sections += f'<section class="block block--media"><h2 class="block-title">{esc(c["title"])}</h2><div class="compare">{cols}</div></section>'
    results = "".join(f"<li>{jpb(r)}</li>" for r in w["results"])
    parts = [f"""<section class="block"><h2 class="block-title">成果</h2><ul class="results">{results}</ul></section>"""] if w["results"] else []
    if w.get("reflection"):
        parts.append(f'<section class="block"><h2 class="block-title">振り返り</h2><p>{jpb(w["reflection"])}</p></section>')
    if w.get("ia"):
        x = w["ia"]
        th = "".join(f'<th scope="col">{esc(h)}</th>' for h in x["head"])
        trs = "".join(
            f'<tr class="ia-row ia-row--{"free" if reg == "不要" else "member"}"><th scope="row" data-label="{esc(x["head"][0])}">{esc(goal)}</th>'
            f'<td data-label="{esc(x["head"][1])}"><span class="ia-fn">{jpb(fn)}</span><span class="ia-detail">{jpb(detail)}</span></td>'
            f'<td class="ia-reg" data-label="{esc(x["head"][2])}">{esc(reg)}</td></tr>'
            for goal, fn, detail, reg in x["rows"])
        pts = "".join(f'<div class="ia-point"><h4>{esc(t)}</h4><p>{jpb(d)}</p></div>' for t, d in x["points"])
        parts.append(f'<section class="block block--media"><h2 class="block-title">整理</h2><div class="ia"><h3 class="ia-title">{jp(x["title"])}</h3><p class="ia-lead">{jpb(x["lead"])}</p><p class="ia-note">{jpb(x["note"])}</p>'
                     f'<table class="ia-table"><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table><div class="ia-points">{pts}</div></div></section>')
    if w.get("gallery"):
        figs = "".join(f'<figure>{img_tag(n, a, base)}<figcaption>{jpb(a)}</figcaption></figure>' for n, a in w["gallery"])
        parts.append(f'<section class="block block--media"><h2 class="block-title">{esc(w["gallery_title"])}</h2><div class="stack">{figs}</div></section>')
    if w.get("improvements"):
        parts.append(f'<section class="block block--media"><h2 class="block-title">UI/UXの改善</h2><div class="ba-list">{"".join(ba(x, base) for x in w["improvements"])}</div></section>')
    if w.get("extra"):
        e = w["extra"]
        tabs = ""
        if e.get("tabs"):
            btns = "".join(f'<button type="button" role="tab" id="tab-{k}" aria-controls="panel-{k}" aria-selected="{"true" if k == 0 else "false"}" tabindex="{0 if k == 0 else -1}">{esc(a)}</button>' for k, (n, a) in enumerate(e["tabs"]))
            panels = "".join(f'<div class="tab-panel" role="tabpanel" id="panel-{k}" aria-labelledby="tab-{k}"{"" if k == 0 else " hidden"}><button type="button" class="zoom" data-zoom>{img_tag(n, a, base)}</button></div>' for k, (n, a) in enumerate(e["tabs"]))
            n_tabs = len(e["tabs"])
            nav = f'<div class="tab-step"><button type="button" class="tab-prev" aria-label="前の画像">前へ</button><span class="tab-count" aria-live="polite">1 / {n_tabs}</span><button type="button" class="tab-next" aria-label="次の画像">次へ</button></div>'
            tabs = f'<div class="tabs"><div class="tab-list" role="tablist" aria-label="{esc(e["title"])}">{btns}</div>{nav}<div class="tab-stage">{panels}</div><p class="tab-note">左右にスワイプ、または「前へ／次へ」で切り替えられます。画像を押すと拡大できます</p></div>'
        media = tabs + (f'<figure class="plate plate--detail"><button type="button" class="zoom" data-zoom>{img_tag(e["image"][0], e["image"][1], base)}</button></figure>' if e.get("image") else "") + (grid(e["images"], base) if e.get("images") else "")
        parts.append(f'<section class="block block--media"><h2 class="block-title">{esc(e["title"])}</h2><p>{jpb(e["text"])}</p>{media}</section>')
    for key in ("gallery_grid", "gallery3_grid", "gallery2_grid"):  # 代表 → ほかの同種 → 別種（年賀状）の順
        if w.get(key):
            t = w[key.replace("_grid", "_title")]
            g = grid(w[key], base)
            if key == "gallery3_grid":
                g = g.replace('<ul class="grid', '<ul class="grid grid--other', 1)
            if not t:  # 見出しなし＝直前の同じ種類の制作物の続きとして、同じブロックの下に小さく並べる
                parts[-1] = parts[-1].replace("</section>", f"{g}</section>")
                continue
            parts.append(f'<section class="block block--media"><h2 class="block-title">{esc(t)}</h2>{g}</section>')

    prev_w, next_w = WORKS[i - 1] if i > 0 else None, WORKS[i + 1] if i + 1 < len(WORKS) else None
    pager = '<nav class="pager" aria-label="作品の移動">'
    pager += f'<a class="pager-prev" href="{prev_w["slug"]}.html"><small>前の作品</small>{esc(prev_w["title"])}</a>' if prev_w else "<span></span>"
    pager += f'<a class="pager-index" href="../index.html#works-{cat["id"]}">一覧へ戻る</a>'
    pager += f'<a class="pager-next" href="{next_w["slug"]}.html"><small>次の作品</small>{esc(next_w["title"])}</a>' if next_w else "<span></span>"
    pager += "</nav>"

    if w.get("lps"):
        btns, panels = "", ""
        for k, (n, label) in enumerate(w["lps"]):
            lp_path, iw, ih = image(n)
            if k == 0:
                path = lp_path
            attrs = 'loading="eager" fetchpriority="high" class="is-eager"' if k == 0 else 'loading="lazy"'
            btns += f'<button type="button" role="tab" id="tab-{k}" aria-controls="panel-{k}" aria-selected="{"true" if k == 0 else "false"}" tabindex="{0 if k == 0 else -1}">{esc(label)}</button>'
            panels += f'<div class="tab-panel" role="tabpanel" id="panel-{k}" aria-labelledby="tab-{k}"{"" if k == 0 else " hidden"}><div class="lp-frame" tabindex="0" aria-label="{esc(label)}のLP全体（スクロールできます）"><img src="{base}{lp_path}" alt="AI査定LP {esc(label)} の全体" width="{iw}" height="{ih}" {attrs}></div></div>'
        hero = f'<figure class="plate plate--hero plate--lp"><div class="tabs tabs--lp"><div class="tab-list" role="tablist" aria-label="LPの切り替え">{btns}</div><div class="tab-stage">{panels}</div></div><figcaption>上のボタンで3つのLPを切り替え、枠の中をスクロールすると全体を見られます</figcaption></figure>'
    elif w.get("lp"):
        path, iw, ih = image(w["lp"])
        hero = f'''<figure class="plate plate--hero plate--lp"><div class="lp-frame" tabindex="0" aria-label="LP全体（スクロールできます）"><img src="{base}{path}" alt="{esc(w['title'])} の全体" width="{iw}" height="{ih}" loading="eager" fetchpriority="high" class="is-eager"></div><figcaption>枠の中をスクロールすると、LP全体を見られます</figcaption></figure>'''
    else:
        hero = f'<figure class="plate plate--hero">{img_tag(w["cover"], w["title"], base, eager=True, crop=w.get("cover_crop"))}</figure>'
        path = image(w["cover"], w.get("cover_crop"))[0]
    body = f"""<p class="back"><a class="back-link" href="../index.html#works-{cat['id']}">作品一覧に戻る</a></p>
<article class="work">
  <header class="work-head">
    {hero}
    <div class="work-info">
      <p class="work-cat"><a href="../index.html#works-{cat['id']}">{esc(cat['label'])}</a></p>
      <h1 class="page-title">{jp(w['title'])}</h1>
      <p class="work-summary">{jpb(w['summary'])}</p>
      <dl class="work-meta">{meta}</dl>
    </div>
  </header>
  <div class="work-body">
    {sections}
    {''.join(parts)}
  </div>
  {pager}
</article>
<dialog class="lightbox" aria-label="拡大表示"><button type="button" class="lightbox-close" aria-label="閉じる">閉じる</button><img alt=""></dialog>"""
    return page(w["title"], body, base, "works", w["summary"], preload=[path])


def build_404() -> str:
    # どの階層のURLでも表示されるので、リンクはルートからの絶対パスにする
    base = "/"
    body = """<section class="notfound">
  <p class="notfound-code">404</p>
  <h1 class="notfound-title">ページが見つかりませんでした</h1>
  <p class="notfound-text">URLが間違っているか、ページが移動・削除された可能性があります。</p>
  <p><a class="text-link" href="/">トップへ戻る</a></p>
</section>"""
    html = page("ページが見つかりませんでした", body, base, "")
    if not SITE["noindex"]:
        html = html.replace('<meta name="viewport"', '<meta name="robots" content="noindex">\n<meta name="viewport"', 1)
    return html


def build_privacy() -> str:
    # 本文はリポジトリ直下の privacy.md で管理し、見出し・段落・箇条書き・区切り線だけをHTMLにする
    base = "../"
    title, intro, sections, cur, foot, items = "", [], [], None, [], []

    def flush_list() -> None:
        if items:
            (cur[1] if cur else intro).append("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in items) + "</ul>")
            items.clear()

    after_rule = False
    for line in (ROOT / "privacy.md").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("- "):
            items.append(line[2:])
            continue
        flush_list()
        if not line:
            continue
        if line.startswith("# "):
            title = line[2:]
        elif line.startswith("## "):
            cur = (line[3:], [])
            sections.append(cur)
        elif line == "---":
            after_rule = True
        elif after_rule:
            foot.append(f"<p>{esc(line)}</p>")
        else:
            (cur[1] if cur else intro).append(f"<p>{jpb(line)}</p>")
    flush_list()
    blocks = "".join(f'<section class="block"><h2 class="block-title">{esc(h)}</h2>{"".join(ps)}</section>' for h, ps in sections)
    body = f"""<article class="privacy">
  <header class="privacy-head">
    <h1 class="page-title">{esc(title)}</h1>
    {"".join(intro)}
  </header>
  {blocks}
  <footer class="privacy-foot">{"".join(foot)}</footer>
</article>"""
    return page(title, body, base, "", "お問い合わせフォームで受け取る個人情報と、アクセス解析の取り扱いについて。")


def main() -> None:
    (ROOT / "privacy").mkdir(exist_ok=True)
    (ROOT / "privacy" / "index.html").write_text(build_privacy(), encoding="utf-8")
    (ROOT / "404.html").write_text(build_404(), encoding="utf-8")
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
    print(f"built {3 + len(WORKS)} pages, {len(_dims)} images")


if __name__ == "__main__":
    main()
