"""번역문 속 국명을 현재 국명으로 바꾼다.

번역문(data/wiki_ko/*.json)에는 번역 당시 쓴 국명 목록 names = {학명: [국명, ...]} 이 함께 들어 있다.
사이트를 만들 때 그 목록과 현재 국명(시트)을 견주어, 달라진 이름만 본문·주석에서 바꾼다.
그래서 시트의 국명만 고치면 번역을 다시 하지 않아도 모든 문서에 반영된다.

- 뒤따르는 조사는 새 이름의 받침에 맞춘다(재갈매기는 → 큰갈매기는, 유럽벌매를 → 벌매사촌을).
- 다른 낱말의 일부('쇠재갈매기'의 '재갈매기', '재갈매기속')는 건드리지 않는다.
- 국명이 없어지면 영명, 그것도 없으면 학명으로 적는다.
- data/name_aliases.json {학명: [번역문에 쓰인 다른 표기]}: 지침과 다르게 쓴 표기를 함께 바꾸게 한다.
"""
import re
import unicodedata

# (받침 있을 때, 받침 없을 때). 긴 것부터 찾는다
PAIRS = [("이지만", "지만"), ("으로서", "로서"), ("으로써", "로써"), ("으로는", "로는"), ("으로도", "로도"), ("이었다", "였다"), ("이라고", "라고"), ("이라는", "라는"), ("이라", "라"), ("이다", "다"), ("이며", "며"), ("이고", "고"), ("이나", "나"),
         ("으로", "로"), ("은", "는"), ("이", "가"), ("을", "를"), ("과", "와")]
ROWS = {x: p for p in PAIRS for x in p}
JOSA = sorted(set(ROWS) | {"의", "에", "도", "만", "에서", "에게", "보다", "처럼", "까지", "부터", "류", "들"}, key=len, reverse=True)
PLAIN_END = set("aeiouyrwAEIOUYRW")


def batchim(word):
    """마지막 글자 받침: None 없음, 8 ㄹ, 그 밖의 숫자 받침. 로마자는 끝 글자로 어림한다."""
    ch = re.sub(r"[*\s)]+$", "", word)[-1:]
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28 or None
    if ch in PLAIN_END:
        return None
    return 8 if ch in "lL" else 1


def fit(josa, new):
    """조사를 새 이름의 받침에 맞춘다."""
    pair = ROWS.get(josa)
    if not pair:
        return josa
    b = batchim(new)
    if pair[0].startswith("으로"):
        return pair[1] if b in (None, 8) else pair[0]
    return pair[1] if b is None else pair[0]


def pattern(olds):
    """옛 이름 + (병기 괄호) + 조사. 괄호 뒤 조사도 새 이름에 맞춘다."""
    words = "|".join(map(re.escape, sorted(olds, key=len, reverse=True)))
    return re.compile(rf"(?<![가-힣])({words})(\([^()]*\))?({'|'.join(JOSA)})?(?![가-힣])")


def plan(snapshot, current, aliases=None):
    """바꿀 짝 {옛 이름: 새 이름}과 건너뛴 (학명, 이름).
    current(학명) → (현재 국명 또는 None, 표시할 이름). 목록에서 사라진 학명이면 None.
    같은 문서의 다른 분류군이 지금 쓰는 이름으로 바뀐 옛 이름은 어느 쪽인지 가릴 수 없어 건너뛴다."""
    now = {sci: current(sci) for sci in set(snapshot) | set(aliases or {})}
    taken = {v[0]: sci for sci, v in now.items() if v and v[0] and sci in snapshot}
    wanted, skipped = {}, []
    for sci, cur in now.items():
        if not cur:
            continue
        for old in list(snapshot.get(sci, [])) + list((aliases or {}).get(sci, [])):
            if not old or old == cur[1]:
                continue
            if taken.get(old, sci) != sci:
                skipped.append((sci, old))
            else:
                wanted[old] = cur[1]
    return wanted, skipped


