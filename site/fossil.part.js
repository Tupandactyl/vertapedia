
// ── 공룡·익룡 속 문서(build_fossil.py 가 sp.js 뒤에 붙여 fossil.js 를 만든다) ──
const PERIODS=/*PERIODS*/null,TABS=/*TABS*/null,EPOCHS=/*EPOCHS*/null;
const maK=x=>{const n=Math.round(x*100),r=n%10000;return n>=10000?`${Math.floor(n/10000)}억${r?` ${r}만`:''}`:`${n}만`};
const gPage=(sci,t)=>`<a href="genus/${encodeURIComponent(sci.split(' ')[0])}.html">${t}</a>`;
function crumbsOf(d){const t=TABS[d.fossil.tab],a=[`<a href="fossil.html">${t[1]} <i>${t[1]==='익룡'?'Pterosauria':'Dinosauria'}</i></a>`];
  if(t[1]!==d.fossil.tab)a.push(`<a href="fossil.html#g-${t[0]}">${esc(d.fossil.tab)} <i>${t[0]}</i></a>`);
  if(d.fam)a.push(`${d.fam[1]?esc(d.fam[1])+' ':''}<i>${esc(d.fam[0])}</i>`);return a}
function chipsOf(d){const f=d.fossil,c=[];
  if(f.epoch.length)c.push(`<span class="chip">${esc(f.epoch.length>1?f.epoch[0]+'–'+f.epoch[f.epoch.length-1]:f.epoch[0])}</span>`);
  if(f.species.length)c.push(`<span class="chip">${f.species.length}종</span>`);
  if(f.note){const m=/^이명\(synonym\) → (\w+)$/.exec(f.note);c.push(`<span class="chip">${m?`이명 → ${gPage(m[1],`<i>${esc(m[1])}</i>`)}`:esc(f.note)}</span>`)}
  return c}
// 살았던 시대: 보전 현황 칸과 같은 모양. 칸은 층서표의 세(전기·중기·후기), 산 시기에 걸친 칸만 켠다
function ageCard(d){const f=d.fossil;if(!f.age)return '';
  const [a,b]=f.age,on=e=>e[4]>b+.05&&e[5]<a-.05,hit=[];
  const cells=PERIODS.map(p=>{const es=EPOCHS.filter(e=>e[0]===p[0]);
    return `<div class="agep" style="flex:${es.length}"><b>${esc(p[0])}</b><div>${es.map(e=>{const o=on(e);if(o)hit.push(e);return `<span class="ae${o?' on':''}" style="--c:${e[3]}" title="${esc(e[0]+' '+e[1])} · ${maK(e[4])}~${maK(e[5])} 년 전">${esc(e[1])}</span>`}).join('')}</div></div>`}).join('');
  const F=hit[0],L=hit[hit.length-1],one=F===L;
  const ko=!F?'':one?`${F[0]} ${F[1]}`:F[0]===L[0]?`${F[0]} ${F[1]}~${L[1]}`:`${F[0]} ${F[1]}~${L[0]} ${L[1]}`,en=!F?'':one?F[2]:`${F[2]} – ${L[2]}`;
  return `<div class="card iucncard agecard"><h3 class="iucnh">살았던 시대 <span>Geological age</span></h3>
    <div class="agescale" role="img" aria-label="${esc(ko)}, ${maK(a)}~${maK(b)} 년 전">${cells}</div>
    <p class="iucnname">${F?`<span class="dot" style="background:${F[3]}"></span><b>${esc(ko)}</b> <i>${esc(en)}</i>`:''}</p>
    <p class="agema">${maK(a)}~${maK(b)} 년 전</p>
    ${f.stages.length?`<p class="stg">${f.stages.map(s=>`<span><i style="background:${s[1]}"></i>${esc(s[0])}</span>`).join('')}</p>`:''}
    <small class="iucnsrc">Paleobiology Database · 국제지질연대층서표 한글판</small></div>`}
