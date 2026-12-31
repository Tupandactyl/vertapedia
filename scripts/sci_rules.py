"""학명 한글 표기에 쓰인 국립국어원 표기 규정을 철자에서 찾는다(지침: data/naming_guideline_sci.md)."""
import re

DICT = "allosaurus ankylosaurus brachiosaurus brontosaurus camptosaurus ceratosaurus diplodocus iguanodon protoceratops pteranodon pterodactylus rhamphorhynchus stegosaurus triceratops tyrannosaurus".split()
# 표준국어대사전에 실린 속(국립국어원 「외래어 표기 용례 자료 - 일반용어」 2019-03-06, 출처 표시 '표준')
PREFER = {"Tyrannosaurus": "티라노사우루스", "Ankylosaurus": "안킬로사우루스",  # 사전에 실린 표기가 규칙과 다른 속
          "Doolysaurus": "둘리사우루스", "Koreanosaurus": "코리아노사우루스", "Koreaceratops": "코리아케라톱스"}  # 한국산
PREFER_SP = {"Doolysaurus huhmini": ("허미니", "인명 ‘허민’"), "Koreanosaurus boseongensis": ("보성엔시스", "지명 ‘보성’"),
             "Koreaceratops hwaseongensis": ("화성엔시스", "지명 ‘화성’")}  # 한국산: 종명도 우리말 원음
V = "[aeiou]"
LATIN = [(1, "y는 ‘이’", r"(?<![aeiou])y(?!$)(?!(?<=^y)[aeiou])|y$"), (2, "ae·oe는 ‘아이’·‘오이’", r"[ao]e"),
         (3, "j와 어두 i는 뒤 모음과 합침", rf"(?:^|(?<=[aeiouy]))j[aeou]|^i[aeou]"), (4, "s·t 앞과 어말의 b는 [p]", r"b(?=[st]|$)"),
         (5, "c·ch는 [k]", r"c"), (6, "[k]·g 앞의 n은 받침 ‘ㅇ’", r"n(?=[cgkqx])"), (7, "v는 ‘ㅂ’", r"v")]
OTHER = [(5, "자음 뒤의 j는 그 자음과 합침", r"(?<=[bcdfghklmnpqrstvwxz])j|ji"), (6, "y는 뒤 모음이나 앞 자음과 합침", r"(?:^|(?<=[aeiou]))y[aeiou]|[bcdfghklmnpqrstvwxz]y[aeiou]"),
         (8, "w는 뒤 모음과 합침", r"w"), (9, "자음 앞 무성 파열음은 받침, 유성 파열음은 ‘으’", None), (10, "th는 ‘ㅌ’", r"th"), (10, "ts는 ‘ㅊ’", r"ts"),
         (11, "자음 앞·어말의 h는 적지 않음", None), (14, "겹친 자음은 한 번만", r"([bcdfgklprstvz])\1"), (14, "mm·nn은 겹쳐 적음", r"mm|nn"),
         (15, "어두의 m·n+자음은 ‘음’·‘은’", r"^[mn][bcdfghjklmnpqrstvwxz]")]
ENG = [(1, "어말 무성 파열음은 받침", r"[ptkc]$"), (3, "sh는 뒤 모음과 합침", r"sh"), (7, "장음은 적지 않음", r"([aeiou])\1")]


def rules(sci):
    w = re.sub("[^a-z]", "", sci.lower())
    one = re.sub(r"([bcdfgklprstvz])\1", r"\1", w)
    dig = re.sub(r"[cpt]h|kh|gh|rh", lambda m: {"ch": "K", "ph": "F", "th": "T", "kh": "K", "gh": "G", "rh": "R"}[m[0]], one)  # 두 글자 자음
    dig = re.sub(r"(?<=n)g(?=[bcdfghjkpqstvwxz]|$)", "", dig.replace("ts", "S"))
    out = {}
    for name, table in (("라틴어", LATIN), ("기타 언어", OTHER), ("영어", ENG)):
        for no, label, rx in table:
            if name == "기타 언어" and no == 9:
                hit = re.search(r"(?<=[aeiouy])(?:[bdgptkc](?=[bcdfgjkmnpqstvxzlrFKSTG])|x(?=[a-zA-Z])|K(?=[a-zF])(?![aeiouy]))", dig)
            elif name == "기타 언어" and no == 11:
                hit = re.search(r"(?<=[aeiou])h(?=[bcdfgjklmnpqrstvwxz]|$)", w)
            else:
                hit = re.search(rx, w)
            if hit:
                out.setdefault(name, []).append((no, label))
    if not out:
        out["기타 언어"] = [(1, "모음 a·e·i·o·u는 ‘아·에·이·오·우’")]
    return out


def rationale(sci, rule_name):
    """rule_name: 규칙대로 적은 이름"""
    r = "; ".join(name + " " + ", ".join(dict.fromkeys(f"제{no}항" for no, _ in v)) for name, v in rules(sci).items())
    base = f"국립국어원 표기 원칙 적용: {r}"
    if sci in PREFER:
        why = ("표준국어대사전에 실린 표기를 우선함" if sci.lower() in DICT else "한국에서 발견된 공룡으로 국내에서 널리 쓰는 표기를 우선함")
        sp = "".join(f". 종명 ‘{k}’는 {src}의 우리말 원음을 따름" for s, (k, src) in PREFER_SP.items() if s.split()[0] == sci)
        return f"{why}{sp}. 규칙에 따른 표기는 ‘{rule_name}’({r})"
    return base + (". 표준국어대사전에도 같은 표기로 실림" if sci.lower() in DICT else "")


if __name__ == "__main__":
    for x in "Tyrannosaurus Ankylosaurus Doolysaurus Koreaceratops Velociraptor Pteranodon Brachiosaurus Yi Mei Quetzalcoatlus Tianyulong Zuul Jeholopterus Utahraptor Psittacosaurus Iani Chebsaurus Titanosaurus Mnyamawamtuka Allosaurus Jakapil Ninjatitan".split():
        print(x, "|", rationale(x, "○○"))
