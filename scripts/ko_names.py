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


# ── 본문 속 학명: 문서 맥락으로 풀고, 처음 뒤로는 국명으로 읽게 한다 ──
# *Genus epithet*, *G. epithet*, 삼명법 *G. e. sub*·*Genus e sub*, 속명만 *Genus*
SCI_TOKEN = re.compile(r"\*([A-Z][a-z]+|[A-Z]\.)(?: ([a-z][a-z-]*)\.?(?: ([a-z][a-z-]+))?)?\*")
# 학명이 명명·분류 이야기 속에 있는 자리(그대로 둔다). 강한 낱말(과 삼명법·속 이동·「/」「–」로 이은 학명)은 같은 문장 전체에서, 약한 낱말은 앞뒤 몇 글자에서 찾는다
NOMEN_STRONG = re.compile(r"\*[A-Z][a-z]*\.? [a-z]+\.? [a-z-]+\*|\*[A-Z][a-z]+\*속(?:에|으로|의|에서|로)|\*\s*[/–—×-]\s*\*|기재|의 아종|아종으로|분류군|명명|이명|학명|종소명|속명|동의어|모식|기준 ?표본|인쇄|바로잡|오기|철자|syn\.|sensu|nomen|described|originally")
NOMEN_CTX = re.compile(r"당시|옛|예전|이전에|이전의|현재|지금의|지금은|옮기|옮겨|옮긴|이동하|이동되|이동시|"
                       r"분리|통합|합쳐|합치|묶|아종|분류|지위|포함|분기군|계통|부르|부른|불리|불렸|불린|불러|라고|라는|이름|여겨|여기|간주|취급|다루|인정|대체|복합체|"
                       r"별개의 종|독립된 종|complex")
AUTHOR_AFTER = re.compile(r"\)?,? ?\(?(?:[A-Z][^\s()*,]*|[가-힣]+)(?: (?:&|and|et|및|와|과) ?(?:[A-Z][^\s()*,]*|[가-힣]+))?(?: (?:et al\.|등))?,? (?:1[6-9]\d\d|20[0-3]\d)(?![\d년])")
LIST_SEP = re.compile(r"^(?:\s*[,·]\s*|\s+및\s+|\s*(?:와|과|나|이나|또는|그리고)\s+|,\s*(?:그리고|또는)\s+)$")
# 'X과' 뒤에 오면 X 는 종이 아니라 과 이름의 일부다('까마귀과 새', '자라과 거북')
GROUP_WORDS = ("새", "조류", "맹금", "명금", "물새", "섭금", "거북", "뱀", "도마뱀", "도마뱀부치", "앵무", "앵무새", "파충류", "동물", "종")
FAMILY_AFTER = re.compile(r"과(?:\s*\(\s*\*?[A-Z][a-z]+idae\b|\s+(?:" + "|".join(sorted(GROUP_WORDS, key=len, reverse=True))
                          + r")(?:류|들)?(?:" + "|".join(JOSA) + r")?(?![가-힣]))")
# 여러 종 이름의 끝말이기도 한 이름('갈매기'·'어치'·'솔새')이 병기 없이 무리를 가리키는 꼴: '다른 어치가', '북아메리카의 중형 갈매기로', '솔새의 한 종', "'까마귀'를 뜻하는"
GENERIC_ENDS = 3  # 이 수 이상의 종 이름이 그 말로 끝나면 일반명사로도 쓰인다고 본다
GENERIC_BEFORE = re.compile(r"(?:(?<![가-힣])(?:다른|이|한|모든|여러|많은|대부분의|죽은|어린|고유종인|대형|중형|중소형|소형|큰|작은)|[가-힣](?:한|산|의 (?:대형|중형|소형|큰|작은))) $|['\"‘“]$")
GENERIC_AFTER = re.compile(r"의 (?:한 종|일종|하나)|이다(?![가-힣])|(?:이며|이고),? |(?:로|으로), |\s*종(?:과|의|은|들|이|을|에|보다)?(?![가-힣])|\s*무리")
LINK_JOSA = r"(?:은|는|이|가|을|를|의|에|와|과|도|로|만|으로|에서|에게|보다|처럼|까지|부터|이다|이며|이고|였다|라고)?(?![가-힣])"


