// 화면 모드: 자동(기기 설정) · 밝게 · 어둡게. 고른 값은 이 브라우저에 기억한다(localStorage 'vp-theme').
// <head> 맨 앞에서 불러야 깜빡임 없이 적용된다. 머리 메뉴(header nav)에 작은 단추를 붙인다.
// 자바스크립트가 도는 브라우저 표시: 종 문서의 검색엔진용 긴 본문(.seo-more)은 sp.js 가 그리는 화면으로 곧 바뀌므로 처음부터 숨긴다
document.documentElement.classList.add("js");
(function () {
  var KEY = "vp-theme", MODES = ["auto", "light", "dark"];
  var LABEL = { auto: "◐ 자동", light: "☀ 밝게", dark: "☾ 어둡게" };
  // 언어 전환: 다른 언어판의 같은 문서로 간다(영문판은 저장소 vertapedia-en 이 이 줄을 바꿔 쓴다)
  var OTHER = { url: "https://en.vertapedia.org/", lang: "en", label: "English", title: "영문판으로 보기 (English)" };
  var get = function () { try { return localStorage.getItem(KEY) || "auto"; } catch (e) { return "auto"; } };
  var apply = function (m) {
    if (m === "auto") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", m);
  };
  apply(get());
  document.addEventListener("DOMContentLoaded", function () {
    var nav = document.querySelector("header nav");
    if (!nav) return;
    var b = document.createElement("button");
    b.type = "button";
    b.className = "themetog";
    var show = function () {
      var m = get();
      b.textContent = LABEL[m];
      b.title = "화면 모드: " + LABEL[m].slice(2) + " (누르면 바뀜)";
      b.setAttribute("aria-label", b.title);
    };
    b.onclick = function () {
      var m = MODES[(MODES.indexOf(get()) + 1) % MODES.length];
      try { localStorage.setItem(KEY, m); } catch (e) {}
      apply(m);
      show();
    };
    show();
    nav.appendChild(b);
    // 종 문서는 새로 읽지 않고 주소만 바뀌므로 누르는 때의 주소로 잇는다. 상대 언어판에 없는 페이지는 메인으로
    var a = document.createElement("a"), box = document.getElementById("mnu");
    a.className = "langsw";
    a.lang = a.hreflang = OTHER.lang;
    a.title = OTHER.title;
    a.innerHTML = '<svg viewBox="0 0 20 20" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.4"><circle cx="10" cy="10" r="7.6"/><ellipse cx="10" cy="10" rx="3.4" ry="7.6"/><path d="M2.4 10h15.2"/></g></svg>' + OTHER.label;
    var aim = function () {
      var m = /\/((?:sp|fam)\/[^/]+\.html|region\.html|find\.html)$/.exec(location.pathname);
      a.href = OTHER.url + (m ? m[1] + (m[1] === "region.html" ? location.search : "") : "");
    };
    aim();
    ["pointerdown", "mouseenter", "focus", "click"].forEach(function (e) { a.addEventListener(e, aim); });
    if (box) box.appendChild(a); else nav.insertBefore(a, b);
    // 관리자 메뉴: 의견창에서 관리자로 로그인해 있는 동안만(comments.js 가 이 탭에 두는 'vp-admin') 명칭 기준 옆에 붙인다
    var admMenu = function () {
      var on = false, c = nav.querySelector('a[href="cover.html"]'), rv = nav.querySelector('a[href="review.html"]');
      try { on = sessionStorage.getItem("vp-admin") === "1" && !!sessionStorage.getItem("vtalk-id"); } catch (e) {}
      if (!on) { if (c) c.remove(); return; }
      if (c || !rv) return;
      c = document.createElement("a");
      c.href = "cover.html";
      c.textContent = "대표 사진";
      c.title = "대표 사진 고르기 (관리자)";
      rv.insertAdjacentElement("afterend", c);
    };
    admMenu();
    document.addEventListener("vp-admin", admMenu);
    var st = document.createElement("style");
    st.textContent = ".themetog{font:inherit;font-size:12px;color:var(--muted);background:none;border:0;" +
      "padding:0;cursor:pointer;white-space:nowrap}.themetog:hover{color:var(--ink);text-decoration:underline}" +
      "header nav a.langsw{font-size:12px;color:var(--muted);text-decoration:none;white-space:nowrap}.top nav a.langsw{font-size:13px;color:var(--side-muted)}" +
      "header nav a.langsw:hover{color:var(--ink);text-decoration:underline}.top nav a.langsw:hover{color:var(--side-ink)}" +
      ".langsw svg{width:14px;height:14px;margin-right:4px;vertical-align:-2px}";
    document.head.appendChild(st);
  });
})();
