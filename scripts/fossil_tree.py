"""공룡·익룡 분기도 자료(site/data/fossil.tree.json). build_fossil.py 가 부른다.

계통 분석 결과가 아니라 분류 체계(data/fossil_tree.json, PBDB)대로 그린다. 이명·의문명처럼 비고가 달린 속은 뺀다.
"""
import collections
import re

# 큰 무리 사이의 관계. PBDB 의 자리가 무리의 정의나 최근 연구와 다른 것만 옮긴다.
# - 실레사우루스과는 초기 조반류: Fonseca et al. 2024, Müller 2025, Tolchard et al. 2025, Sen et al. 2026
#   (Ezcurra et al. 2026 은 공룡 바로 바깥으로 본다. 그 설로 바꾸려면 Silesauridae 의 자리를 옮긴다)
# - 헤레라사우루스류(Herrerasauridae + Morphoraptora)는 용반류의 첫 갈래: Srivastava & Nesbitt 2026
# - 용각형류 + 수각류 = Eusaurischia, 헤테로돈토사우루스과는 Genasauria 바깥: Fonseca et al. 2024
MOVE = {
    "Eusaurischia": "Saurischia", "Theropoda": "Eusaurischia", "Sauropodomorpha": "Eusaurischia",
    "Herrerasauria": "Saurischia", "Herrerasauridae": "Herrerasauria", "Morphoraptora": "Herrerasauria",
    "Chindesaurus": "Morphoraptora", "Daemonosaurus": "Morphoraptora", "Tawa": "Morphoraptora", "Eodromaeus": "Theropoda", "Saltopus": "Dinosauria",
    "Silesauridae": "Ornithischia", "Pisanosaurus": "Ornithischia", "Saphornithischia": "Ornithischia", "Archaeocursor": "Saphornithischia",
    "Fabrosauridae": "Saphornithischia", "Lesothosaurus": "Saphornithischia", "Laquintasaura": "Saphornithischia", "Neornithischia": "Genasauria",
    "Ceratopsidae": "Ceratopsoidea", "Ceratopsoidea": "Coronosauria", "Albertaceratopsini": "Centrosaurinae",
    "Plateosauridae": "Plateosauria", "Unaysauridae": "Plateosauria", "Massopoda": "Plateosauria", "Anchisauridae": "Massopoda",
    "Abelisauridae": "Abelisauroidea", "Noasauridae": "Abelisauroidea", "Allosauroidea": "Avetheropoda", "Coelurosauria": "Avetheropoda",
    "Carcharodontosauridae": "Carcharodontosauria", "Neovenatoridae": "Carcharodontosauria",
    "Ornithomimosauria": "Maniraptoriformes", "Maniraptora": "Maniraptoriformes", "Alvarezsauria": "Maniraptora", "Therizinosauria": "Maniraptora",
    "Pennaraptora": "Maniraptora", "Oviraptorosauria": "Pennaraptora", "Scansoriopterygidae": "Pennaraptora", "Paraves": "Pennaraptora",
    "Anchiornithidae": "Paraves", "Unenlagiidae": "Paraves",
    # 익룡
    "Campylognathoididae": "Novialoidea", "Breviquartossa": "Lonchognatha", "Scaphognathidae": "Breviquartossa", "Monofenestrata": "Breviquartossa",
    "Wukongopteridae": "Darwinoptera", "Pterodactyloidea": "Monofenestrata", "Eupterodactyloidea": "Pterodactyloidea",
    "Archaeopterodactyloidea": "Pterodactyloidea", "Ctenochasmatoidea": "Archaeopterodactyloidea", "Aurorazhdarchidae": "Archaeopterodactyloidea",
    "Azhdarchoidea": "Eupterodactyloidea", "Pteranodontoidea": "Eupterodactyloidea", "Pteranodontia": "Pteranodontoidea",
    "Ornithocheiromorpha": "Pteranodontoidea", "Anhangueria": "Ornithocheiromorpha", "Ornithocheiridae": "Ornithocheiromorpha",
    "Lonchodraconidae": "Ornithocheiromorpha", "Boreopteridae": "Ornithocheiromorpha",
}
# PBDB 의 Ornithocheiroidea(좁은 뜻)는 Pteranodontoidea 안의 무리라 이름이 겹치지 않게 Ornithocheiromorpha 로 쓴다
RENAME = {"Ornithocheiroidea": "Ornithocheiromorpha"}