def apply(text, wanted):
    """text 의 옛 이름을 바꾼다. wanted 가 비어 있으면 그대로."""
    if not wanted:
        return text

    def sub(m):
        new = wanted[m.group(1)]
        return new + (m.group(2) or "") + (fit(m.group(3), new) if m.group(3) else "")
    out = pattern(wanted).sub(sub, text)
    # '영명(영명, *학명*)', '양벌매(양벌매, 영명, *학명*)'처럼 겹친 병기를 줄인다
    for new in set(wanted.values()):
        lead = "(?<![가-힣])" if re.search("[가-힣]", new) else "(?i)"
        out = re.sub(rf"{lead}({re.escape(new)})\(\1, ", r"\1(", out)
        out = re.sub(rf"{lead}({re.escape(new)})\(\1\)", r"\1", out)
    return out


# 번역 시점에 국명이 없었던 종. 학명과 영명이 함께 적힌 자리에서만 종을 식별한다.
BINOMIAL = re.compile(r"\*([A-Z](?:[a-z]+|\.) [a-z-]+)\*")
PAREN = re.compile(r"\(([^()*]+)\)")
PARTICLE = re.compile(r"(?:" + "|".join(JOSA) + r")(?![가-힣])")


def unaccented(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


class SpeciesMentions:
    def __init__(self, species):
        self.by_sci = {}
        self.short = {}
        for t in species:
            sci = t["sci"]
            self.by_sci[sci] = t
            genus, _, epithet = sci.partition(" ")
            self.short.setdefault(genus[0] + ". " + epithet, []).append(t)

    def apply(self, text, subject, title, lead=False):
        # 첫머리 '*이 종*(… *다른 학명* …)는': 괄호 안에 학명이 있어 아래 식별이 건너뛰는 꼴
        t = self.by_sci.get(subject)
        head = f"*{subject}*("
        if lead and t and t.get("name") and text.startswith(head) and ")" in text:
            close = text.index(")")
            inner = text[len(head):close]
            if "*" in inner and "(" not in inner:
                name = t["name"]
                body = inner if head[:-1] in inner else f"*{subject}*, {inner}"
                particle = PARTICLE.match(text, close + 1)
                rest = text[particle.end():] if particle else text[close + 1:]
                return f"{name}({body})" + (fit(particle[0], name) if particle else "") + rest
        spans = []
        for m in BINOMIAL.finditer(text):
            sci = m[1]
            options = self.short.get(sci, []) if ". " in sci else [self.by_sci.get(sci)]
            matches = []
            for t in options:
                if not t:
                    continue
                en = t.get("en") or ""
                # 병기된 학명이 이 문서의 종일 때만 첫머리의 다른 영명도 허용한다.
                paren = PAREN.match(text, m.end())
                if paren:
                    gloss = paren[1]
                    # 문서 첫머리의 '*이 종 학명*(영명들)'은 영명이 사이트 영명·문서 제목과 달라도 이 종이다
                    if (en and gloss.casefold() == en.casefold()) or (lead and m.start() == 0 and sci == subject):
                        matches.append((m.start(), paren.end(), gloss, t))
                elif en and text[m.end():m.end()+1] == ")" and text[:m.start()].endswith("("):
                    end = m.start() - 1
                    start = end - len(en)
                    if start >= 0 and text[start:end].casefold() == en.casefold() and (
                        start == 0 or not (text[start-1].isalnum() or text[start-1] in "-'’(")
                    ):
                        matches.append((start, m.end()+1, text[start:end], t))
            # 문장 첫 주어로만 쓰인 해당 종의 학명은 국명이 생기면 국명으로 읽는다.
            if sci == subject and not matches and (m.start() == 0 or text[:m.start()].endswith(". ")):
                t = self.by_sci.get(sci)
                particle = PARTICLE.match(text, m.end())
                if t and t.get("name") and particle and particle[0] in ("은", "는", "이", "가"):
                    spans.append((m.start(), particle.end(), t["name"] + fit(particle[0], t["name"])))
                    continue
            if len(matches) != 1:
                continue
            start, end, gloss, t = matches[0]
            name = t.get("name")
            if not name or (spans and start < spans[-1][1]):
                continue
            # 학명(영명)이 기존 국명에 이어지는 괄호 속 표기라면 그대로 둔다.
            if start and text[start-1] in "(*":
                continue
            particle = PARTICLE.match(text, end)
            # '…으로도 불린다' 꼴 병기는 학명을 앞에 둔다
            replacement = f"{name}(*{t['sci']}*, {gloss})" if gloss.endswith("불린다") else f"{name}({gloss}, *{t['sci']}*)"
            if particle:
                replacement += fit(particle[0], name)
                end = particle.end()
            spans.append((start, end, replacement))
        for start, end, replacement in reversed(spans):
            text = text[:start] + replacement + text[end:]
        return text


if __name__ == "__main__":
    w = {"재갈매기": "큰갈매기", "유럽/양벌매": "European honey buzzard", "벌매": "매사촌"}
    for a, b in [("재갈매기는 크다", "큰갈매기는 크다"), ("쇠재갈매기는 크다", "쇠재갈매기는 크다"), ("재갈매기속이다", "재갈매기속이다"),
                 ("벌매를 보고 벌매로", "매사촌을 보고 매사촌으로"),
                 ("유럽/양벌매(European honey buzzard, *Pernis apivorus*)는", "European honey buzzard(*Pernis apivorus*)은"),
                 ("벌매과 재갈매기와", "매사촌과 큰갈매기와"), ("재갈매기류", "큰갈매기류"), ("벌매이다", "매사촌이다")]:
        assert apply(a, w) == b, (a, apply(a, w), b)
    assert apply("벌매는", {"벌매": "황새"}) == "황새는" and apply("황새가", {"황새": "벌매"}) == "벌매가"
    assert apply("유럽벌매(양벌매, European honey-buzzard, *Pernis apivorus*)", {"유럽벌매": "양벌매"}) == "양벌매(European honey-buzzard, *Pernis apivorus*)"
    assert apply("북방올빼미(금눈올빼미)와", {"북방올빼미": "금눈올빼미"}) == "금눈올빼미와"
    mentions = SpeciesMentions([dict(sci="Abeillia abeillei", en="Emerald-chinned hummingbird", name="녹보석벌새"),
                               dict(sci="Turdus iliacus", en="Redwing", name="붉은날개지빠귀")])
    def render(p):
        return mentions.apply(p, "Abeillia abeillei", "Emerald-chinned hummingbird", True)
    lead = render("*Abeillia abeillei*(Emerald-chinned hummingbird)은 작다.")
    assert lead == "녹보석벌새(Emerald-chinned hummingbird, *Abeillia abeillei*)는 작다."
    assert render(lead) == lead
    assert render("redwing(*T. iliacus*)이지만") == "붉은날개지빠귀(redwing, *Turdus iliacus*)지만"
    assert render("옛 학명은 *Abeillia abeillei*이다.") == "옛 학명은 *Abeillia abeillei*이다."
    print("ok")


# 번역문이 지어 쓴 국명: '한글 이름(영명, *학명*)' 꼴. 번역 당시 국명이 없어 names 기록에 없던 이름을 찾는다
COINED = re.compile(r"(?<![가-힣])(?:([가-힣]+) )?([가-힣]+)(\([^()]*?\*([A-Z][a-z]+ [a-z-]+)\*\))((?:" + "|".join(JOSA) + r")(?![가-힣]))?")


def fix_coined(text, name_of):
    """'한글 이름(…, *학명*)'에서 한글 이름이 지금 국명과 다르면 그 자리만 바꾼다.
    같은 종류 이름(끝 두 글자가 같고 세 글자 이상, '~류' 아님)일 때만: '종'·'무리'·'고기' 같은 낱말은 건드리지 않는다."""
    def sub(m):
        pre, old, paren, sci, josa = m.groups()
        cur = name_of(sci)
        if not cur or old == cur or len(old) < 3 or old[-2:] != cur[-2:] or old.endswith("류"):
            return m[0]
        # '메콩 잎가락부치' 처럼 앞 낱말이 새 국명에 들어 있으면 함께 바꾼다
        head = "" if pre and pre in cur else (pre + " " if pre else "")
        return head + cur + paren + (fit(josa, cur) if josa else "")
    return COINED.sub(sub, text)