def _close(text, i):
    """text[i] 의 '(' 에 맞는 ')' 자리. 없으면 -1"""
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "(":
            depth += 1
        elif text[j] == ")":
            depth -= 1
            if depth == 0:
                return j
    return -1


def _depth(text, i):
    """text[:i] 에서 열려 있는 괄호 수"""
    return max(0, text.count("(", 0, i) - text.count(")", 0, i))


SENT_END = re.compile(r"(?<=[가-힣)\]\"'”’\d])\.\s|\n")  # 문장 끝('*P. m.*' 같은 축약 점은 아니다)


def _sentence(text, a, b, before=30, after=25):
    """a..b 를 둘러싼 같은 문장의 앞부분과 뒷부분(앞 before 자, 뒤 after 자까지)"""
    pre = text[max(0, a - before):a]
    ends = list(SENT_END.finditer(pre))
    if ends:
        pre = pre[ends[-1].end():]
    post = text[b:b + after]
    end = SENT_END.search(post)
    return pre, post[:end.start()] if end else post


class SciContext:
    """한 문서 안에서 학명을 차례로 읽으며 축약형(*P. montanus*)을 앞서 나온 속으로 푼다.
    축약형은 앞서 나온(문서 주제 종의 속은 처음부터 안다고 본다) 같은 첫 글자 속 가운데 '속 종소명'이 사이트에 있는 것만 후보로 삼는다.
    후보가 하나이면 그 종, 여럿이면 주제 종의 속이 가장 최근 속이기도 할 때만 그 속, 아니면 풀지 않는다."""

    def __init__(self, species_set, subject):
        self.species = species_set
        self.subject_genus = subject.split()[0]
        self.genera = [self.subject_genus]  # 오래된 것부터

    def see(self, genus):
        if genus in self.genera:
            self.genera.remove(genus)
        self.genera.append(genus)

    def resolve(self, m):
        """SCI_TOKEN 일치 하나 → (학명 또는 None, 삼명법인가). 속 맥락도 갱신한다."""
        g, e, s3 = m.group(1), m.group(2), m.group(3)
        if not g.endswith("."):
            self.see(g)
            if not e:
                return None, False
            if s3:
                return None, True
            full = f"{g} {e}"
            return (full if full in self.species else None), False
        if not e:
            return None, False
        if s3:
            return None, True
        recent = [x for x in reversed(self.genera) if x[0] == g[0]]
        ok = [x for x in recent if f"{x} {e}" in self.species]
        if len(ok) == 1:
            return f"{ok[0]} {e}", False
        if len(ok) > 1 and recent[0] == self.subject_genus:
            return f"{self.subject_genus} {e}", False
        return None, False


def _gloss(content, t, sp):
    """국명 뒤 괄호(또는 대괄호) 안 병기가 이 종(t)을 가리키면 'self', 분명히 다른 종 학명이면 'other', 알 수 없으면 None"""
    genus, _, epithet = t["sci"].partition(" ")
    verdict = None
    for m in SCI_TOKEN.finditer(content):
        g, e = m.group(1), m.group(2)
        if not e or m.group(3):
            continue
        if g.endswith("."):
            if g[0] == genus[0] and e == epithet:
                return "self"
            verdict = verdict or "other"
        elif f"{g} {e}" == t["sci"]:
            return "self"
        elif f"{g} {e}" in sp:
            verdict = verdict or "other"
    en = (t.get("en") or "").casefold().replace("grey", "gray")
    if en and en in content.casefold().replace("grey", "gray"):
        return "self"
    return verdict