const auYear=s=>s?` <span class="src">${esc(s)}</span>`:'';
function spCard(d){const f=d.fossil;
  if(f.species.length)return `<div class="card"><h3>종 <span class="src">${f.species.length}종</span></h3><ul class="fsp">${f.species.map(s=>`<li><b>${esc(s.ko)}</b>${s.type?' <span class="ty">모식종</span>':''}<br><i>${esc(s.sci)}</i>${auYear(s.author)}${s.syn.length?`<details><summary>이명 ${s.syn.length}개</summary><ul class="syn">${s.syn.map(n=>`<li><i>${esc(n[0])}</i>${auYear(n[1])}</li>`).join('')}</ul></details>`:''}</li>`).join('')}</ul></div>`;
  if(!f.moved.length)return '';
  return `<div class="card"><h3>이 속으로 기재된 종 <span class="src">${f.moved.length}종</span></h3><ul class="fsp">${f.moved.map(s=>`<li><b>${esc(s.ko)}</b><br><i>${esc(s.sci)}</i>${auYear(s.author)}<br><span class="src">${s.rel==='의문명'||s.rel==='무효명'?s.rel:`→ ${s.page&&s.to.split(' ')[0]!==d.sci?gPage(s.to,`<i>${esc(s.to)}</i>`):`<i>${esc(s.to)}</i>`}`}</span></li>`).join('')}</ul><p class="src">Paleobiology Database 기준</p></div>`}
function siteCard(d){const f=d.fossil,n=f.pts.length,u=f.pts.filter(p=>p[4]).length;if(!n)return '';
  const FEW=12,names=f.cc.map(c=>`<span class="nm">${esc(c[0])}</span>`);
  return `<div class="card distcard fsite"><h3>화석 산지<small class="distnames">${names.slice(0,FEW).join(', ')}${names.length>FEW?` 외 ${names.length-FEW}곳`:''}</small></h3>
  <div class="mtabs" role="group" aria-label="지도"><button type="button" data-m="p" aria-pressed="true">${maK(f.ma)} 년 전</button><button type="button" data-m="n" aria-pressed="false">오늘날</button></div>
  <div class="fmap" id="fmap"></div>
  <p class="distleg">${n-u?`<span class="lg"><span class="fd"></span>산출 ${n-u}건</span>`:''}${u?`<span class="lg"><span class="fd un"></span>불확실한 동정(?, cf.) ${u}건</span>`:''}</p>
  ${f.fm.length?`<p class="fms"><b>지층</b> ${f.fm.map(x=>`${esc(x[0])} <span class="src">${x[1]}</span>`).join(' · ')}</p>`:''}
  <p class="src">산지: Paleobiology Database(CC BY 4.0) · 옛 지형: PALEOMAP, Scotese &amp; Wright 2018(CC BY 4.0)</p></div>`}
let FWORLD=null;
function drawSites(d){const f=d.fossil,box=document.getElementById('fmap');if(!box)return;
  const draw=async m=>{const k=m==='p'?2:0;let bg;
    const dots=f.pts.filter(p=>p[k]!=null&&p[k+1]!=null).sort((a,b)=>b[4]-a[4]).map(p=>`<circle class="${p[4]?'un':''}" cx="${(p[k]+180).toFixed(1)}" cy="${(90-p[k+1]).toFixed(1)}" r="1.7"/>`).join('');
    if(m==='p')bg=`<image href="maps/${f.ma}.webp" x="0" y="0" width="360" height="180" preserveAspectRatio="none"/>`;
    else{FWORLD=FWORLD||await fetch('data/world.json').then(r=>r.json());
      bg='<rect class="sea" width="360" height="180"/><path class="land" d="'+FWORLD.features.map(x=>(x.geometry.type==='Polygon'?[x.geometry.coordinates]:x.geometry.coordinates).map(q=>q.map(r=>'M'+r.map(c=>(c[0]+180).toFixed(1)+' '+(90-c[1]).toFixed(1)).join('L')+'Z').join('')).join('')).join('')+'"/>'}
    box.innerHTML=`<svg viewBox="0 0 360 180" role="img" aria-label="${m==='p'?'살았던 때의 지도':'오늘날 지도'} 위의 화석 산지">${bg}${dots}</svg>`};
  const bs=document.querySelectorAll('.mtabs button');
  bs.forEach(b=>b.onclick=()=>{bs.forEach(c=>c.setAttribute('aria-pressed',String(c===b)));draw(b.dataset.m)});draw('p')}