# 분류군 창의 단위: 목 o, 아목 u, 하목 i, 소목 v, 상과 p. 아목부터 소목까지는 Benton(2004) 체계. 상과는 -oidea 로 끝나는 무리 가운데 과가 든 것
RANKS = {
    "Pterosauria": ("o", "익룡목"), "Saurischia": ("o", "용반목"), "Ornithischia": ("o", "조반목"),
    "Pterodactyloidea": ("u", "프테로닥틸루스아목"), "Sauropodomorpha": ("u", "용각형아목"), "Theropoda": ("u", "수각아목"),
    "Thyreophora": ("u", "장순아목"), "Cerapoda": ("u", "각각아목"),
    "Herrerasauria": ("i", "헤레라사우루스하목"), "Sauropoda": ("i", "용각하목"), "Ceratosauria": ("i", "케라토사우루스하목"), "Tetanurae": ("i", "테타누라하목"),
    "Coelurosauria": ("v", "코일루로사우루스소목"),
    "Stegosauria": ("i", "검룡하목"), "Ankylosauria": ("i", "곡룡하목"), "Ornithopoda": ("i", "조각하목"), "Pachycephalosauria": ("i", "후두하목"), "Ceratopsia": ("i", "각룡하목"),
    # 단위를 매기지 않는 무리
    "Titanosauria": ("c", "티타노사우루스류"), "Ornithomimosauria": ("c", "오르니토미무스류"), "Oviraptorosauria": ("c", "오비랍토르류"),
}
NOT_SUPER = {"Eupterodactyloidea", "Novialoidea", "Archaeopterodactyloidea", "Thyreophoroidea", "Rhamphorhynchoidea"}  # -oidea 로 끝나지만 상과가 아니거나 자연군이 아닌 무리


def merged(parent):
    ren = lambda x: RENAME.get(x, x)
    return {**{ren(a): ren(b) for a, b in parent.items()}, **MOVE}


def upline(par, x):
    out = []
    while x in par and len(out) < 80:
        x = par[x]
        out.append(x)
    return out


def lines(parent, recs):
    """속 → 위에서부터 [(단위, 학명)]. 과가 있으면 과의 자리를 따르고, 과 아래의 아과까지 적는다"""
    par = merged(parent)
    fams = {d["fam"][0] for d in recs if d["fam"]}
    supers = {u for f in fams for u in upline(par, f) if u.endswith("oidea") and u not in NOT_SUPER and u not in RANKS}
    order = {"익룡": "Pterosauria", "용각류": "Saurischia", "수각류": "Saurischia", "조반류": "Ornithischia"}
    out = {}
    for d in recs:
        f = d["fam"][0] if d["fam"] else None
        up = upline(par, f if f in par else d["sci"])[::-1]
        L, sup = [], False
        for u in up:
            if u in RANKS:
                L.append((RANKS[u][0], u))
            elif u in supers and not sup:
                L.append(("p", u))
                sup = True
        o = order[d["fossil"]["tab"]]
        L = [("o", o)] + [x for x in L if x[0] != "o"]
        if f:
            L.append(("f", f))
            own = upline(par, d["sci"])
            sub = [u for u in own[:own.index(f)] if u.endswith("inae")] if f in own else []
            if sub:
                L.append(("s", sub[-1]))
        out[d["sci"]] = L
    return out