class DocLinks:
    """한 번역 문서의 학명 → 국명 바꾸기(처음 나온 자리만 학명으로)와 본문 링크 고르기.
    stats 에 바꾼 자리·링크 수를 모은다."""

    def __init__(self, species, families=()):
        self.by_sci = {t["sci"]: t for t in species}
        self.sp = set(self.by_sci)
        self.ko_sp = {}
        for t in species:
            if t.get("name"):
                self.ko_sp.setdefault(t["name"], t["sci"])
        self.fam_ko = {t["name"]: t["sci"] for t in families if (t.get("name") or "").endswith("과")}
        ends = {}
        for n in self.ko_sp:
            for i in range(1, len(n) - 1):
                if n[i:] in self.ko_sp:
                    ends[n[i:]] = ends.get(n[i:], 0) + 1
        self.generic = {n for n, c in ends.items() if c >= GENERIC_ENDS}
        self.stats = {}

    def _count(self, k, n=1):
        self.stats[k] = self.stats.get(k, 0) + n

    def rename(self, texts, subject):
        """texts: 문단 글 목록(문서 차례). 종마다 학명이 처음 나온 자리는 두고, 그 뒤 학명은 사이트 국명으로 바꾼다.
        → (새 문단 목록, 문단마다 남은 학명 자리 [(시작, 끝, 학명)], 이 문서에서 학명으로 푼 종 집합)"""
        ctx = SciContext(self.sp, subject)
        first = set()
        out_texts, out_spans, found = [], [], set()
        for text in texts:
            occ = []
            for m in SCI_TOKEN.finditer(text):
                sci, tri = ctx.resolve(m)
                occ.append([m.start(), m.end(), sci, tri])
            # 목록으로 이어진 학명 무리: 셋 이상이면 모두 그대로, 둘이면 둘 다 바꿀 수 있을 때만 바꾼다
            runs, run = [], []
            for o in occ:
                if run and LIST_SEP.match(text[run[-1][1]:o[0]]):
                    run.append(o)
                else:
                    run = [o]
                    runs.append(run)
            decide = {}
            for run in runs:
                verdicts = []
                for a, b, sci, tri in run:
                    if not sci:
                        verdicts.append(None)
                        continue
                    found.add(sci)
                    if sci not in first:
                        first.add(sci)
                        verdicts.append(None)
                        continue
                    verdicts.append(self._eligible(text, a, b, sci))
                if len(run) >= 3:
                    if any(verdicts):
                        self._count("keep_list", sum(1 for v in verdicts if v))
                    continue
                if len(run) == 2 and not all(verdicts):
                    if any(verdicts):
                        self._count("keep_list")
                    continue
                for o, v in zip(run, verdicts):
                    if v:
                        decide[o[0]] = v
            new, spans, pos, shift = [], [], 0, 0
            for a, b, sci, tri in occ:
                if a in decide:
                    name = decide[a]
                    p = PARTICLE.match(text, b)
                    rep = name + (fit(p[0], name) if p else "")
                    end = p.end() if p else b
                    new.append(text[pos:a])
                    new.append(rep)
                    shift += len(rep) - (end - a)
                    pos = end
                    self._count("renamed")
                elif sci:
                    spans.append((a + shift, b + shift, sci))
            new.append(text[pos:])
            out_texts.append("".join(new))
            out_spans.append(spans)
        return out_texts, out_spans, found

    def _eligible(self, text, a, b, sci):
        """처음 뒤로 나온 학명 자리를 국명으로 바꿔도 되면 그 국명, 아니면 None"""
        name = (self.by_sci.get(sci) or {}).get("name")
        if not name:
            self._count("keep_noname")
            return None
        if _depth(text, a) > 0 or text[b:b + 1] == "(":
            self._count("keep_paren")
            return None
        if text[:a].rstrip().endswith(name):
            self._count("keep_paren")
            return None
        pre, post = _sentence(text, a, b, 30, 40)
        wpre, wpost = _sentence(text, a, b, 400, 400)
        whole = wpre + text[a:b] + wpost
        if NOMEN_STRONG.search(whole) or NOMEN_CTX.search(pre) or NOMEN_CTX.search(post) or AUTHOR_AFTER.match(text, b):
            self._count("keep_nomen")
            return None
        return name

    def _generic_use(self, text, a, b, name):
        """병기 없는 자리의 이름이 그 종이 아니라 무리(또는 동사 '보아')를 가리키는가"""
        if SCI_TOKEN.match(text[b:].lstrip()):  # '도마뱀부치 *Gekko japonicus*'
            return False
        if name == "보아":  # 병기가 없으면 보아류 전체이거나 동사다('친척으로 보아 …')
            return True
        return bool(GENERIC_BEFORE.search(text[:a]) or GENERIC_AFTER.match(text, b))

    def link(self, texts, spans, names, subject):
        """국명·학명 자리 가운데 대상마다 한 자리만 링크한다.
        국명 바로 뒤에 그 종을 가리키는 병기 괄호('물총새(common kingfisher, *Alcedo atthis*)')가 붙은 자리를 먼저, 없으면 처음 자리.
        names: {국명: (계급, 학명)}. 'X과 새'·'X과(…idae)' 의 X 는 종이 아니라 과로 본다."""
        words = sorted(names, key=len, reverse=True)
        pat = re.compile(r"(?<![가-힣])(" + "|".join(map(re.escape, words)) + r")(?=" + LINK_JOSA + ")") if words else None
        cands = {}  # 대상 → (우선순위, 문단, 시작, 끝, 조각)

        def offer(key, pri, i, a, b, piece):
            old = cands.get(key)
            if not old or (pri, i, a) < old[:3]:
                cands[key] = (pri, i, a, b, piece)

        for i, text in enumerate(texts):
            for m in pat.finditer(text) if pat else []:
                name = m.group(1)
                rk, sci = names[name]
                a, b = m.start(), m.end()
                if rk == "s":
                    fam = FAMILY_AFTER.match(text, b)
                    if fam:
                        self._count("family_cue")
                        f = self.fam_ko.get(name + "과")
                        if f:
                            offer(("f", f), 1, i, a, b + 1, [name + "과", name + "과", "f", f, 0])
                        continue
                    prev = re.search(r"([가-힣]+) $", text[:a])
                    if prev and self.ko_sp.get(prev[1] + name, sci) != sci:
                        self._count("prefixed_other")
                        continue
                    if sci == subject:
                        continue
                    pri = 1
                    if text[b:b + 1] in ("(", "["):
                        c = _close(text, b) if text[b] == "(" else text.find("]", b)
                        g = _gloss(text[b + 1:c] if c > 0 else text[b + 1:], self.by_sci.get(sci) or dict(sci=sci), self.sp)
                        if g == "other":
                            self._count("gloss_other")
                            continue
                        pri = 0 if g == "self" else 1
                    if pri and name in self.generic and self._generic_use(text, a, b, name):
                        self._count("generic_use")
                        continue
                    offer(("s", sci), pri, i, a, b, [name, name, "s", sci, 0])
                elif rk == "f":
                    offer(("f", sci), 0 if re.match(r"\(\s*\*?[A-Z][a-z]+idae", text[b:]) else 1, i, a, b, [name, name, "f", sci, 0])
            for a, b, sci in spans[i]:
                if sci == subject:
                    continue
                t = self.by_sci.get(sci) or {}
                offer(("s", sci), 1, i, a, b, [t.get("name") or sci, text[a + 1:b - 1], "S", sci, 0])
        per = [[] for _ in texts]
        for pri, i, a, b, piece in cands.values():
            per[i].append((a, b, piece))
            self._count("link_" + piece[2])
            if pri == 0:
                self._count("link_glossed")
        out = []
        for text, chosen in zip(texts, per):
            if not chosen:
                out.append(text)
                continue
            parts, pos = [], 0
            for a, b, piece in sorted(chosen):
                if a > pos:
                    parts.append(text[pos:a])
                parts.append(piece)
                pos = b
            if pos < len(text):
                parts.append(text[pos:])
            out.append(parts)
        return out
