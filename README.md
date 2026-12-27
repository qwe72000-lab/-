# 집노트 — 신혼·입주·가전 실전 가이드

정적 HTML 블로그입니다. 빌드 도구 없이 `build_site.py`(파이썬 표준 라이브러리만 사용) 하나로 글을 HTML로 만들고, GitHub Pages에서 그대로 서빙합니다.

- 라이브 주소: https://qwe72000-lab.github.io/-/
- 저장소: https://github.com/qwe72000-lab/-

## 폴더 구조

```
.
├── build_site.py          # 정적 사이트 빌더 (python3 build_site.py)
├── content/posts/         # 글 원본(.md) — 여기에 글을 추가한다 (공개 저장소에는 올리지 않음, .gitignore)
├── templates/
│   ├── style.css          # 디자인 원본 (빌드 시 assets/로 복사)
│   └── app.js             # 검색·필터·테마·체크리스트 스크립트 원본
├── affiliate_links.json   # 제휴 링크 표 (기본은 {})
├── index.html             # 빌드 산출물: 홈
├── posts/<slug>/index.html# 빌드 산출물: 글 페이지
├── assets/                # 빌드 산출물: style.css, app.js, favicon.svg (+ og-image.png, logo-512.png)
├── posts.json             # 빌드 산출물: 글 목록 데이터(발행일 포함)
├── sitemap.xml            # 빌드 산출물
├── feed.xml               # 빌드 산출물: RSS 2.0 (최신 글 10편)
├── robots.txt             # 빌드 산출물
├── 404.html               # 빌드 산출물(noindex)
└── .nojekyll              # GitHub Pages Jekyll 비활성화
```

## 빌드

```bash
python3 build_site.py
```

- `content/posts/*.md` 를 번호 순으로 읽어 루트에 정적 HTML을 다시 씁니다.
- 모든 페이지에 canonical · Open Graph · Twitter Card · JSON-LD(WebSite/Organization/ItemList, 글은 BlogPosting + BreadcrumbList) · RSS `alternate` 링크가 들어갑니다.
- `feed.xml` 은 최신 글 10편을 담는 RSS 2.0 피드입니다. 발행일은 첫 빌드 때 정해져 `posts.json`에 저장되고, 재빌드해도 그 날짜를 그대로 씁니다(글 원본에 `- **발행일**: YYYY-MM-DD` 를 넣으면 그 날짜를 씁니다).
- 글 머리 메타(첫 줄 `# 제목`, `- **카테고리**: …`, `- **URL 슬러그**: \`…\``, `- **메타설명**: …`, `- **추천 태그**: …`)와 `<!-- ↓↓↓ 본문 시작 -->` ~ `<!-- ↑↑↑ 본문 끝 -->` 사이 본문을 사용합니다.
- 빌드 중 자동 정리되는 것
  - `[여기에 직접 찍은 사진 삽입 …]` 줄 제거
  - `[내_쿠팡파트너스_링크]` 자리표시자 제거(링크가 연결되면 `상품 보기` 링크로 치환)
  - 표의 `쿠팡 자리` 열 제거
  - 제휴 링크가 없는 글의 쿠팡 파트너스 고지 문구 제거(링크가 실제로 연결된 글에만 표시)

## 새 글 1편 추가하기

1. `content/posts/` 에 `11_제목.md` 를 추가합니다. (기존 글과 같은 머리말 형식, `URL 슬러그`는 영문 소문자·하이픈)
   - `content/` 는 `.gitignore` 대상이라 원본 `.md` 는 저장소에 올라가지 않고, 로컬에만 남습니다. 글 안의 `[내_쿠팡파트너스_링크]`, 사진 자리 안내 같은 티스토리용 자리표시자는 빌드할 때 산출 HTML에서 빠집니다.
2. 빌드하고 산출물만 커밋·푸시합니다.

```bash
python3 build_site.py
git add -A
git commit -m "글 추가: 11 제목"
git push origin main
```

푸시 후 1~2분 안에 GitHub Pages에 반영됩니다.

## 제휴 링크 넣기

`affiliate_links.json` 에 글 슬러그 → 상품 이름 → 링크 순으로 적고 다시 빌드합니다. 링크가 연결된 글에는 하단에 대가성 고지 문구가 자동으로 붙습니다.

```json
{
  "newlywed-mattress-guide": {
    "매트리스 방수커버": "https://link.coupang.com/a/예시",
    "토퍼(패드)": "https://link.coupang.com/a/예시",
    "베개": "https://link.coupang.com/a/예시"
  }
}
```

## 배포 (GitHub Pages)

빌드 산출물이 저장소 루트에 그대로 들어 있으므로 `main` 브랜치에 푸시하면 GitHub Pages(Deploy from a branch: `main` / `/`)가 즉시 서빙합니다.

```bash
# 최초 1회: 빈 공개 저장소 qwe72000-lab/- 에 푸시 (원격은 이미 origin으로 연결됨)
git push -u origin main
gh api repos/qwe72000-lab/-/pages -X POST \
  -f build_type=legacy -f 'source[branch]=main' -f 'source[path]=/'

# 이후 새 글 추가 시
python3 build_site.py && git add -A && git commit -m "글 추가" && git push
```

## 로컬 미리보기

```bash
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000 열기
```
