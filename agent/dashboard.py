"""Her veri için tek dosyalık, filtreli dashboard."""
from __future__ import annotations

import html
import json

from .analyze import scale

MAX_ROWS = 20000


def build_dashboard(r: dict, file_name: str) -> str:
    plan, w = r["plan"], r["frame"]
    shown = w if len(w) <= MAX_ROWS else w.sample(MAX_ROWS, random_state=0).sort_index()
    rows = []
    for rec in shown.to_dict("records"):
        t = rec.pop("_t")
        rec["_t"] = "" if t != t or t is None else t.strftime("%Y-%m-%d")
        rows.append(rec)
    data = json.dumps({"rows": rows, "dims": plan.dims, "kind": plan.kind, "scale": scale(plan), "title": plan.title,
                       "comp": r["composition"]["dim"] if r["composition"] else "", "types": r["types"], "heat": [r["heat"]["a"], r["heat"]["b"]] if r["heat"] else None,
                       "low": plan.lower_is_better, "actions": r["actions"], "warnings": r["warnings"],
                       "note": "" if len(w) <= MAX_ROWS else f"Dashboard {MAX_ROWS} kayıtlık örnek gösteriyor."},
                      ensure_ascii=False).replace("<", "\\u003c")
    return PAGE.replace("__FILE__", html.escape(file_name)).replace("__DATA__", data)


