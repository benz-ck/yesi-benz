#!/usr/bin/env python3
"""벤츠 상담 사이트 복제 — 원본(benz-ck.github.io) + 그 사람 정보.json → 그 사람 사이트.

표준 라이브러리만 쓴다(깃허브 액션에서도 그대로 돈다).

  python3 build.py --master <원본 사이트 폴더> --me <정보.json> --files <사진 폴더> --out <결과 폴더>

원본의 개인 정보(이름·전화·카톡·전시장·블로그·유튜브·리뷰…)를 그 사람 것으로 바꾸고,
바꾸지 못한 원본 개인 정보가 결과에 한 글자라도 남으면 실패(종료 코드 1)한다.
실패하면 아무것도 올라가지 않는다 — 원본 사이트에 새 개인 문구가 생겼다는 뜻이니
이 파일의 바꾸기 규칙을 보강하면 된다.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

# ── 원본 사이트(benz-ck.github.io)의 개인 정보 ───────────────────────────────
M = {
    "name": "홍창기", "title": "차장", "name_en": "Hong Chang Ki",
    "dealer": "한성자동차", "dealer_en": "Hansung Motor",
    "showroom": "인천전시장", "showroom_en": "Incheon",
    "address": "인천광역시 남동구 인주대로 651",
    "tel": "01031130328", "tel_txt": "010-3113-0328",
    "kakao": "https://open.kakao.com/o/s35suoRh", "kakao_id": "hck0328",
    "brand": "별주행 벤츠", "brand_mark": "별주행<i>벤츠</i>", "brand_a": "별주행",
    "site": "https://benz-ck.github.io/",
    "naver_verify": "cd3e95f1aee783078894ffd189e816827ba3cdc7",
}
# 소셜 — 원본 주소들 → 정보.json 칸
SOCIAL = {
    "youtube": ["https://www.youtube.com/@별주행벤츠",
                "https://www.youtube.com/@%EB%B3%84%EC%A3%BC%ED%96%89%EB%B2%A4%EC%B8%A0",
                "https://www.youtube.com/channel/UC8a-0rSyQFr0cpOZ9tIpy5A"],
    "instagram": ["https://www.instagram.com/getbenzck/"],
    "naver_blog": ["https://blog.naver.com/benz-ck"],
    "google_blog": ["https://hoohoopro.blogspot.com/", "https://hoohoopro.blogspot.com"],
    "place": ["https://m.place.naver.com/place/11641231/review/visitor"],
}

# 결과에 남으면 안 되는 원본 흔적(항상)
LEAK_ALWAYS = [
    "홍창기", "Hong Chang Ki", "HONG CHANG KI", "3113-0328", "31130328", "s35suoRh", "hck0328",
    "getbenzck", "hoohoopro", "후후프로", "별주행", "%EB%B3%84%EC%A3%BC%ED%96%89",
    "UC8a-0rSyQFr0cpOZ9tIpy5A", "blog.naver.com/benz-ck", "11641231", "1083906",
    M["naver_verify"], "GLC 300 4MATIC 쿠페 출고", "benz-ck",
]
# 딜러사·전시장이 다를 때만 검사
LEAK_DEALER = ["한성자동차", "Hansung", "HANSUNG"]
LEAK_SHOWROOM = ["인천전시장", "Incheon", "INCHEON", "인주대로", "남동구", "인천"]
LEAK_SHOWROOM_SKIP = {"assets/mou-data.js"}  # 회사 이름 「SK 인천석유화학」

COPY_TOP = {"robots.txt", "sitemap.xml", ".nojekyll"}
SKIP_IMAGES = {"images/profile.jpg", "images/og.jpg", "images/icon.png", "images/apple-touch-icon.png"}
SKIP_IMAGE_DIRS = ("images/blog/", "images/_")  # 구글 블로그 본문 사진 · 옛 사진
OWN_IMAGES = ["profile.jpg", "og.jpg", "icon.png", "apple-touch-icon.png"]
TEXT_EXT = {".html", ".js", ".css", ".xml", ".txt", ".json", ".svg"}

BAD_CHARS = re.compile(r"[<>\"'\\`]")


class BuildError(Exception):
    pass


# ── 정보.json 읽기 ─────────────────────────────────────────────────────────
KEYS = {  # 정보.json 칸 → 안에서 쓰는 이름
    "이름": "name", "직함": "title", "영문이름": "name_en",
    "딜러사": "dealer", "딜러사_영문": "dealer_en", "전시장": "showroom", "전시장_영문": "showroom_en",
    "주소": "address", "전화": "tel_txt", "카카오톡_오픈채팅": "kakao", "카카오톡_아이디": "kakao_id",
    "사이트이름": "brand", "경력년수": "years", "누적출고": "sold", "소개글": "about",
    "유튜브": "youtube", "유튜브_이름": "youtube_name", "인스타그램": "instagram",
    "네이버블로그": "naver_blog", "구글블로그": "google_blog", "구글블로그_이름": "google_blog_name",
    "네이버플레이스ID": "place_id", "네이버_사이트인증": "naver_verify",
    "깃허브": "github", "사이트주소": "site", "아이콘글자": "icon_text",
}
REQUIRED = ["name", "title", "dealer", "showroom", "address", "tel_txt", "kakao", "github"]


def site_url_from_github(repo):
    owner, _, name = repo.partition("/")
    if not owner or not name:
        raise BuildError(f"「깃허브」는 '아이디/저장소' 꼴이어야 합니다: {repo!r}")
    if name.lower() == f"{owner.lower()}.github.io":
        return f"https://{name.lower()}/"
    return f"https://{owner.lower()}.github.io/{name}/"


def load_me(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    me = {}
    for k, v in raw.items():
        if k.startswith("_"):
            continue
        if k not in KEYS:
            raise BuildError(f"정보.json 에 모르는 칸이 있습니다: {k!r}")
        me[KEYS[k]] = v.strip() if isinstance(v, str) else v
    miss = [k for k, v in KEYS.items() if v in REQUIRED and not me.get(v)]
    if miss:
        raise BuildError("정보.json 에서 꼭 채울 칸이 비어 있습니다: " + ", ".join(miss))
    for k, v in me.items():
        if isinstance(v, str) and BAD_CHARS.search(v):
            raise BuildError(f"「{k}」 칸에 쓸 수 없는 글자(< > \" ' \\ `)가 있습니다: {v!r}")
    for k in ("kakao", "youtube", "instagram", "naver_blog", "google_blog", "site"):
        v = me.get(k)
        if v and (not v.startswith("https://") or " " in v):
            raise BuildError(f"「{k}」 주소는 https:// 로 시작하고 빈칸이 없어야 합니다: {v!r}")
    if me.get("place_id") and not re.fullmatch(r"\d{4,12}", str(me["place_id"])):
        raise BuildError("「네이버플레이스ID」는 숫자만 넣습니다(m.place.naver.com/place/숫자)")
    for k in ("years", "sold"):
        if me.get(k) not in (None, "") and not re.fullmatch(r"\d{1,5}", str(me[k])):
            raise BuildError(f"「{'경력년수' if k == 'years' else '누적출고'}」는 숫자만 넣습니다")

    digits = re.sub(r"\D", "", me["tel_txt"])
    if not re.fullmatch(r"0\d{8,10}", digits):
        raise BuildError(f"전화번호가 이상합니다: {me['tel_txt']!r}")
    me["tel"] = digits
    me.setdefault("name_en", "")
    me.setdefault("dealer_en", "")
    me.setdefault("showroom_en", "")
    me["site"] = me.get("site") or site_url_from_github(me["github"])
    if not me["site"].endswith("/"):
        me["site"] += "/"
    brand = me.get("brand") or f"{me['name']} 벤츠"
    me["brand"] = brand
    w = brand.split()
    me["brand_mark"] = (" ".join(w[:-1]) + f"<i>{w[-1]}</i>") if len(w) > 1 else f"{brand}<i></i>"
    me["brand_a"] = w[0]
    me["who"] = f"{me['name']} {me['title']}"
    me["dealer_show"] = f"{me['dealer']} {me['showroom']}"
    en = f"{me['dealer_en']} {me['showroom_en']}".strip()
    me["en_full"] = en or "Official Dealer"
    me["youtube_name"] = me.get("youtube_name") or brand
    ig = me.get("instagram") or ""
    mm = re.search(r"instagram\.com/([A-Za-z0-9._]+)", ig)
    me["instagram_handle"] = "@" + mm.group(1) if mm else "Instagram"
    me["google_blog_name"] = me.get("google_blog_name") or f"{me['who']} 구글 블로그"
    if me.get("place_id"):
        me["place"] = f"https://m.place.naver.com/place/{me['place_id']}/review/visitor"
    me["same_dealer"] = me["dealer"] == M["dealer"]
    me["same_showroom"] = me["same_dealer"] and me["showroom"] == M["showroom"]
    return me


# ── 작은 도구 ──────────────────────────────────────────────────────────────
def must(text, old, new, where, count=None):
    """old 가 반드시 있어야 한다(원본이 바뀌면 조용히 넘어가지 않고 멈춘다)."""
    n = text.count(old)
    if n == 0:
        raise BuildError(f"[{where}] 바꿀 자리를 못 찾음: {old[:80]!r}")
    if count is not None and n != count:
        raise BuildError(f"[{where}] {old[:60]!r} 가 {n}번 있음(예상 {count}번)")
    return text.replace(old, new)


def must_re(text, pat, repl, where, flags=re.S):
    new, n = re.subn(pat, repl, text, flags=flags)
    if n == 0:
        raise BuildError(f"[{where}] 바꿀 자리를 못 찾음: /{pat[:80]}/")
    return new


def social_value(me, key):
    return me.get(key) or ""


# ── 페이지별 구조 손질 ─────────────────────────────────────────────────────
def patch_anchors(html, me, where):
    """원본 소셜 주소로 가는 <a>…</a> — 그 사람 주소가 있으면 바꾸고, 없으면 통째로 뺀다."""
    for key, urls in SOCIAL.items():
        new = social_value(me, key)
        for u in sorted(urls, key=len, reverse=True):
            pat = r'[ \t]*<a\b[^>]*\bhref="' + re.escape(u) + r'"[^>]*>.*?</a>[ \t]*\n?'
            if new:
                html = html.replace(f'href="{u}"', f'href="{new}"')
            else:
                html = re.sub(pat, "", html, flags=re.S)
    return html


def patch_head(html, me, where):
    html = re.sub(r"<!--.*?-->\n?", "", html, flags=re.S)  # 개발 메모 주석은 내보내지 않는다
    tag = f'<meta name="naver-site-verification" content="{M["naver_verify"]}" />'
    if tag in html:
        html = html.replace(tag, f'<meta name="naver-site-verification" content="{me["naver_verify"]}" />'
                            if me.get("naver_verify") else "")
    html = re.sub(r'<meta property="og:image:alt" content="[^"]*">',
                  f'<meta property="og:image:alt" content="{me["brand"]} · {me["who"]} 메르세데스-벤츠 상담">', html)
    return html


def json_ld(me):
    same = [me[k] for k in ("naver_blog", "youtube", "instagram", "google_blog") if me.get(k)]
    d = {
        "@context": "https://schema.org", "@type": "Person",
        "name": me["brand"] if me["name"] in me["brand"] else f"{me['brand']} {me['name']}", "url": me["site"],
        "jobTitle": f"메르세데스-벤츠 공식딜러 {me['dealer_show']} {me['title']}",
        "worksFor": {"@type": "Organization", "name": me["dealer_show"]},
    }
    if same:
        d["sameAs"] = same
    return '<script type="application/ld+json">\n' + json.dumps(d, ensure_ascii=False, indent=1) + "\n</script>"


def about_html(me):
    yrs, sold = me.get("years"), me.get("sold")
    tiles = []
    tiles.append(f'<div class="stat"><p class="stat__v">{yrs}<i>년</i></p><p class="stat__k">수입차 세일즈 경력</p></div>'
                 if yrs else '<div class="stat"><p class="stat__v">공식<i>딜러</i></p><p class="stat__k">메르세데스-벤츠</p></div>')
    tiles.append(f'<div class="stat"><p class="stat__v">{sold}<i>대+</i></p><p class="stat__k">누적 판매</p></div>'
                 if sold else '<div class="stat"><p class="stat__v">전국<i>출고</i></p><p class="stat__k">탁송 가능</p></div>')
    tiles.append('<div class="stat"><p class="stat__v">1:1</p><p class="stat__k">맞춤 전문 컨설팅</p></div>')
    tiles.append('<div class="stat"><p class="stat__v">After<i>Care</i></p><p class="stat__k">출고 이후 관리</p></div>')
    text = me.get("about") or ("벤츠 구매에서 진짜 차이가 나는 건 계약서에 서명한 다음입니다. "
                               "차량 선택부터 계약·출고, 정기점검까지 한 사람이 계속 맡습니다.")
    return (f'<section class="about" aria-label="{me["who"]} 소개">\n'
            '    <div class="wrap about__in">\n      <div>\n'
            '        <h2>출고보다 <em>출고 후.</em></h2>\n'
            f'        <p>{text}</p>\n      </div>\n      <div class="stats">\n        '
            + "\n        ".join(tiles) + "\n      </div>\n    </div>\n  </section>")


def patch_index(html, me):
    w = "index.html"
    html = must_re(html, r'<script type="application/ld\+json">.*?</script>', lambda _: json_ld(me), w)
    html = must_re(html, r'<section class="about"[^>]*>.*?</section>', lambda _: about_html(me), w)
    desc = me["dealer_show"]
    if me.get("years"):
        desc += f" · 수입차 {me['years']}년"
    if me.get("sold"):
        desc += f" · {me['sold']}대+ 출고"
    html = must_re(html, r'<p class="pcard__d">[^<]*</p>', f'<p class="pcard__d">{desc}</p>', w)
    # 후기 — 원본 전시장 손님 후기 문구(3칸)는 다른 사람 사이트에 싣지 않는다
    html = must_re(html, r'\s*<div class="quotes">.*?</div>\s*</div>', "", w)  # .quotes 안 .quote 3개 + 닫기
    if not me.get("place"):
        html = must_re(html, r'\s*<div class="sec__head">\s*<p class="sec__eyebrow">Customer Reviews</p>.*?</div>', "", w)
        html = must_re(html, r'\s*<div class="reviews__more">.*?</div>', "", w)
        html = must(html, 'data-toc="고객 후기 · 채널"', 'data-toc="채널"', w)
    # 채널 칸이 다 비면 칸째로
    if not any(me.get(k) for k in ("youtube", "instagram", "naver_blog", "google_blog")):
        html = must_re(html, r'\s*<div class="channels[^"]*">.*?</div>', "", w)
        if not me.get("place"):
            html = must_re(html, r'\s*<section class="sec" id="reviews".*?</section>', "", w)
    # 채널 칸 제목
    html = html.replace('<h3 class="panel__t">@getbenzck</h3>', f'<h3 class="panel__t">{me["instagram_handle"]}</h3>')
    html = html.replace('<h3 class="panel__t">후후프로</h3>', f'<h3 class="panel__t">{me["google_blog_name"]}</h3>')
    html = html.replace('<h3 class="panel__t">별주행 벤츠</h3>', f'<h3 class="panel__t">{me["youtube_name"]}</h3>')
    html = html.replace('<span class="ncard__k">YOUTUBE</span><span class="ncard__t" style="display:block">별주행 벤츠<br>',
                        f'<span class="ncard__k">YOUTUBE</span><span class="ncard__t" style="display:block">{me["youtube_name"]}<br>')
    # 카카오톡 아이디 줄
    row = f'<div class="dl__row"><span class="dl__k">카카오톡 ID</span><span class="dl__v">{M["kakao_id"]}</span></div>'
    html = must(html, row, row.replace(M["kakao_id"], me["kakao_id"]) if me.get("kakao_id") else "", w)
    # 위치 · 영문 표기
    html = must(html, "Hansung Motor Incheon", me["en_full"], w)
    html = must(html, "MERCEDES-BENZ HANSUNG MOTOR INCHEON", "MERCEDES-BENZ " + me["en_full"].upper(), w)
    if not me["same_showroom"]:
        html = must(html, "인천이 아니어도 계약부터", "멀리 계셔도 계약부터", w)
    return html


def patch_app(js, me):
    w = "assets/app.js"
    js = must(js, f'var YT = "{SOCIAL["youtube"][0]}";', f'var YT = "{me.get("youtube", "")}";', w)
    out = []
    for line in js.split("\n"):
        if "' + YT + '" in line and not me.get("youtube"):
            continue  # 상단 구독 단추 · 바닥 YouTube 링크
        hit = None
        for key, urls in SOCIAL.items():
            if key == "youtube":
                continue
            for u in urls:
                if f'href="{u}"' in line:
                    hit = (key, u)
        if hit:
            key, u = hit
            if not me.get(key):
                continue
            line = line.replace(f'href="{u}"', f'href="{me[key]}"')
        out.append(line)
    js = "\n".join(out)
    js = must(js, f"카카오톡 ID {M['kakao_id']}<br>", f"카카오톡 ID {me['kakao_id']}<br>" if me.get("kakao_id") else "", w)
    js = must(js, "<br>유튜브 · 별주행 벤츠", f"<br>유튜브 · {me['youtube_name']}" if me.get("youtube") else "", w)
    en = me["name_en"]
    js = must(js, "<span>| Hong Chang Ki</span>", f"<span>| {en}</span>" if en else "", w)
    return js


def patch_data(js, me):
    w = "assets/data.js"
    if not me["same_showroom"]:
        js = must_re(js, r'note:"인천전시장 · ', 'note:"', w)  # 사진은 원본 전시장에서 찍은 것 — 다른 전시장 이름을 붙이지 않는다
        js = must_re(js, r'var SHOTS_NOTE = "[^"]*";', 'var SHOTS_NOTE = "메르세데스-벤츠 전시차";', w)
    return js


# ── 공통 바꾸기(긴 것부터) ────────────────────────────────────────────────
def generic_pairs(me):
    p = [
        (M["site"], me["site"]),
        (M["kakao"], me["kakao"]),
        (M["tel"], me["tel"]),
        (M["tel_txt"], me["tel_txt"]),
        (f"{M['brand']} {M['name']}", me["brand"] if me["name"] in me["brand"] else f"{me['brand']} {me['name']}"),
        (f"{M['name']}<small>{M['title']}</small>", f"{me['name']}<small>{me['title']}</small>"),
        (f"<b>{M['showroom']} {M['name']} {M['title']}</b>", f"<b>{me['showroom']} {me['who']}</b>"),
        (f"{M['name']} {M['title']}", me["who"]),
        (f"세일즈 컨설턴트 {M['name']}의", f"세일즈 컨설턴트 {me['name']}의"),
        (M["name"], me["name"]),
        (M["address"], me["address"]),
        (f"{M['dealer']} {M['showroom']}", me["dealer_show"]),
        (f"<b>{M['showroom']}", f"<b>{me['showroom']}"),
        (M["brand_mark"], me["brand_mark"]),
        (M["brand"], me["brand"]),
        (M["brand_a"], me["brand_a"]),
    ]
    if not me["same_showroom"]:
        p += [(f"<em>{M['showroom']}</em>", f"<em>{me['showroom']}</em>"), (M["showroom"], me["showroom"])]
    if not me["same_dealer"]:
        p += [(M["dealer"], me["dealer"])]
    return p


def transform(rel, text, me):
    if rel.endswith(".html"):
        text = patch_head(text, me, rel)
        if rel == "index.html":
            text = patch_index(text, me)
        text = patch_anchors(text, me, rel)
    elif rel == "assets/app.js":
        text = patch_app(text, me)
    elif rel == "assets/data.js":
        text = patch_data(text, me)
    for a, b in generic_pairs(me):
        text = text.replace(a, b)
    return text


def leak_terms(me):
    terms = list(LEAK_ALWAYS)
    if not me["same_dealer"]:
        terms += LEAK_DEALER
    if not me["same_showroom"]:
        terms += LEAK_SHOWROOM
    # 그 사람 정보에 원래 들어 있는 낱말은 검사에서 뺀다(예: 같은 회사, 주소에 '인천').
    # 깃허브·사이트 주소는 빼지 않는다 — benz-ck 계정 아래 주소여도 「benz-ck」 검사는 살린다
    # (그 사람 사이트 주소 자체는 leak_scan 이 먼저 지우고 본다).
    mine = " ".join(str(v) for k, v in me.items() if k not in ("github", "site") and isinstance(v, (str, int)))
    return [t for t in terms if t not in mine]


def leak_scan(text, me, rel=""):
    """원본 개인 정보 흔적 목록(없으면 빈 목록)."""
    clean = text.replace(me["site"], "").replace(me["site"].rstrip("/"), "")
    found = []
    if M["tel"] in re.sub(r"\D", "", clean):  # 010 3113 0328 · 010.3113.0328 같은 다른 표기
        found.append(("원본 전화번호(다른 표기)", ""))
    for t in leak_terms(me):
        if t in LEAK_SHOWROOM and rel in LEAK_SHOWROOM_SKIP:
            continue
        i = clean.find(t)
        if i >= 0:
            found.append((t, clean[max(0, i - 50): i + len(t) + 30].replace("\n", " ")))
    return found


# ── 빌드 ──────────────────────────────────────────────────────────────────
def collect(master):
    for p in sorted(master.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(master).as_posix()
        top = rel.split("/")[0]
        if "/" not in rel:
            if rel.endswith(".html") or rel in COPY_TOP:
                yield rel, p
            continue
        if top == "assets":
            yield rel, p
        elif top == "images":
            if rel in SKIP_IMAGES or rel.startswith(SKIP_IMAGE_DIRS) or p.name.startswith("."):
                continue
            yield rel, p


def build(master, me, files, out):
    master, files, out = Path(master), Path(files), Path(out)
    if not (master / "index.html").exists() or not (master / "assets" / "app.js").exists():
        raise BuildError(f"원본 사이트 폴더가 아닙니다: {master}")
    for name in OWN_IMAGES:
        if not (files / "images" / name).exists():
            raise BuildError(f"그 사람 사진이 없습니다: {files / 'images' / name}")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    leaks, n = [], 0
    for rel, src in collect(master):
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() in TEXT_EXT:
            text = transform(rel, src.read_text(encoding="utf-8"), me)
            dst.write_text(text, encoding="utf-8")
            leaks += [(rel, t, ctx) for t, ctx in leak_scan(text, me, rel)]
        else:
            shutil.copyfile(src, dst)
        n += 1
    for name in OWN_IMAGES:
        shutil.copyfile(files / "images" / name, out / "images" / name)
    if leaks:
        lines = [f"  {rel}: 「{t}」 … {ctx}" for rel, t, ctx in leaks[:40]]
        raise BuildError("원본 개인 정보가 남아 있어 멈춥니다(아무것도 올리지 않음):\n" + "\n".join(lines))
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--master", required=True)
    ap.add_argument("--me", required=True)
    ap.add_argument("--files", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    try:
        me = load_me(a.me)
        n = build(a.master, me, a.files, a.out)
    except BuildError as e:
        print(f"실패: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"완료: 파일 {n}개 → {a.out} ({me['site']})")


if __name__ == "__main__":
    main()
