"""공룡·익룡 분기도 자료(site/data/fossil.tree.json). build_fossil.py 가 부른다.

계통 분석 결과가 아니라 분류 체계(data/fossil_tree.json, PBDB)대로 그린다. 이명·의문명처럼 비고가 달린 속은 뺀다.
"""
import collections
import re

# PBDB 의 자리가 무리의 정의와 어긋나거나 철자가 틀린 것만 옮긴다(화면의 '네 무리는 정의에 맞게 옮김')
MOVE = {"Ornithomimosauria": "Maniraptoriformes", "Maniraptora": "Maniraptoriformes", "Unenlagiidae": "Paraves", "Albertaceratopsini": "Centrosaurinae"}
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
    "Sauropodomorpha": "용각형류",
    "Sauropoda": "용각류",
    "Eusauropoda": "진용각류",
    "Neosauropoda": "신용각류",
    "Titanosauria": "티타노사우루스류",
    "Titanosauriformes": "티타노사우루스형류",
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
    Allosauroidea Alvarezsauria Ankylosauria Anurognathidae Azhdarchidae Brachiosauridae Campylognathoididae Ceratopsia
    Ceratosauria Coelophysoidea Compsognathidae Ctenochasmatoidea Dimorphodontidae Diplodocoidea Dromaeosauridae Dryosauridae
    Dsungaripteridae Elasmaria Euhelopodidae Hadrosauroidea Herrerasauridae Heterodontosauridae Iguanodontidae Mamenchisauridae
    Massospondylidae Megalosauroidea Megaraptora Nyctosauridae Ornithocheiroidea Ornithomimosauria Oviraptorosauria Pachycephalosauria
    Plateosauridae Pteranodontidae Pteranodontoidea Rhabdodontomorpha Rhamphorhynchidae Scansoriopterygidae Silesauridae Stegosauria
    Tapejaridae Therizinosauria Thescelosauridae Titanosauria Troodontidae Turiasauria Tyrannosauroidea
""".split())
INVALID = ("이명", "의문명", "유효한 종", "발자국")


def build(parent, recs, ko_names, fam_ko):
    """recs: 속 문서 자료, ko_names: 규칙대로 적은 이름, fam_ko: 과 이름 함수"""
    parent = {**parent, **MOVE}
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

    def ko(x):
        if x in NAMES:
            return NAMES[x]
        if x.endswith("idae"):
            return fam_ko(x)
        for s, t in (("oidea", "상과"), ("inae", "아과"), ("ini", "족")):
            if x.endswith(s):
                stem = x[:-len(s)]
                c = [g for g in pool if g.startswith(stem) and len(g) - len(stem) <= 4]
                return pool[min(c, key=lambda g: (len(g), g))] + t if c else None
        return None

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