PAGE = r"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Dashboard</title><style>
body{margin:0;background:#eef1f6;color:#1f2937;font:14px system-ui,Segoe UI,sans-serif;padding:16px}
header{background:linear-gradient(120deg,#142d4c,#24568a);color:#fff;border-radius:14px;padding:18px 22px}h1{margin:0;font-size:22px}header div{opacity:.75;font-size:12px}
h2{margin:0 0 4px;font-size:15px;color:#142d4c}.m{color:#6b7280;font-size:12px;margin-bottom:8px}
.g{display:grid;gap:12px;margin-top:12px;grid-template-columns:repeat(12,1fr)}.c{grid-column:span 12;background:#fff;border-radius:12px;padding:16px;box-shadow:0 1px 4px #142d4c18;min-width:0;overflow:auto}
.s3{grid-column:span 3}.s6{grid-column:span 6}@media(max-width:850px){.s3{grid-column:span 6}.s6{grid-column:span 12}}
.kpi{border-top:4px solid #24568a}.v{font-size:28px;font-weight:700;color:#142d4c}
select{margin:12px 8px 0 0;padding:7px 10px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;max-width:220px}
svg{width:100%;height:auto;display:block;font:11px system-ui,sans-serif;fill:#4b5563}
table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left}.heat td,.heat th{text-align:center;border:3px solid #fff}
.b{display:grid;grid-template-columns:130px 1fr 110px;gap:8px;align-items:center;margin:7px 0}.b i{display:block;height:14px;background:#24568a;border-radius:7px}.b.hot i{background:#c2412d}
</style></head><body><header><h1 id="h"></h1><div>__FILE__</div></header><div id="f"></div><div class="g" id="k"></div><div class="g" id="ch"></div>
<div class="g"><div class="c"><h2>Veri uyarıları</h2><ul id="w"></ul></div><div class="c"><h2>Aksiyon planı (tüm veriye göre)</h2><table id="a"></table></div></div>
<script>
const D=__DATA__,$=i=>document.getElementById(i);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const rate=D.kind==='oran'||D.kind==='ikili',f=x=>rate?'%'+x.toFixed(2).replace('.',','):x.toLocaleString('tr-TR',{maximumFractionDigits:Math.abs(x)>=100?0:2});
const sum=(R,k)=>R.reduce((a,r)=>a+r[k],0),val=R=>D.kind==='toplam'?sum(R,'_n'):sum(R,'_n')/sum(R,'_d')*D.scale;
$('h').textContent=D.title+' Dashboard';
D.dims.forEach(k=>{const s=document.createElement('select');s.dataset.k=k;s.onchange=draw;
s.innerHTML='<option value="">'+esc(k)+': tümü</option>'+[...new Set(D.rows.map(r=>r[k]))].sort().map(v=>'<option>'+esc(v)+'</option>').join('');$('f').append(s)});
function group(R,key){const g=new Map();R.forEach(r=>{const k=key(r);if(!g.has(k))g.set(k,[]);g.get(k).push(r)});return [...g].map(([k,x])=>({k,v:val(x),n:x.length,d:sum(x,'_d'),s:sum(x,'_n')}))}
const card=(cls,t,sub,body)=>'<div class="c '+cls+'"><h2>'+esc(t)+'</h2><div class="m">'+sub+'</div>'+body+'</div>';
const svg=(w,h,b)=>'<svg viewBox="0 0 '+w+' '+h+'">'+b+'</svg>';
const line=(p,c,x)=>'<polyline fill="none" stroke="'+c+'" stroke-width="1.8" '+(x||'')+' points="'+p.join(' ')+'"/>';
const txt=(x,y,t,a)=>'<text x="'+x+'" y="'+y+'" text-anchor="'+(a||'middle')+'">'+esc(t)+'</text>';
const dot=(x,y,c,r,t)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'"><title>'+esc(t)+'</title></circle>';
function frame(vals){const W=1100,H=290,L=70,lo=Math.min(0,...vals),hi=Math.max(...vals)*1.08||1,y=v=>H-28-(H-48)*(v-lo)/(hi-lo||1);let s='';
for(let i=0;i<=4;i++){const v=lo+(hi-lo)*i/4;s+='<line x1="'+L+'" x2="'+(W-12)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#e5e7eb"/>'+txt(L-6,y(v)+4,f(v),'end')}return{W,H,L,y,s}}
function control(R){const pts=group(R.filter(r=>r._t),r=>r._t).sort((a,b)=>a.k.localeCompare(b.k));if(pts.length<8)return '';
const c=rate?val(R):pts.reduce((a,p)=>a+p.v,0)/pts.length,mr=pts.slice(1).reduce((a,p,i)=>a+Math.abs(p.v-pts[i].v),0)/(pts.length-1)/1.128,nonneg=pts.every(p=>p.v>=0);
pts.forEach(p=>{const q=c/100,s=rate?Math.sqrt(Math.max(q*(1-q),0)/p.d)*100:mr;p.u=c+3*s;p.l=nonneg?Math.max(0,c-3*s):c-3*s;p.o=p.v>p.u||p.v<p.l});
const F=frame(pts.flatMap(p=>[p.v,p.u,p.l])),x=i=>F.L+(F.W-F.L-16)*i/(pts.length-1),P=k=>pts.map((p,i)=>x(i)+','+F.y(p[k]));
let s=F.s+line(P('u'),'#c2412d','stroke-dasharray="4 3"')+line(P('l'),'#c2412d','stroke-dasharray="4 3"')+line([F.L+','+F.y(c),(F.W-16)+','+F.y(c)],'#16a085')+line(P('v'),'#9db4cf');
pts.forEach((p,i)=>s+=dot(x(i),F.y(p.v),p.o?'#c2412d':'#24568a',p.o?3.6:2,p.k+': '+f(p.v)));
s+=txt(F.L,F.H-8,pts[0].k,'start')+txt(F.W-16,F.H-8,pts[pts.length-1].k,'end');
return card('','Kontrol grafiği (günlük)','Merkez '+f(c)+' · sınır dışı gün: <b>'+pts.filter(p=>p.o).length+'</b> / '+pts.length,svg(F.W,F.H,s))}
function trend(R){const it=group(R.filter(r=>r._t),r=>r._t.slice(0,7)).sort((a,b)=>a.k.localeCompare(b.k));if(it.length<2)return '';
const F=frame(it.map(i=>i.v*1.1)),x=i=>F.L+35+(F.W-F.L-80)*i/(it.length-1);let s=F.s+line(it.map((p,i)=>x(i)+','+F.y(p.v)),'#24568a');
it.forEach((p,i)=>s+=dot(x(i),F.y(p.v),'#142d4c',4,p.k+': '+f(p.v)+' ('+p.n+' kayıt)')+txt(x(i),F.y(p.v)-10,f(p.v))+(it.length<=18||i%3==0?txt(x(i),F.H-8,p.k):''));
return card('','Aylık trend','',svg(F.W,F.H,s))}
function bars(dim,it){const max=Math.max(...it.map(i=>Math.abs(i.v)),1e-9);return card('s6',dim,'Değer (kayıt sayısı)'+(it.length>12?' · ilk 12':''),it.slice(0,12).map((i,n)=>
'<div class="b'+(n==0&&D.low?' hot':'')+'"><span>'+esc(i.k)+'</span><span><i style="width:'+Math.abs(i.v)/max*100+'%"></i></span><span>'+f(i.v)+' ('+i.n+')</span></div>').join(''))}
function pareto(dim,it){it=it.filter(i=>i.s>0).sort((a,b)=>b.s-a.s).slice(0,10);if(it.length<2)return '';const W=1100,H=300,T=it.reduce((a,i)=>a+i.s,0),step=(W-80)/it.length,max=it[0].s*1.2;let s='',c=0,p=[];
it.forEach((i,n)=>{const x=40+n*step,h=(H-55)*i.s/max;c+=i.s/T*100;p.push((x+step/2)+','+(H-35-(H-55)*c/100));s+='<rect x="'+(x+step*.15)+'" y="'+(H-35-h)+'" width="'+step*.7+'" height="'+h+'" rx="3" fill="#24568a"><title>'+esc(i.k)+'</title></rect>'+txt(x+step/2,H-18,String(i.k).slice(0,16))+txt(x+step/2,H-4,i.s.toLocaleString('tr-TR'))});
s+=line(p,'#c2412d');p.forEach(q=>{const[a,b]=q.split(',');s+=dot(a,b,'#c2412d',3.5,'Kümülatif %'+Math.round((H-35-b)/(H-55)*100))});
return card('','Pareto: '+dim,'Sütun: toplam · çizgi: kümülatif pay (ilk 10)',svg(W,H,s))}
function heat(R){if(!D.heat)return '';const a=D.heat[0],b=D.heat[1],A=[...new Set(R.map(r=>r[a]))].sort().slice(0,12),B=[...new Set(R.map(r=>r[b]))].sort().slice(0,8);
const m=new Map(group(R,r=>r[a]+'\u0001'+r[b]).map(i=>[i.k,i.v])),v=[...m.values()],lo=Math.min(...v),hi=Math.max(...v);
return card('','Isı haritası: '+a+' x '+b,'Koyu renk: yüksek değer','<table class="heat"><tr><th></th>'+B.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr>'+A.map(y=>'<tr><th>'+esc(y)+'</th>'+B.map(x=>{const q=m.get(y+'\u0001'+x);if(q===undefined)return '<td>-</td>';const t=hi>lo?(q-lo)/(hi-lo):0;
return '<td style="background:rgba(36,86,138,'+(.06+t*.94)+');color:'+(t>.55?'#fff':'#1f2937')+'">'+f(q)+'</td>'}).join('')+'</tr>').join('')+'</table>')}
function draw(){const sel=[...document.querySelectorAll('select')].filter(s=>s.value),R=D.rows.filter(r=>sel.every(s=>r[s.dataset.k]===s.value));
if(!R.length){$('k').innerHTML='';$('ch').innerHTML=card('','Kayıt yok','Filtreyi değiştir','');return}
const months=new Set(R.filter(r=>r._t).map(r=>r._t.slice(0,7)));
$('k').innerHTML=[[D.title,f(val(R))],['Kayıt',R.length.toLocaleString('tr-TR')],['Tüm veri',f(val(D.rows))],['Dönem (ay)',months.size||'-']].map(x=>'<div class="c s3 kpi"><div class="m">'+esc(x[0])+'</div><div class="v">'+x[1]+'</div></div>').join('');
let h=trend(R)+control(R)+heat(R);D.dims.filter(d=>!D.types.includes(d)).forEach(d=>h+=bars(d,group(R,r=>r[d]).sort((a,b)=>b.v-a.v)));
const P=D.comp||(D.kind==='toplam'&&D.dims[0]);
if(P)h+=pareto(P,group(R.filter(r=>!['(boş)','hata yok','no defect','yok','none'].includes(String(r[P]).toLocaleLowerCase('tr'))),r=>r[P]));$('ch').innerHTML=h}
$('w').innerHTML=D.warnings.concat(D.note?[D.note]:[]).map(x=>'<li>'+esc(x)+'</li>').join('')||'<li>Belirgin bir tutarsızlık bulunmadı.</li>';
$('a').innerHTML='<tr><th>Öncelik</th><th>Aksiyon</th><th>Beklenen etki</th></tr>'+D.actions.map(a=>'<tr>'+a.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('');
draw();
</script></body></html>"""
