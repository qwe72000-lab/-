#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""집노트 정적 블로그 빌더 (파이썬 표준 라이브러리만 사용).

content/posts/*.md 를 읽어 저장소 루트에 정적 사이트를 만든다.
  index.html, posts/<slug>/index.html, posts.json, sitemap.xml,
  feed.xml, robots.txt, 404.html, assets/style.css, assets/app.js,
  assets/favicon.svg

실행:
    python3 build_site.py
"""
from __future__ import annotations

import html
import json
import re
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CONTENT_DIR = ROOT / "content" / "posts"
TEMPLATE_DIR = ROOT / "templates"
ASSETS_DIR = ROOT / "assets"
AFFILIATE_FILE = ROOT / "affiliate_links.json"
OG_IMAGE_PATH = ASSETS_DIR / "og-image.png"
OG_IMAGE_ALT = "집노트 — 신혼·입주·가전 실전 가이드"

SITE_NAME = "집노트"
SITE_TAGLINE = "신혼·입주·가전 실전 가이드"
SITE_DESC = "입주 일정, 대출 서류, 가구·가전 고르는 기준을 표와 체크리스트로 정리한 생활 가이드."
BASE_URL = "https://qwe72000-lab.github.io/-/"
# 검색엔진 소유확인 — Google Search Console (URL 접두어 속성 https://qwe72000-lab.github.io/-/)
GOOGLE_SITE_VERIFICATION = "1IZKGOozIWoPmcQS_u8IdM1cu14_w-_1nN963-88KKk"
OG_IMAGE_URL = BASE_URL + "assets/og-image.png"
FEED_URL = BASE_URL + "feed.xml"
FEED_LIMIT = 10
KST = timezone(timedelta(hours=9))
DISCLOSURE = (
    "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
)

LINK_TOKEN = "[내_쿠팡파트너스_링크]"
PHOTO_RE = re.compile(r"^\[여기에\s*직접\s*찍은\s*사진.*\]\s*$")
DISCLOSURE_RE = re.compile(r"쿠팡\s*파트너스\s*활동")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
LIST_ITEM_RE = re.compile(r"^([-*]|\d+\.)\s+(.*)$")

# ---------------------------------------------------------------------------
# 아주 작은 마크다운 렌더러
# ---------------------------------------------------------------------------


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def plain_text(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r"\1", text)
    return text.strip()


def inline_md(text: str) -> str:
    out = html.escape(text, quote=False)
    out = re.sub(
        r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
        lambda m: (
            f'<a href="{html.escape(m.group(2), quote=True)}" '
            'target="_blank" rel="noopener sponsored nofollow">'
            f"{m.group(1)}</a>"
        ),
        out,
    )
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return out


def split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _indent_of(line: str) -> int:
    expanded = line.expandtabs(2)
    return len(expanded) - len(expanded.lstrip(" "))


def _is_list_line(line: str) -> bool:
    return bool(re.match(r"^\s*(?:[-*]|\d+\.)\s+", line))


def parse_list(lines: list[str], i: int) -> tuple[str, int, int]:
    """리스트 블록을 파싱해 (html, next_index, 체크항목수)를 돌려준다."""
    n = len(lines)
    base = _indent_of(lines[i])
    ordered = bool(re.match(r"^\d+\.\s+", lines[i].lstrip()))
    items: list[list] = []  # [content, [child_html, ...]]
    tasks = 0

    while i < n:
        raw = lines[i]
        if not raw.strip():
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            if j < n and _indent_of(lines[j]) > base and _is_list_line(lines[j]):
                i = j
                continue
            break
        ind = _indent_of(raw)
        if ind < base:
            break
        if ind > base:
            if not items:
                break
            child_html, i, ctasks = parse_list(lines, i)
            items[-1][1].append(child_html)
            tasks += ctasks
            continue
        stripped = raw.strip()
        m = LIST_ITEM_RE.match(stripped)
        if not m:
            break
        if bool(re.match(r"^\d+\.\s+", stripped)) != ordered:
            break
        items.append([m.group(2).strip(), []])
        i += 1

    tag = "ol" if ordered else "ul"
    all_tasks = (
        (not ordered)
        and bool(items)
        and all(re.match(r"^\[[ xX]\]\s+", c) for c, _ in items)
    )
    parts: list[str] = []
    for content, children in items:
        cm = re.match(r"^\[([ xX])\]\s+(.*)$", content)
        child_html = "".join(children)
        if cm:
            tasks += 1
            done = cm.group(1).lower() == "x"
            cls = "task done" if done else "task"
            pressed = "true" if done else "false"
            parts.append(
                f'<li class="{cls}">'
                f'<button type="button" class="tick" aria-label="체크 항목" aria-pressed="{pressed}"></button>'
                f'<span class="task-text">{inline_md(cm.group(2))}</span>{child_html}</li>'
            )
        else:
            parts.append(f"<li>{inline_md(content)}{child_html}</li>")
    cls_attr = ' class="checklist"' if all_tasks else ""
    return f"<{tag}{cls_attr}>" + "".join(parts) + f"</{tag}>", i, tasks


def render_markdown(lines: list[str]) -> tuple[str, list[tuple[str, str]], dict]:
    out: list[str] = []
    toc: list[tuple[str, str]] = []
    stats = {"tables": 0, "tasks": 0, "sections": 0}
    h2_count = 0
    i = 0
    n = len(lines)

    def is_block_start(k: int) -> bool:
        if k >= n:
            return False
        s = lines[k].strip()
        if not s:
            return True
        if re.match(r"^#{2,4}\s+", s):
            return True
        if s.startswith("|") and k + 1 < n and TABLE_SEP_RE.match(lines[k + 1].strip()):
            return True
        if s.startswith(">"):
            return True
        if re.match(r"^[-*]\s+", s) or re.match(r"^\d+\.\s+", s):
            return True
        if re.fullmatch(r"-{3,}|\*{3,}", s):
            return True
        return False

    while i < n:
        s = lines[i].strip()
        if not s:
            i += 1
            continue

        hm = re.match(r"^(#{2,4})\s+(.*)$", s)
        if hm:
            level = len(hm.group(1))
            text = hm.group(2).strip()
            if level == 2:
                h2_count += 1
                hid = f"sec-{h2_count}"
                toc.append((hid, plain_text(text)))
                out.append(f'<h2 id="{hid}">{inline_md(text)}</h2>')
                stats["sections"] += 1
            else:
                out.append(f"<h{level}>{inline_md(text)}</h{level}>")
            i += 1
            continue

        if s.startswith("|") and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1].strip()):
            header = split_row(s)
            i += 2
            rows: list[list[str]] = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i].strip()))
                i += 1
            thead = "".join(f'<th scope="col">{inline_md(c)}</th>' for c in header)
            tbody = "".join(
                "<tr>" + "".join(f"<td>{inline_md(c)}</td>" for c in r) + "</tr>"
                for r in rows
            )
            out.append(
                '<div class="table-wrap" role="region" aria-label="표" tabindex="0">'
                f"<table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table></div>"
            )
            stats["tables"] += 1
            continue

        if s.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            out.append(
                "<blockquote>" + "<br>".join(inline_md(x) for x in buf) + "</blockquote>"
            )
            continue

        if re.fullmatch(r"-{3,}|\*{3,}", s):
            out.append("<hr>")
            i += 1
            continue

        if re.match(r"^[-*]\s+", s) or re.match(r"^\d+\.\s+", s):
            list_html, i, ntasks = parse_list(lines, i)
            out.append(list_html)
            stats["tasks"] += ntasks
            continue

        buf = [s]
        i += 1
        while i < n and lines[i].strip() and not is_block_start(i):
            buf.append(lines[i].strip())
            i += 1
        out.append("<p>" + inline_md(" ".join(buf)) + "</p>")

    return "\n".join(out), toc, stats


# ---------------------------------------------------------------------------
# 글 파싱 + 정리
# ---------------------------------------------------------------------------


def drop_affiliate_column(lines: list[str]) -> list[str]:
    """표 머리글에 '쿠팡 자리' 같은 열이 있으면 열째로 버린다."""
    out: list[str] = []
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if (
            s.startswith("|")
            and i + 1 < len(lines)
            and TABLE_SEP_RE.match(lines[i + 1].strip())
        ):
            header = split_row(s)
            rows: list[list[str]] = []
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append(split_row(lines[j]))
                j += 1
            drop = [
                k
                for k, h in enumerate(header)
                if "쿠팡" in h or ("구매" in h and "링크" in h)
            ]
            if drop:
                keep = [k for k in range(len(header)) if k not in drop]

                def rebuild(cells: list[str]) -> str:
                    picked = [cells[k] if k < len(cells) else "" for k in keep]
                    return "| " + " | ".join(picked) + " |"

                out.append(rebuild(header))
                out.append("| " + " | ".join(["---"] * len(keep)) + " |")
                out.extend(rebuild(r) for r in rows)
            else:
                out.extend(lines[i:j])
            i = j
            continue
        out.append(lines[i])
        i += 1
    return out


def resolve_placeholder(line: str, links: dict) -> tuple[str, str | None]:
    """[내_쿠팡파트너스_링크] 를 실제 제휴 링크로 바꾸거나 깔끔히 지운다."""
    if LINK_TOKEN not in line:
        return line, None

    key = ""
    m = re.search(r"\*\*(.+?)\*\*", line)
    if m:
        key = m.group(1).strip()
    else:
        m2 = re.match(
            r"^\s*-\s*(?:\[[ xX]\]\s*)?(.+?)\s*(?:—|–|-)\s*" + re.escape(LINK_TOKEN),
            line,
        )
        if m2:
            key = m2.group(1).strip()

    key_norm = re.sub(r"\s+", "", key)
    url = None
    for name, value in (links or {}).items():
        if isinstance(value, str) and re.sub(r"\s+", "", str(name)) == key_norm:
            if value.startswith("http"):
                url = value
                break

    if url:
        return line.replace(LINK_TOKEN, f"[상품 보기]({url})"), url

    new = re.sub(r"\s*[—–-]\s*" + re.escape(LINK_TOKEN), "", line)
    new = new.replace(LINK_TOKEN, "")
    indent = re.match(r"^\s*", new).group(0)
    body = re.sub(r"\s+", " ", new.strip())
    body = re.sub(r"(\*\*)\s*[—–-]\s*$", r"\1", body)
    return (indent + body).rstrip(), None


def clean_body(lines: list[str], links: dict) -> tuple[list[str], list[str]]:
    lines = drop_affiliate_column(lines)
    out: list[str] = []
    used: list[str] = []
    for line in lines:
        s = line.strip()
        if re.fullmatch(r"<!--.*?-->", s):
            continue
        if PHOTO_RE.match(s):
            continue
        if s.startswith(">") and DISCLOSURE_RE.search(s):
            continue
        if LINK_TOKEN in line:
            line, url = resolve_placeholder(line, links)
            if url:
                used.append(url)
            if not line.strip():
                continue
        out.append(line.rstrip())

    cleaned: list[str] = []
    for line in out:
        if not line.strip():
            if cleaned and not cleaned[-1].strip():
                continue
            cleaned.append("")
        else:
            cleaned.append(line)
    while cleaned and not cleaned[0].strip():
        cleaned.pop(0)
    while cleaned and not cleaned[-1].strip():
        cleaned.pop()
    return cleaned, used


def parse_post(path: Path, affiliate: dict) -> dict:
    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines()

    raw_title = ""
    for line in lines:
        if line.startswith("# "):
            raw_title = line[2:].strip()
            break

    meta: dict[str, str] = {}
    for line in lines:
        mm = re.match(r"^-\s+\*\*(.+?)\*\*\s*:\s*(.+)$", line.strip())
        if mm:
            meta[mm.group(1).strip()] = mm.group(2).strip()

    order = 0
    title = raw_title
    nm = re.match(r"^(\d+)[.)]\s*(.+)$", raw_title)
    if nm:
        order = int(nm.group(1))
        title = nm.group(2).strip()

    slug = ""
    sm = re.search(r"`([^`]+)`", meta.get("URL 슬러그", ""))
    if sm:
        slug = sm.group(1).strip()
    if not slug:
        slug = re.sub(r"[^a-z0-9\-]+", "", path.stem.lower()) or f"post-{order}"
    slug = re.sub(r"[^a-z0-9\-]+", "-", slug.lower()).strip("-")

    category = meta.get("카테고리", "기타").strip() or "기타"
    description = meta.get("메타설명", "").strip()
    tags = [t.strip() for t in meta.get("추천 태그", "").split(",") if t.strip()]

    # 본문: 시작/끝 마커 사이만 사용
    start_idx = None
    end_idx = len(lines)
    for idx, line in enumerate(lines):
        if "본문 시작" in line and line.strip().startswith("<!--"):
            start_idx = idx + 1
        elif "본문 끝" in line and line.strip().startswith("<!--"):
            end_idx = idx
    body_lines = lines[start_idx:end_idx] if start_idx is not None else lines[1:]

    links = affiliate.get(slug, {}) if isinstance(affiliate, dict) else {}
    if isinstance(links, dict) and isinstance(links.get("links"), dict):
        links = links["links"]
    if not isinstance(links, dict):
        links = {}

    cleaned, used_links = clean_body(body_lines, links)
    body_html, toc, stats = render_markdown(cleaned)

    text_plain = re.sub(r"<[^>]+>", "", body_html)
    char_count = len(re.sub(r"\s+", "", text_plain))
    minutes = max(1, round(char_count / 500))

    return {
        "order": order,
        "slug": slug,
        "title": title,
        "description": description,
        "category": category,
        "tags": tags,
        "body_html": body_html,
        "toc": toc,
        "stats": stats,
        "used_links": used_links,
        "minutes": minutes,
        "char_count": char_count,
        "source": path.name,
        "published_meta": meta.get("발행일") or meta.get("작성일") or "",
    }


# ---------------------------------------------------------------------------
# HTML 조각
# ---------------------------------------------------------------------------

HOUSE_SVG = (
    '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10v9.5h13V10"/><path d="M10 19.5v-5h4v5"/></svg>'
)
MOON_SVG = (
    '<svg class="icon-moon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/></svg>'
)
SUN_SVG = (
    '<svg class="icon-sun" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4'
    'M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
)
SEARCH_SVG = (
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.2-3.2"/></svg>'
)
FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="16" fill="#1f6f5c"/>'
    '<path d="M32 13 12 31h6v20h11V38h6v13h11V31h6L32 13z" fill="#ffffff"/></svg>\n'
)

THEME_BOOT_JS = (
    "<script>(function(){try{var t=localStorage.getItem('home-note-theme');"
    "if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}"
    "}catch(e){}})();</script>"
)


def head_html(*, title: str, description: str, canonical: str, root: str,
              og_type: str = "website", keywords: list[str] | None = None,
              jsonld: dict | None = None, noindex: bool = False,
              article: dict | None = None) -> str:
    kw = ""
    if keywords:
        kw = f'\n<meta name="keywords" content="{esc(", ".join(keywords))}">'
    robots = (
        '<meta name="robots" content="noindex, follow">'
        if noindex
        else '<meta name="robots" content="index, follow, max-image-preview:large">'
    )
    verify_meta = ""
    if GOOGLE_SITE_VERIFICATION:
        verify_meta = (
            '\n<meta name="google-site-verification" '
            f'content="{esc(GOOGLE_SITE_VERIFICATION)}" />'
        )
    has_og_image = OG_IMAGE_PATH.exists()
    og_image = ""
    if has_og_image:
        og_image = (
            f'\n<meta property="og:image" content="{esc(OG_IMAGE_URL)}">'
            '\n<meta property="og:image:width" content="1200">'
            '\n<meta property="og:image:height" content="630">'
            f'\n<meta property="og:image:alt" content="{esc(OG_IMAGE_ALT)}">'
            f'\n<meta name="twitter:image" content="{esc(OG_IMAGE_URL)}">'
            f'\n<meta name="twitter:image:alt" content="{esc(OG_IMAGE_ALT)}">'
        )
    twitter_card = "summary_large_image" if has_og_image else "summary"
    article_meta = ""
    if article:
        bits: list[str] = []
        if article.get("published"):
            bits.append(
                f'\n<meta property="article:published_time" content="{esc(article["published"])}">'
            )
        if article.get("modified"):
            bits.append(
                f'\n<meta property="article:modified_time" content="{esc(article["modified"])}">'
            )
        if article.get("section"):
            bits.append(
                f'\n<meta property="article:section" content="{esc(article["section"])}">'
            )
        for tag in article.get("tags") or []:
            bits.append(f'\n<meta property="article:tag" content="{esc(tag)}">')
        article_meta = "".join(bits)
    ld = ""
    if jsonld:
        ld_text = json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/")
        ld = f'\n<script type="application/ld+json">{ld_text}</script>'
    return f"""<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
{robots}{kw}{verify_meta}
<link rel="canonical" href="{esc(canonical)}">
<link rel="alternate" type="application/rss+xml" title="{esc(SITE_NAME)} RSS" href="{esc(root)}feed.xml">
<meta name="theme-color" content="#1f6f5c" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f1311" media="(prefers-color-scheme: dark)">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:locale" content="ko_KR">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">{og_image}{article_meta}
<meta name="twitter:card" content="{twitter_card}">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<link rel="icon" href="{root}assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{root}assets/style.css">
{THEME_BOOT_JS}{ld}
</head>"""


def header_html(root: str) -> str:
    return f"""<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="{root}index.html" aria-label="{SITE_NAME} 홈">
      <span class="brand-mark" aria-hidden="true">{HOUSE_SVG}</span>
      <span class="brand-name">{SITE_NAME}</span>
    </a>
    <nav class="site-nav" aria-label="주요 메뉴">
      <a class="nav-link" href="{root}index.html#posts">글 목록</a>
      <button class="theme-btn" id="theme-toggle" type="button" aria-label="다크 모드 전환" aria-pressed="false">{MOON_SVG}{SUN_SVG}</button>
    </nav>
  </div>
</header>"""


def footer_html(root: str) -> str:
    return f"""<footer class="site-footer">
  <div class="wrap footer-inner">
    <div class="footer-brand"><span class="brand-mark" aria-hidden="true">{HOUSE_SVG}</span><span>{SITE_NAME}</span></div>
    <p class="footer-note">정보성 참고 가이드입니다. 제도·가격·제품 조건은 시점과 단지, 판매처에 따라 달라질 수 있으니 신청·구매 전 공식 안내와 계약 조건을 꼭 확인하세요.</p>
    <nav class="footer-nav" aria-label="바닥글 메뉴">
      <a href="{root}index.html">홈</a>
      <a href="{root}index.html#posts">글 목록</a>
      <a href="{root}feed.xml">RSS</a>
      <a href="#top">맨 위로</a>
    </nav>
    <p class="footer-copy">© {SITE_NAME}</p>
  </div>
</footer>"""


# ---------------------------------------------------------------------------
# 페이지 생성
# ---------------------------------------------------------------------------


def iso_dt(day: str, time: str = "09:00:00") -> str:
    """YYYY-MM-DD → ISO 8601(+09:00)."""
    return f"{day}T{time}+09:00"


def rfc822(day: str, time: str = "09:00:00") -> str:
    """YYYY-MM-DD → RFC 822(RSS pubDate) 문자열."""
    return format_datetime(datetime.fromisoformat(f"{day}T{time}+09:00"))


def organization_ld() -> dict:
    org: dict = {
        "@type": "Organization",
        "@id": BASE_URL + "#organization",
        "name": SITE_NAME,
        "url": BASE_URL,
    }
    logo_path = ASSETS_DIR / "logo-512.png"
    if logo_path.exists():
        org["logo"] = {
            "@type": "ImageObject",
            "url": BASE_URL + "assets/logo-512.png",
            "width": 512,
            "height": 512,
        }
    return org


def website_ld() -> dict:
    return {
        "@type": "WebSite",
        "@id": BASE_URL + "#website",
        "name": SITE_NAME,
        "description": SITE_DESC,
        "url": BASE_URL,
        "inLanguage": "ko",
        "publisher": {"@id": BASE_URL + "#organization"},
    }


def build_index(posts: list[dict], categories: list[str]) -> str:
    total_tasks = sum(p["stats"]["tasks"] for p in posts)
    total_tables = sum(p["stats"]["tables"] for p in posts)
    counts = {c: sum(1 for p in posts if p["category"] == c) for c in categories}

    chips = [
        f'<button class="chip is-active" type="button" data-cat="all" aria-pressed="true">전체 <span class="chip-count">{len(posts)}</span></button>'
    ]
    for cat in categories:
        chips.append(
            f'<button class="chip" type="button" data-cat="{esc(cat)}" aria-pressed="false">'
            f'{esc(cat)} <span class="chip-count">{counts[cat]}</span></button>'
        )

    cards = []
    for p in posts:
        num = f'{p["order"]:02d}' if p["order"] else ""
        hay = " ".join([p["title"], p["description"], p["category"], " ".join(p["tags"])]).lower()
        cards.append(
            f"""      <article class="card" data-cat="{esc(p['category'])}" data-search="{esc(hay)}">
        <a class="card-link" href="posts/{p['slug']}/">
          <div class="card-top"><span class="card-num">{num}</span><span class="card-cat">{esc(p['category'])}</span></div>
          <h2 class="card-title">{esc(p['title'])}</h2>
          <p class="card-desc">{esc(p['description'])}</p>
          <div class="card-foot"><span class="card-more">읽기 →</span><span>약 {p['minutes']}분</span></div>
        </a>
      </article>"""
        )

    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                **website_ld(),
                "potentialAction": {
                    "@type": "SearchAction",
                    "target": {
                        "@type": "EntryPoint",
                        "urlTemplate": BASE_URL + "?q={search_term_string}",
                    },
                    "query-input": "required name=search_term_string",
                },
            },
            organization_ld(),
            {
                "@type": "ItemList",
                "@id": BASE_URL + "#postlist",
                "name": f"{SITE_NAME} 글 목록",
                "numberOfItems": len(posts),
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": idx,
                        "url": f"{BASE_URL}posts/{p['slug']}/",
                        "name": p["title"],
                    }
                    for idx, p in enumerate(posts, 1)
                ],
            },
        ],
    }

    head = head_html(
        title=f"{SITE_NAME} — {SITE_TAGLINE}",
        description=SITE_DESC,
        canonical=BASE_URL,
        root="",
        keywords=[
            "신혼집", "입주준비", "입주체크리스트", "신혼부부대출", "디딤돌대출",
            "가구배치", "가전비교", "생활가이드",
        ],
        jsonld=jsonld,
    )

    return f"""<!doctype html>
<html lang="ko">
{head}
<body id="top">
{header_html("")}
<main>
  <section class="hero">
    <div class="wrap">
      <p class="eyebrow"><span class="eyebrow-dot" aria-hidden="true"></span>{SITE_TAGLINE}</p>
      <h1>새 집에 들어가기 전,<br>무엇부터 챙길지 한눈에</h1>
      <p class="lede">입주 타임라인과 대출 서류부터 가구·가전 고르는 기준까지. 표와 체크리스트로 정리한 실전 가이드를 모았습니다.</p>
      <ul class="hero-stats">
        <li><b>{len(posts)}</b>편 가이드</li>
        <li><b>{total_tasks}</b>개 체크 항목</li>
        <li><b>{total_tables}</b>개 비교표</li>
      </ul>
    </div>
  </section>

  <section class="wrap controls" id="posts" aria-label="글 목록">
    <label class="search-box">
      <span class="sr-only">글 검색</span>
      {SEARCH_SVG}
      <input id="search-input" type="search" placeholder="제목, 태그, 내용으로 검색" autocomplete="off" enterkeyhint="search">
    </label>
    <div class="chips" id="category-chips" role="group" aria-label="카테고리 필터">
      {''.join(chips)}
    </div>
    <p class="result-note" id="result-note" aria-live="polite">전체 {len(posts)}편</p>
    <div class="post-grid" id="post-grid">
{chr(10).join(cards)}
    </div>
    <div class="empty" id="empty-state" hidden>
      <p class="empty-title">검색 결과가 없습니다</p>
      <p class="empty-desc">다른 검색어를 입력하거나 카테고리 필터를 초기화해 보세요.</p>
      <button type="button" id="reset-filters" class="btn-ghost">필터 초기화</button>
    </div>
  </section>
</main>
{footer_html("")}
<script src="assets/app.js" defer></script>
</body>
</html>
"""


def build_post(
    post: dict, prev_post: dict | None, next_post: dict | None, category_link: str
) -> str:
    root = "../../"
    canonical = f"{BASE_URL}posts/{post['slug']}/"

    toc_html = ""
    if len(post["toc"]) >= 3:
        toc_rows = []
        for idx, (hid, label) in enumerate(post["toc"], 1):
            clean_label = re.sub(r"^\d+[.)]\s*", "", label)
            toc_rows.append(
                f'<li><a href="#{hid}"><span class="toc-num">{idx}</span>'
                f"<span>{esc(clean_label)}</span></a></li>"
            )
        items = "".join(toc_rows)
        toc_html = f"""      <nav class="toc" aria-label="목차">
        <p class="toc-title">목차</p>
        <ol>{items}</ol>
      </nav>
"""

    tags_html = ""
    if post["tags"]:
        tag_links = "".join(
            f'<a class="tag" href="{root}index.html?q={quote(t)}">#{esc(t)}</a>'
            for t in post["tags"]
        )
        tags_html = f'      <div class="tags" aria-label="태그">{tag_links}</div>\n'

    notice_html = ""
    if post["used_links"]:
        notice_html = (
            f'<p class="notice notice-top"><span aria-hidden="true">ⓘ</span><span>{esc(DISCLOSURE)}</span></p>\n'
        )

    def pager_cell(target: dict | None, label: str, cls: str) -> str:
        if not target:
            return '<span class="pager-empty" aria-hidden="true"></span>'
        arrow = "←" if cls == "pager-prev" else "→"
        if cls == "pager-prev":
            inner = f'<span class="pager-label">{arrow} {label}</span><span class="pager-title">{esc(target["title"])}</span>'
        else:
            inner = f'<span class="pager-label">{label} {arrow}</span><span class="pager-title">{esc(target["title"])}</span>'
        return f'<a class="{cls}" href="../{target["slug"]}/">{inner}</a>'

    pager_html = (
        '      <nav class="pager" aria-label="이전 글과 다음 글">\n'
        f'        {pager_cell(prev_post, "이전 글", "pager-prev")}\n'
        f'        {pager_cell(next_post, "다음 글", "pager-next")}\n'
        "      </nav>\n"
    )

    stat_bits = []
    if post["stats"]["sections"]:
        stat_bits.append(f'섹션 {post["stats"]["sections"]}개')
    if post["stats"]["tables"]:
        stat_bits.append(f'표 {post["stats"]["tables"]}개')
    if post["stats"]["tasks"]:
        stat_bits.append(f'체크 항목 {post["stats"]["tasks"]}개')
    stat_text = " · ".join(stat_bits)

    published = post.get("published") or date.today().isoformat()
    category_url = f"{BASE_URL}index.html?cat={quote(post['category'])}"
    article_node: dict = {
        "@type": "BlogPosting",
        "@id": canonical + "#article",
        "headline": post["title"],
        "description": post["description"],
        "inLanguage": "ko",
        "url": canonical,
        "mainEntityOfPage": {"@id": canonical},
        "keywords": ", ".join(post["tags"]),
        "articleSection": post["category"],
        "wordCount": post.get("char_count", 0),
        "timeRequired": f"PT{post['minutes']}M",
        "datePublished": iso_dt(published),
        "dateModified": iso_dt(published),
        "author": {"@type": "Organization", "name": SITE_NAME, "url": BASE_URL},
        "publisher": {"@id": BASE_URL + "#organization"},
        "isPartOf": {"@id": BASE_URL + "#website"},
    }
    if OG_IMAGE_PATH.exists():
        article_node["image"] = {
            "@type": "ImageObject",
            "url": OG_IMAGE_URL,
            "width": 1200,
            "height": 630,
        }
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            article_node,
            {
                "@type": "BreadcrumbList",
                "@id": canonical + "#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": SITE_NAME, "item": BASE_URL},
                    {"@type": "ListItem", "position": 2, "name": post["category"], "item": category_url},
                    {"@type": "ListItem", "position": 3, "name": post["title"], "item": canonical},
                ],
            },
            website_ld(),
            organization_ld(),
        ],
    }

    head = head_html(
        title=f'{post["title"]} | {SITE_NAME}',
        description=post["description"],
        canonical=canonical,
        root=root,
        og_type="article",
        keywords=post["tags"],
        jsonld=jsonld,
        article={
            "published": iso_dt(published),
            "modified": iso_dt(published),
            "section": post["category"],
            "tags": post["tags"],
        },
    )

    return f"""<!doctype html>
<html lang="ko">
{head}
<body id="top">
<div class="progress" aria-hidden="true"><span id="read-progress"></span></div>
{header_html(root)}
<main>
  <article class="post" data-slug="{post['slug']}" data-cat="{esc(post['category'])}">
    <div class="wrap post-wrap">
      <nav class="crumbs" aria-label="경로">
        <a href="{root}index.html">{SITE_NAME}</a><span aria-hidden="true">/</span><a href="{category_link}">{esc(post['category'])}</a>
      </nav>
      <header class="post-head">
        <div class="post-badges"><span class="badge-num">{post['order']:02d}</span><span class="badge-cat">{esc(post['category'])}</span></div>
        <h1>{esc(post['title'])}</h1>
        <p class="post-desc">{esc(post['description'])}</p>
        <div class="post-meta"><span>약 {post['minutes']}분 분량</span>{f'<span aria-hidden="true">·</span><span>{esc(stat_text)}</span>' if stat_text else ''}</div>
      </header>
{toc_html}      <div class="prose">
{notice_html}{post['body_html']}
      </div>
      <footer class="post-foot">
{tags_html}{pager_html}        <a class="back-link" href="{root}index.html">← 글 목록으로</a>
      </footer>
    </div>
  </article>
</main>
{footer_html(root)}
<script src="{root}assets/app.js" defer></script>
</body>
</html>
"""


def build_404(posts: list[dict]) -> str:
    root = "/-/"  # 어느 깊이의 잘못된 주소에서도 홈·스타일이 깨지지 않게 저장소 하위 경로로 고정
    head = head_html(
        title=f"페이지를 찾을 수 없습니다 | {SITE_NAME}",
        description="요청한 페이지를 찾을 수 없습니다.",
        canonical=BASE_URL,
        root=root,
        noindex=True,
    )
    return f"""<!doctype html>
<html lang="ko">
{head}
<body id="top">
{header_html(root)}
<main>
  <section class="wrap not-found">
    <p class="eyebrow"><span class="eyebrow-dot" aria-hidden="true"></span>404</p>
    <h1>페이지를 찾을 수 없습니다</h1>
    <p class="lede">주소가 바뀌었거나 삭제된 페이지입니다. 홈에서 전체 가이드를 확인해 보세요.</p>
    <a class="btn-primary" href="{root}index.html">집노트 홈으로</a>
  </section>
</main>
{footer_html(root)}
<script src="{root}assets/app.js" defer></script>
</body>
</html>
"""


def build_sitemap(posts: list[dict], lastmod: str) -> str:
    urls = [f"  <url>\n    <loc>{BASE_URL}</loc>\n    <lastmod>{lastmod}</lastmod>\n  </url>"]
    for p in posts:
        post_mod = p.get("published") or lastmod
        urls.append(
            f"  <url>\n    <loc>{BASE_URL}posts/{p['slug']}/</loc>\n    <lastmod>{post_mod}</lastmod>\n  </url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )


def build_feed(posts: list[dict], built_at: datetime) -> str:
    """RSS 2.0 피드. 최신 글 FEED_LIMIT(10)편을 최신순으로 담는다."""
    latest = sorted(
        posts, key=lambda p: (p.get("published") or "", p.get("order") or 0), reverse=True
    )[:FEED_LIMIT]
    items: list[str] = []
    for p in latest:
        link = f"{BASE_URL}posts/{p['slug']}/"
        cats = [p["category"]] + [t for t in p["tags"][:5]]
        cat_xml = "".join(f"\n      <category>{esc(c)}</category>" for c in cats)
        items.append(
            "    <item>\n"
            f"      <title>{esc(p['title'])}</title>\n"
            f"      <link>{esc(link)}</link>\n"
            f'      <guid isPermaLink="true">{esc(link)}</guid>\n'
            f"      <pubDate>{esc(rfc822(p.get('published') or built_at.date().isoformat()))}</pubDate>"
            f"{cat_xml}\n"
            f"      <description>{esc(p['description'])}</description>\n"
            "    </item>"
        )
    last_build = format_datetime(built_at.astimezone(KST))
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        f"    <title>{esc(SITE_NAME)} — {esc(SITE_TAGLINE)}</title>\n"
        f"    <link>{esc(BASE_URL)}</link>\n"
        f'    <atom:link href="{esc(FEED_URL)}" rel="self" type="application/rss+xml"/>\n'
        f"    <description>{esc(SITE_DESC)}</description>\n"
        "    <language>ko</language>\n"
        f"    <lastBuildDate>{esc(last_build)}</lastBuildDate>\n"
        "    <generator>집노트 build_site.py</generator>\n"
        + "\n".join(items)
        + "\n  </channel>\n</rss>\n"
    )


def load_published_dates() -> dict[str, str]:
    """기존 posts.json에 저장된 발행일을 재사용해 재빌드 시 날짜가 바뀌지 않게 한다."""
    path = ROOT / "posts.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    out: dict[str, str] = {}
    for p in data.get("posts", []):
        if isinstance(p, dict) and p.get("slug") and p.get("published"):
            out[str(p["slug"])] = str(p["published"])[:10]
    return out


# ---------------------------------------------------------------------------
# 메인
# ---------------------------------------------------------------------------


def main() -> int:
    if not CONTENT_DIR.is_dir():
        print(f"[오류] 글 폴더가 없습니다: {CONTENT_DIR}", file=sys.stderr)
        return 1

    affiliate: dict = {}
    if AFFILIATE_FILE.exists():
        try:
            affiliate = json.loads(AFFILIATE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"[경고] affiliate_links.json 을 읽지 못했습니다: {exc}", file=sys.stderr)
            affiliate = {}
    else:
        AFFILIATE_FILE.write_text("{}\n", encoding="utf-8")

    post_paths = sorted(CONTENT_DIR.glob("*.md"))
    if not post_paths:
        print(f"[오류] {CONTENT_DIR} 에 .md 글이 없습니다.", file=sys.stderr)
        return 1

    posts = [parse_post(p, affiliate) for p in post_paths]
    # 파일명 앞 번호 → order, 없으면 파일명 순서
    for i, p in enumerate(posts, 1):
        if not p["order"]:
            p["order"] = i
    posts.sort(key=lambda p: (p["order"], p["source"]))

    today = date.today().isoformat()
    prev_dates = load_published_dates()
    for p in posts:
        meta_day = p.pop("published_meta", "") or ""
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", meta_day):
            p["published"] = meta_day
        else:
            p["published"] = prev_dates.get(p["slug"], today)

    slugs = [p["slug"] for p in posts]
    if len(set(slugs)) != len(slugs):
        print(f"[오류] URL 슬러그가 겹칩니다: {slugs}", file=sys.stderr)
        return 1

    categories: list[str] = []
    for p in posts:
        if p["category"] not in categories:
            categories.append(p["category"])

    # 출력 폴더 정리
    out_posts = ROOT / "posts"
    if out_posts.exists():
        shutil.rmtree(out_posts)
    out_posts.mkdir(parents=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    # assets 복사
    for name in ("style.css", "app.js"):
        src = TEMPLATE_DIR / name
        if not src.exists():
            print(f"[오류] 템플릿 파일이 없습니다: {src}", file=sys.stderr)
            return 1
        shutil.copyfile(src, ASSETS_DIR / name)
    (ASSETS_DIR / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")

    # 홈
    (ROOT / "index.html").write_text(build_index(posts, categories), encoding="utf-8")

    # 글 페이지
    for idx, p in enumerate(posts):
        prev_post = posts[idx - 1] if idx > 0 else None
        next_post = posts[idx + 1] if idx + 1 < len(posts) else None
        category_link = f"{'../../'}index.html?cat={quote(p['category'])}"
        page = build_post(p, prev_post, next_post, category_link)
        target_dir = out_posts / p["slug"]
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / "index.html").write_text(page, encoding="utf-8")

    today = date.today().isoformat()
    (ROOT / "404.html").write_text(build_404(posts), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(build_sitemap(posts, today), encoding="utf-8")
    built_at = datetime.now(KST)
    (ROOT / "feed.xml").write_text(build_feed(posts, built_at), encoding="utf-8")
    (ROOT / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\nSitemap: " + BASE_URL + "sitemap.xml\n", encoding="utf-8"
    )
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")

    posts_json = {
        "site": SITE_NAME,
        "tagline": SITE_TAGLINE,
        "baseUrl": BASE_URL,
        "feedUrl": FEED_URL,
        "generated": today,
        "count": len(posts),
        "categories": [{"name": c, "count": sum(1 for p in posts if p["category"] == c)} for c in categories],
        "posts": [
            {
                "order": p["order"],
                "slug": p["slug"],
                "title": p["title"],
                "description": p["description"],
                "category": p["category"],
                "tags": p["tags"],
                "minutes": p["minutes"],
                "published": p["published"],
                "url": f"{BASE_URL}posts/{p['slug']}/",
                "affiliate": bool(p["used_links"]),
            }
            for p in posts
        ],
    }
    (ROOT / "posts.json").write_text(
        json.dumps(posts_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # 요약
    print(f"[집노트] 글 {len(posts)}편 빌드 완료 → {ROOT} (feed.xml {min(len(posts), FEED_LIMIT)}편 포함)")
    for p in posts:
        flags = []
        if p["used_links"]:
            flags.append(f"제휴링크 {len(p['used_links'])}")
        print(
            f"  {p['order']:02d} {p['slug']} | {p['category']} | 표 {p['stats']['tables']} "
            f"체크 {p['stats']['tasks']} 섹션 {p['stats']['sections']} | {p['minutes']}분"
            + (f" | {', '.join(flags)}" if flags else "")
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
