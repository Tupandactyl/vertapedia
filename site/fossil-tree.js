// 공룡·익룡 분기도: 분류 체계(PBDB)에 따른 배치 + 속마다 산 시대 막대. 갈래의 연대는 추정하지 않는다.
(function(){
  var box=document.getElementById('ft'),D,root,level='m',ROW=20,S='http://www.w3.org/2000/svg';
  var esc=function(t){return String(t==null?'':t).replace(/[<>&"]/g,function(c){return{'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;'}[c]})};
  var nm=function(n){return n.k||n.s};
  var tw=function(s,fs){var w=0;for(var i=0;i<s.length;i++)w+=s.charCodeAt(i)>0x1100?fs*.95:fs*.56;return w};
  function prep(n,up){n.up=up;if(!n.c){n.n=1;return}n.n=0;n.c.forEach(function(c){prep(c,n);n.n+=c.n})}
  function gen(n,o){o=o||[];if(!n.c)o.push(n);else n.c.forEach(function(c){gen(c,o)});return o}
  var has=function(n,k){return n.c&&(n[k]||n.c.some(function(c){return has(c,k)}))};
  // 보이는 계통수: 큰 갈래·과로 접는다. 거기 들지 않는 속은 한글 이름이 있는 가장 가까운 무리에 한 줄로 모은다
  function vis(n,top){
    if(!n.c)return{tip:1,n:n};
    if(!top&&n[level])return{tip:1,n:n};
    var k=[],o=[];
    n.c.forEach(function(c){
      if(level==='g'){k.push(vis(c));return}
      if(!c.c||(!c[level]&&!has(c,level))){o=o.concat(gen(c));return}
      var v=vis(c);if(v.more){o=o.concat(v.more);v.more=null}
      k.push(v)});
    if(level!=='g'&&!k.length){n.c.forEach(function(c){k.push({tip:1,n:c})});o=[]}
    if(o.length&&!top&&(!n.k||o.length<3)){
      if(k.length===1){k[0].more=o;return k[0]}
      return{n:n,k:k,more:o}}
    if(o.length)k.push(o.length===1?{tip:1,n:o[0]}:{tip:1,n:n,rest:o});
    return k.length===1&&!top?k[0]:{n:n,k:k};
  }
  // 고른 속만 남긴 계통수
  function prune(n,L){
    if(!n.c)return L.indexOf(n)<0?null:Object.assign({},n);
    var k=n.c.map(function(c){return prune(c,L)}).filter(Boolean);
    return !k.length?null:k.length===1?k[0]:{s:n.s,k:n.k,c:k};
  }
  function draw(){
    var W=Math.max(300,box.clientWidth),sm=W<620,FS=sm?15:13;ROW=sm?42:20;
    var v=vis(root,true),rows=[],deep=0;
    (function lay(v,d){v.d=d;if(v.tip){v.y=rows.length*ROW+(sm?18:ROW/2+4);rows.push(v);if(d>deep)deep=d;return}
      v.k.forEach(function(c){lay(c,d+1)});v.y=(v.k[0].y+v.k[v.k.length-1].y)/2})(v,0);
    var lab=function(r){return r.rest?'그 밖의 '+(r.n.k||r.n.s):nm(r.n)},cnt=function(r){return r.rest?r.rest.length:r.n.c?r.n.n:0};
    var LW=0;rows.forEach(function(r){LW=Math.max(LW,tw(lab(r),FS)+(cnt(r)?tw(' '+cnt(r),11)+4:0))});
    LW=Math.min(LW+16,sm?W*.36:230);
    var CW=Math.round(sm?W*.36:Math.min(430,W*.38)),X1=Math.round(W-CW-LW-6),X0=6,step=(X1-X0)/Math.max(1,deep);step=Math.min(step,sm?40:90);
    // 좁은 화면은 이름 밑에 막대를 놓아 이름을 자르지 않는다
    if(sm){step=Math.min(16,W*.27/Math.max(1,deep));LW=W}
    X1=Math.round(X0+step*deep);var CX=sm?X1+6:X1+LW+6;CW=W-CX-2;
    var A=252,B=66,x=function(m){return CX+(A-Math.max(B,Math.min(A,m)))/(A-B)*CW},H=rows.length*ROW+(sm?4:10);
    var clip=function(s,room){if(tw(s,FS)<=room)return s;while(s.length>1&&tw(s+'…',FS)>room)s=s.slice(0,-1);return s+'…'};
    var per=D.per.filter(function(p){return p[5]==='period'}),ep=D.per.filter(function(p){return p[5]==='epoch'});
    var ax='<svg class="ftax" width="'+W+'" height="'+(sm?36:52)+'"><rect width="'+W+'" height="60" fill="var(--bg)"/>'+per.map(function(p){var a=x(p[3]),b=x(p[4]);
      return '<rect x="'+a+'" y="2" width="'+(b-a)+'" height="17" fill="'+p[2]+'"/><text x="'+(a+b)/2+'" y="15">'+(tw(p[0],11)<b-a?p[0]:p[0].slice(0,9))+'</text>'}).join('')+
      (sm?'':ep.map(function(p){var a=x(p[3]),b=x(p[4]);return '<rect x="'+a+'" y="20" width="'+(b-a)+'" height="15" fill="'+p[2]+'"/>'+(b-a>24?'<text x="'+(a+b)/2+'" y="31.5" style="font-weight:400">'+p[0]+'</text>':'')}).join(''))+
      [250,200,150,100].concat(sm?[]:[225,175,125,75]).map(function(m){return '<text class="tk" x="'+Math.max(CX+9,x(m))+'" y="'+(sm?31:47)+'">'+m+'</text>'}).join('')+
      (CX<90?'':'<text class="tk" style="text-anchor:start" x="'+X0+'" y="'+(sm?31:47)+'">'+'백만 년 전</text>')+'</svg>';
    var g=[251.9,201.4,143.1,66].map(function(m){return '<line class="gd" x1="'+x(m)+'" x2="'+x(m)+'" y1="0" y2="'+H+'"/>'}).join('');
    var br='',nd=[],id=0,N={},R={};
    (function e(v,px){var nx=v.tip?X1:X0+step*v.d;br+='M'+px.toFixed(1)+' '+v.y+'H'+nx.toFixed(1);if(v.tip)return;
      br+='M'+nx.toFixed(1)+' '+v.k[0].y+'V'+v.k[v.k.length-1].y;
      if(v.n!==root)nd.push({v:v,x:nx});v.k.forEach(function(c){e(c,nx)})})(v,X0);
    // 이름은 큰 무리부터, 겹치지 않는 자리에만(나머지는 점에 마우스를 올리면 보인다)
    var used=[],lb='';
    nd.sort(function(a,b){return !!b.v.n.k-!!a.v.n.k||b.v.n.n-a.v.n.n});
    nd.forEach(function(q){var t=nm(q.v.n),w=tw(t,11),y=q.v.y-4,a=q.x+4,i=++id;N[i]=q.v.n;
      lb+='<circle class="nd" data-i="'+i+'" cx="'+q.x.toFixed(1)+'" cy="'+q.v.y+'" r="'+(sm?4:3.3)+'"><title>'+esc(nm(q.v.n)+' ('+q.v.n.s+') '+q.v.n.n+'속')+'</title></circle>';
      if((sm&&!q.v.n.k)||a+w>X1-2||used.some(function(u){return a<u[1]+4&&a+w>u[0]-4&&Math.abs(u[2]-y)<12}))return;
      used.push([a,a+w,y]);lb+='<text class="nl" data-i="'+i+'" x="'+a.toFixed(1)+'" y="'+y+'">'+esc(t)+'</text>'});
    var rs=rows.map(function(r){var n=r.n,i=++id,c=r.rest?(R[id]=r.rest).length:cnt(r),y=r.y,L=lab(r),ci=c?' <tspan class="n">'+c+'</tspan>':'';N[i]=n;
      var by=sm?y+15:y,gs=r.rest||(n.c?gen(n):[n]),b='';
      gs=gs.filter(function(q){return q.a});
      if(!n.c)b=gs.map(function(q){return '<rect class="bar" x="'+x(q.a).toFixed(1)+'" y="'+(by-3.5)+'" width="'+Math.max(2,x(q.b)-x(q.a)).toFixed(1)+'" height="7"/>'}).join('');
      else if(gs.length){var a0=Math.max.apply(null,gs.map(function(q){return q.a})),b0=Math.min.apply(null,gs.map(function(q){return q.b}));
        b='<rect class="rg" x="'+x(a0).toFixed(1)+'" y="'+(by-5)+'" width="'+Math.max(2,x(b0)-x(a0)).toFixed(1)+'" height="10"/>';
        // 산 시대별 속 수에 따라 진하게(500만 년 칸)
        var bins=[],mx=0;for(var m=A;m>B;m-=5){var k=gs.filter(function(q){return q.a>m-5&&q.b<m}).length;bins.push([m,k]);mx=Math.max(mx,k)}
        b+=bins.filter(function(q){return q[1]}).map(function(q){var s=Math.min(q[0],a0),t=Math.max(q[0]-5,b0);return s>t?'<rect class="dn" style="opacity:'+(.12+.75*q[1]/mx).toFixed(2)+'" x="'+x(s).toFixed(1)+'" y="'+(by-5)+'" width="'+(x(t)-x(s)+.3).toFixed(1)+'" height="10"/>':''}).join('')}
      var tt=(r.rest?L+' '+c+'속':nm(n)+' ('+n.s+')'+(n.c?' '+n.n+'속':''))+(gs.length?' · '+Math.max.apply(null,gs.map(function(q){return q.a})).toFixed(1)+'~'+Math.min.apply(null,gs.map(function(q){return q.b})).toFixed(1)+' 백만 년 전':' · 시대 자료 없음');
      var room=(sm?W-X1:LW)-10-(c?tw(' '+c,11)+4:0),inn='<rect class="hb" x="'+X1+'" y="'+(y-(sm?14:ROW/2))+'" width="'+(W-X1)+'" height="'+ROW+'"/><text x="'+(X1+6)+'" y="'+(y+4.5)+'">'+esc(clip(L,room))+ci+'</text>'+b+'<title>'+esc(tt)+'</title>';
      return n.c?'<g class="rw g'+(r.rest?' o':'')+'" data-i="'+i+'"'+(r.rest?' data-r="1"':'')+'>'+inn+'</g>':'<a class="rw" href="genus/'+n.s+'.html">'+inn+'</a>'}).join('');
    var top=root;while(top.up)top=top.up;
    var cr=[],q=root;while(q){cr.unshift(q);q=q.up}
    cr=cr.filter(function(c){return c.k||c===root});
    box.innerHTML='<div class="ftbar"><div class="ftseg" role="group" aria-label="무리">'+D.t.map(function(t,i){return '<button type="button" data-t="'+i+'" aria-pressed="'+(t===top)+'">'+esc(t.k)+'</button>'}).join('')+'</div>'+
      '<div class="ftseg" role="group" aria-label="끝 단계">'+[['m','큰 갈래'],['f','과'],['g','속']].map(function(l){return '<button type="button" data-l="'+l[0]+'" aria-pressed="'+(l[0]===level)+'">'+l[1]+'</button>'}).join('')+'</div></div>'+
      '<div class="ftcr">'+cr.map(function(c,i){N['c'+i]=c;return c===root?'<b>'+esc(nm(c))+'</b> '+c.n+'속':'<button type="button" data-c="c'+i+'">'+esc(nm(c))+'</button>'}).join(' › ')+'</div>'+ax+
      '<svg class="ft'+(sm?' sm':'')+'" width="'+W+'" height="'+H+'" role="img" aria-label="'+esc(nm(root))+' 분기도">'+g+'<path class="br" d="'+br+'"/>'+lb+rs+'</svg>'+
      '<p class="ftnote">Paleobiology Database 분류, 일부 수정 (CC BY 4.0) · 국제지질연대층서표</p>';
    var go=function(n,l){root=n;level=l||(n.n<=60||!has2(n)?'g':level==='m'&&deeper(n,'m')?'m':deeper(n,'f')?'f':'g');draw();if(box.getBoundingClientRect().top<0)box.scrollIntoView()};
    var deeper=function(n,k){return n.c.some(function(c){return has(c,k)})},has2=function(n){return deeper(n,'m')||deeper(n,'f')};
    box.querySelectorAll('[data-i]').forEach(function(e){e.onclick=function(){var n=N[e.dataset.i],L=R[e.dataset.i];if(L){var q=prune(n,L);q.k='그 밖의 '+nm(n);prep(q,n);go(q,'g')}else go(n)}});
    box.querySelectorAll('[data-c]').forEach(function(e){e.onclick=function(){go(N[e.dataset.c])}});
    box.querySelectorAll('[data-t]').forEach(function(e){e.onclick=function(){root=D.t[e.dataset.t];level='m';draw()}});
    box.querySelectorAll('[data-l]').forEach(function(e){e.onclick=function(){level=e.dataset.l;draw()}});
  }
  fetch('data/fossil.tree.json').then(function(r){return r.json()}).then(function(d){D=d;D.t.forEach(function(t){prep(t,null)});root=D.t[0];draw();
    var w=innerWidth;addEventListener('resize',function(){if(innerWidth!==w){w=innerWidth;draw()}})});
})();
