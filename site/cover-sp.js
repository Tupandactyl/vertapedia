// 종 문서에서 바로 대표 사진 고르기(관리자). sp.js 가 관리자로 로그인해 있을 때만 이 파일을 불러온다.
// 저장은 cover.html 과 같다: 의견 서버(/covers)에 바로 저장, 실패하면 localStorage 'vp-cover-pending' 에 두었다가 다시 올린다.
// 자료: data/cover_candidates.json(종 목록) + data/cover/<n>.json(후보 사진). 단추를 눌러 펼칠 때 받는다.
(function () {
  var V = window.VTalk, esc = V.esc, PEND = "vp-cover-pending";
  var D = null, IX = null, P = {}, open = false, seq = 0;
  var st = document.createElement("style");
  st.textContent = "#cvsp{margin:10px 0 0}#cvsp .bar{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center;font-size:12.5px;color:var(--muted)}" +
    "#cvsp .bar button{font:inherit;color:var(--ink);background:none;border:1px solid var(--line);border-radius:6px;padding:3px 10px;cursor:pointer}" +
    "#cvsp .bar .err{color:#c0392b}#cvsp .cs{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:8px;margin:8px 0 0}" +
    "#cvsp .c{position:relative}#cvsp .c button{display:block;width:100%;height:110px;padding:0;border:3px solid transparent;border-radius:6px;overflow:hidden;background:var(--moss-soft);cursor:pointer}" +
    "#cvsp .c img{width:100%;height:100%;object-fit:cover;display:block}#cvsp .c.cur button{border-color:#999}#cvsp .c.sel button{border-color:#2e9e4f}" +
    "#cvsp .c span{position:absolute;left:6px;top:6px;font-size:10.5px;background:rgba(0,0,0,.6);color:#fff;padding:0 5px;border-radius:4px;pointer-events:none}" +
    "#cvsp .c a{position:absolute;right:6px;bottom:6px;font-size:11px;background:rgba(255,255,255,.85);padding:0 4px;border-radius:3px;color:#222;text-decoration:none}";
  document.head.appendChild(st);

  var read = function () { try { return JSON.parse(localStorage.getItem(PEND) || "{}"); } catch (e) { return {}; } };
  var write = function (o) { try { localStorage.setItem(PEND, JSON.stringify(o)); } catch (e) {} };
  var json = function (u) { return fetch(u, { cache: "no-cache" }).then(function (r) { if (!r.ok) throw new Error("자료를 받지 못했습니다"); return r.json(); }); };
  var say = function (t, err) { var m = document.querySelector("#cvsp .msg"); if (m) { m.textContent = t; m.className = "msg" + (err ? " err" : ""); } };
  // build_site.py 의 pics() 와 같은 방식으로 주소에서 사진 번호를 꺼낸다
  var pid = function (p) { return p.url.split("/photos/").pop().split("/")[0]; };

  function flush() {
    var sent = read();
    if (!Object.keys(sent).length) return;
    say("저장 중…");
    V.call("/covers", { body: { picks: sent } }).then(function () {
      var now = read();
      for (var k in sent) if (now[k] === sent[k]) delete now[k];
      write(now);
      say("저장됨 · 다음 배포 때 반영됩니다");
    }).catch(function (e) {
      say("저장하지 못했습니다(" + e.message + "). 고른 것은 이 브라우저에 남아 있습니다. 아래 의견창에서 로그아웃한 뒤 다시 로그인하면 올라갑니다", true);
    });
  }
  function lists() {
    return D ? Promise.resolve() : Promise.all([json("data/cover_candidates.json"), V.call("/covers")]).then(function (a) {
      IX = {};
      a[0].rows.forEach(function (x, i) { IX[x[0]] = i; });
      P = a[1].picks || {};
      D = a[0];
    });
  }
  function picked(sci) { var p = read(); return sci in p ? p[sci] : P[sci] || ""; }

  function panel(d) {
    var my = ++seq, box = document.querySelector("#cvsp .cs");
    box.innerHTML = "";
    say("불러오는 중입니다");
    lists().then(function () {
      var i = IX[d.sci];
      if (i == null) return null;
      return json("data/cover/" + Math.floor(i / D.chunk) + ".json").then(function (a) { return a[i % D.chunk]; });
    }).then(function (c) {
      if (my !== seq) return;
      if (!c) return say("고를 수 있는 iNaturalist 사진이 없습니다");
      var have = (d.photos || []).map(pid);
      // 목록을 받은 뒤 새로 배포되면 줄이 어긋나 다른 종 사진이 나올 수 있다
      if (!c.some(function (x) { return have.indexOf(x[0]) >= 0; })) { D = null; return say("사진 목록이 바뀌었습니다. 새로고침한 뒤 다시 열어 주세요", true); }
      var base = c[0][0], cur = have[0];
      var draw = function () {
        var pk = picked(d.sci), sel = pk === "ok" ? base : pk;
        box.innerHTML = c.map(function (x) {
          var u = x[1].indexOf("http") === 0 ? x[1] : D.s3 + x[0] + "/" + x[1];
          return '<div class="c' + (x[0] === cur ? " cur" : "") + (x[0] === sel ? " sel" : "") + '"><button type="button" data-id="' + esc(x[0]) + '" aria-pressed="' + (x[0] === sel) + '" aria-label="이 사진을 대표로"><img loading="lazy" src="' + esc(u) + '" alt=""></button>' +
            "<span>" + (x[0] === cur ? "지금 대표" : x[2] === "c" ? "큐레이터" : "관찰") + '</span><a href="https://www.inaturalist.org/photos/' + esc(x[0]) + '" target="_blank" rel="noopener" title="iNaturalist 원본">↗</a></div>';
        }).join("");
      };
      box.onclick = function (e) {
        var b = e.target.closest("button[data-id]");
        if (!b) return;
        var v = b.dataset.id === base ? "ok" : b.dataset.id, o = read();
        if (picked(d.sci) === v) v = "";  // 고른 사진을 다시 누르면 취소
        o[d.sci] = v; write(o); P[d.sci] = v;
        draw(); flush();
      };
      draw();
      say("누르면 대표 사진으로 저장됩니다. 다시 누르면 취소됩니다");
    }).catch(function (e) { if (my === seq) say("불러오지 못했습니다: " + e.message, true); });
  }

  // 종 문서를 그릴 때마다 sp.js 가 부른다. 펼친 채 다음 종으로 넘어가면 펼친 상태를 잇는다
  window.VCover = function (d) {
    var old = document.getElementById("cvsp"), at = document.querySelector("#main .galwrap, #main .nophoto");
    if (old) old.remove();
    if (!at) return;
    at.insertAdjacentHTML("afterend", '<div id="cvsp"><div class="bar"><button type="button" aria-expanded="' + open + '">대표 사진 고르기</button><span class="msg" role="status"></span></div><div class="cs"></div></div>');
    document.querySelector("#cvsp .bar button").onclick = function () {
      open = !open; this.setAttribute("aria-expanded", open);
      if (open) panel(d); else { seq++; document.querySelector("#cvsp .cs").innerHTML = ""; say(""); }
    };
    if (open) panel(d);
    flush();
  };
})();