# 굳은 한글 이름이 있는 무리. 없는 무리는 학명으로 둔다
NAMES = {
    "Dinosauria": "공룡",
    "Pterosauria": "익룡",
    "Theropoda": "수각류",
    "Neotheropoda": "신수각류",
    "Ceratosauria": "케라토사우루스류",
    "Tetanurae": "테타누라류",
    "Coelurosauria": "코일루로사우루스류",
    "Maniraptora": "마니랍토라류",
    "Maniraptoriformes": "마니랍토라형류",
    "Paraves": "파라베스류",
    "Deinonychosauria": "데이노니쿠스류",
    "Oviraptorosauria": "오비랍토르류",
    "Alvarezsauria": "알바레즈사우루스류",
    "Therizinosauria": "테리지노사우루스류",
    "Ornithomimosauria": "오르니토미무스류",
    "Megaraptora": "메가랍토르류",
    "Ornithischia": "조반류",
    "Neornithischia": "신조반류",
    "Cerapoda": "각각류",
    "Ornithopoda": "조각류",
    "Iguanodontia": "이구아노돈류",
    "Marginocephalia": "주식두류",
    "Ceratopsia": "각룡류",
    "Neoceratopsia": "신각룡류",
    "Pachycephalosauria": "후두류",
    "Thyreophora": "장순류",
    "Ankylosauria": "곡룡류",
    "Stegosauria": "검룡류",
    "Saurischia": "용반류",
    "Herrerasauria": "헤레라사우루스류",
    "Sauropodomorpha": "용각형류",
    "Sauropoda": "용각류",
    "Eusauropoda": "진용각류",
    "Neosauropoda": "신용각류",
    "Titanosauria": "티타노사우루스류",
    "Titanosauriformes": "티타노사우루스형류",
    "Elasmaria": "엘라스마리아류",
    "Rhabdodontomorpha": "라브도돈형류",
    "Ornithocheiromorpha": "오르니토케이루스형류",
    "Eusaurischia": "진용반류",
    "Turiasauria": "투리아사우루스류",
    "Pterodactyloidea": "프테로닥틸루스류",
    "Rhamphorhynchoidea": "람포링쿠스류",
    "Iguanodontoidea": "이구아노돈상과",
    "Ctenochasmatoidea": "크테노카스마상과",
    "Pteranodontoidea": "프테라노돈상과",
    "Troodontinae": "트로돈아과",
    "Rhabdodontoidea": "라브도돈상과",
    "Ceratopsoidea": "케라톱스상과",
    "Troodontini": "트로돈족"
}
# '큰 갈래' 단계에서 접는 무리
MAJOR = set("""
    Silesauridae Heterodontosauridae Stegosauria Ankylosauria Thescelosauridae Rhabdodontomorpha Elasmaria Dryosauridae Iguanodontidae Hadrosauroidea
    Pachycephalosauria Ceratopsia
    Herrerasauria Plateosauridae Massospondylidae Mamenchisauridae Turiasauria Diplodocoidea Brachiosauridae Euhelopodidae Titanosauria
    Coelophysoidea Ceratosauria Megalosauroidea Allosauroidea Megaraptora Tyrannosauroidea Compsognathidae Ornithomimosauria Alvarezsauria Therizinosauria
    Oviraptorosauria Scansoriopterygidae Dromaeosauridae Troodontidae
    Raeticodactylidae Dimorphodontidae Campylognathoididae Rhamphorhynchidae Anurognathidae Wukongopteridae Ctenochasmatoidea Dsungaripteridae Tapejaridae
    Azhdarchidae Pteranodontidae Nyctosauridae Ornithocheiromorpha
""".split())
INVALID = ("이명", "의문명", "유효한 종", "발자국")


def namer(pool, fam_ko):
    def ko(x):
        if x in NAMES:
            return NAMES[x]
        if x.endswith("idae"):
            return fam_ko(x)
        if x in NOT_SUPER:
            return None
        for s, t in (("oidea", "상과"), ("inae", "아과"), ("ini", "족")):
            if x.endswith(s):
                stem = x[:-len(s)]
                c = [g for g in pool if g.startswith(stem) and len(g) - len(stem) <= 4]
                return pool[min(c, key=lambda g: (len(g), g))] + t if c else None
        return None
    return ko


def build(parent, recs, ko_names, fam_ko):
    """recs: 속 문서 자료, ko_names: 규칙대로 적은 이름, fam_ko: 과 이름 함수"""
    parent = merged(parent)
    every = {d["sci"]: d["name"] for d in recs}
    # 상위에 과가 없는 속은 시트의 과를 따른다(모식속은 정의상 그 과에 든다. PBDB 에는 빠진 것이 있다)
    known = set(parent.values())
    for d in recs:
        up, x = [], d["sci"]
        while x in parent:
            x = parent[x]
            up.append(x)
        if d["fam"] and d["fam"][0] in known and not any(u.endswith("idae") for u in up):
            parent[d["sci"]] = d["fam"][0]
    leafs = {d["sci"]: d for d in recs if not (d["fossil"]["note"] or "").startswith(INVALID)}
    pool = {**{k: v for k, v in ko_names.items() if " " not in k and not re.search("(ia|idae|inae|ini|oidea|formes)$", k)}, **every}

    ko = namer(pool, fam_ko)

    kids = collections.defaultdict(list)
    for a, b in parent.items():
        kids[b].append(a)

    def node(x):
        if x in leafs:
            a = leafs[x]["fossil"]["age"] or [None, None]
            return dict(s=x, k=leafs[x]["name"], a=a[0], b=a[1])
        ks = [k for k in map(node, kids.get(x, [])) if k]
        if not ks:
            return None
        if len(ks) == 1 and (not x.endswith("idae") or ks[0].get("c")):
            return ks[0]  # 갈라지지 않는 단계는 건너뛴다(과 이름은 남긴다)
        return dict(s=x, k=ko(x), c=sorted(ks, key=lambda k: (-(k["a"] or 0), k["s"])), a=max((k["a"] for k in ks if k["a"]), default=None),
                    m=int(x in MAJOR), f=int(x.endswith("idae")))

    trees = [node("Dinosauria"), node("Pterosauria")]
    placed = []
    stack = list(trees)
    while stack:
        n = stack.pop()
        stack += n.get("c", [])
        if "c" not in n:
            placed.append(n["s"])
    return trees, sorted(set(leafs) - set(placed))
