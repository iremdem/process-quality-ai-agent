"""Tek dosyalık, dış bağlantısız, filtreli kalite dashboard'u."""
from __future__ import annotations

import html
import json
import pandas as pd


def build_quality_dashboard(df: pd.DataFrame, f: dict, meta: dict, filename: str) -> str:
    c = f["cols"]
    dims = {"Makine": c["machine"], "Vardiya": c["shift"]}
    for label, key in (("Ürün", "product_col"), ("Hata türü", "error_col")):
        if meta.get(key):
            dims[label] = meta[key]
    rows = []
    for _, r in df.iterrows():
        p = pd.to_numeric(r[c["prod"]], errors="coerce")
        d = pd.to_numeric(r[c["def"]], errors="coerce")
        if not p > 0:
            continue
        t = pd.to_datetime(r[meta["date_col"]], errors="coerce") if meta.get("date_col") else pd.NaT
        rec = {k: str(r[v]) for k, v in dims.items()}
        rec.update(p=float(p), d=0.0 if pd.isna(d) else float(d), Ay="" if pd.isna(t) else t.strftime("%Y-%m"),
                   G="" if pd.isna(t) else t.strftime("%Y-%m-%d"))
        rows.append(rec)
    data = json.dumps({"rows": rows, "dims": list(dims), "actions": f["actions"]}, ensure_ascii=False).replace("<", "\\u003c")
    return TEMPLATE.replace("__FILE__", html.escape(filename)).replace("__DATA__", data)


TEMPLATE = """<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kalite Dashboard</title><style>
body{margin:0;background:#eef1f6;color:#1f2937;font:14px system-ui,Segoe UI,sans-serif;padding:16px}
header{background:linear-gradient(120deg,#142d4c,#24568a);color:#fff;border-radius:14px;padding:18px 22px}
h1{margin:0;font-size:22px}header div{opacity:.75;font-size:12px}h2{margin:0 0 4px;font-size:15px;color:#142d4c}
.g{display:grid;gap:12px;margin-top:12px;grid-template-columns:repeat(12,1fr)}
.c{grid-column:span 12;background:#fff;border-radius:12px;padding:16px;box-shadow:0 1px 4px #142d4c18;min-width:0;overflow:auto}
.s3{grid-column:span 3}.s5{grid-column:span 5}.s6{grid-column:span 6}.s7{grid-column:span 7}
@media(max-width:850px){.s3{grid-column:span 6}.s5,.s6,.s7{grid-column:span 12}}
.kpi{border-top:4px solid #24568a}.kpi.bad{border-top-color:#c2412d}.v{font-size:30px;font-weight:700;color:#142d4c}.m{color:#6b7280;font-size:12px;margin-bottom:8px}
select{margin:12px 8px 0 0;padding:7px 10px;border-radius:8px;border:1px solid #cbd5e1;background:#fff}
svg{width:100%;height:auto;display:block;font:11px system-ui,sans-serif;fill:#4b5563}.halo{paint-order:stroke;stroke:#fff;stroke-width:4px;fill:#8f2f20;font-weight:600}
table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left}
.heat td,.heat th{text-align:center;border:3px solid #fff}
.b{display:grid;grid-template-columns:110px 1fr 60px;gap:8px;align-items:center;margin:7px 0}.b i{display:block;height:14px;background:#24568a;border-radius:7px}.b.hot i{background:#c2412d}
.lg div{display:flex;gap:8px;align-items:center;margin:5px 0}.lg i{width:11px;height:11px;border-radius:3px}
</style></head><body><header><h1>Üretim Kalite Dashboard</h1><div>__FILE__</div></header><div id="f"></div>
<div class="g" id="k"></div>
<div class="g"><div class="c"><h2>p-Kontrol grafiği</h2><div class="m">Kırmızı noktalar 3σ sınırları dışında. Ayrıntı için noktanın üzerine gel.
<select id="mode"><option value="G">Günlük</option><option value="K">Kayıt bazlı</option></select></div><div id="spc"></div></div></div>
<div class="g" id="ch"></div>
<div class="g"><div class="c"><h2>Aksiyon planı (tüm veriye göre)</h2><table id="a"></table></div></div>
<script>
const D=__DATA__,$=i=>document.getElementById(i);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const num=n=>Math.round(n).toLocaleString('tr-TR'),pct=n=>'%'+n.toFixed(2).replace('.',',');
const COL=['#142d4c','#24568a','#3b82c4','#7fb2dd','#c2412d','#e08a3c','#6b7280','#16a085'];
const has=k=>D.dims.includes(k);
D.dims.forEach(k=>{const s=document.createElement('select');s.dataset.k=k;s.onchange=draw;
s.innerHTML='<option value="">'+esc(k)+': tümü</option>'+[...new Set(D.rows.map(r=>r[k]))].sort().map(v=>'<option>'+esc(v)+'</option>').join('');$('f').append(s)});
$('mode').onchange=draw;
const sum=(R,k)=>R.reduce((a,r)=>a+r[k],0);
function group(R,key){const g={};R.forEach(r=>{const k=key(r),x=g[k]||(g[k]={p:0,d:0});x.p+=r.p;x.d+=r.d});return Object.entries(g)}
const rates=(R,key)=>group(R,key).map(([k,x])=>[k,x.d/x.p*100]).sort((a,b)=>b[1]-a[1]);
const svg=(w,h,body)=>'<svg viewBox="0 0 '+w+' '+h+'">'+body+'</svg>';
const line=(pts,c,extra)=>'<polyline fill="none" stroke="'+c+'" stroke-width="1.8" '+(extra||'')+' points="'+pts.join(' ')+'"/>';
const txt=(x,y,t,anchor)=>'<text x="'+x+'" y="'+y+'" text-anchor="'+(anchor||'middle')+'">'+esc(t)+'</text>';
const dot=(x,y,c,r,tip)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'"><title>'+esc(tip)+'</title></circle>';
function axis(W,L,y,max){let s='';for(let i=0;i<=4;i++){const v=max*i/4;s+='<line x1="'+L+'" x2="'+(W-10)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#e5e7eb"/>'+txt(L-6,y(v)+4,'%'+v.toFixed(1),'end')}return s}
function control(R){const daily=$('mode').value==='G'&&R[0].G;
const pts=daily?group(R,r=>r.G).sort((a,b)=>a[0].localeCompare(b[0])).map(([k,x])=>({k,p:x.p,d:x.d})):R.map((r,i)=>({k:r.G||('Kayıt '+(i+1)),p:r.p,d:r.d}));
const pb=sum(R,'d')/sum(R,'p');pts.forEach(o=>{const sg=Math.sqrt(pb*(1-pb)/o.p);o.r=o.d/o.p*100;o.u=Math.min(1,pb+3*sg)*100;o.l=Math.max(0,pb-3*sg)*100});
const W=1100,H=300,L=46,max=(Math.max(...pts.map(o=>Math.max(o.r,o.u)))||1)*1.05,x=i=>L+(W-L-14)*(pts.length>1?i/(pts.length-1):.5),y=v=>H-28-(H-42)*v/max;
let s=axis(W,L,y,max)+line(pts.map((o,i)=>x(i)+','+y(o.u)),'#c2412d','stroke-dasharray="4 3"')+line(pts.map((o,i)=>x(i)+','+y(o.l)),'#c2412d','stroke-dasharray="4 3"')+line([L+','+y(pb*100),(W-14)+','+y(pb*100)],'#16a085');
if(daily)s+=line(pts.map((o,i)=>x(i)+','+y(o.r)),'#9db4cf');
pts.forEach((o,i)=>{const out=o.r>o.u||o.r<o.l;s+=dot(x(i),y(o.r),out?'#c2412d':'#24568a',out?3.6:2,o.k+': '+pct(o.r)+' (ÜKS '+pct(o.u)+', AKS '+pct(o.l)+')')});
if(pts[0].k.includes('-'))s+=txt(L,H-8,pts[0].k,'start')+txt(W-14,H-8,pts[pts.length-1].k,'end');
const hi=pts.filter(o=>o.r>o.u).length,lo=pts.filter(o=>o.r<o.l).length;
return '<div class="m">Merkez çizgi '+pct(pb*100)+' · üst sınır dışı: <b>'+hi+'</b> · alt sınır dışı: <b>'+lo+'</b> · toplam nokta: '+pts.length+'</div>'+svg(W,H,s)}
const card=(cls,title,sub,body)=>'<div class="c '+cls+'"><h2>'+title+'</h2><div class="m">'+sub+'</div>'+body+'</div>';
function pareto(R){const it=group(R,r=>r['Hata türü']).map(([k,x])=>[k,x.d]).filter(i=>i[1]>0).sort((a,b)=>b[1]-a[1]);if(!it.length)return 'Hatalı adet yok.';
const W=640,H=300,L=45,T=sum(R,'d'),tot=it.reduce((a,i)=>a+i[1],0),max=it[0][1]*1.15,step=(W-L-45)/it.length,y=v=>H-35-(H-55)*v/max,cy=v=>H-35-(H-55)*v/100;
let s='',c=0,pts=[];it.forEach((i,n)=>{const x=L+n*step;c+=i[1]/tot*100;pts.push((x+step/2)+','+cy(c));
s+='<rect x="'+(x+step*.15)+'" y="'+y(i[1])+'" width="'+step*.7+'" height="'+(H-35-y(i[1]))+'" rx="3" fill="#24568a"><title>'+esc(i[0])+': '+num(i[1])+'</title></rect>'+txt(x+step/2,H-18,i[0].slice(0,14))+txt(x+step/2,H-41,num(i[1])).replace('<text','<text style="fill:#fff"')});
s+=line(pts,'#c2412d');pts.forEach((p,n)=>{const[a,b]=p.split(',');s+=dot(a,b,'#c2412d',3.5,'Kümülatif')+'<text class="halo" text-anchor="middle" x="'+a+'" y="'+(b-9)+'">'+'%'+Math.round(it.slice(0,n+1).reduce((q,i)=>q+i[1],0)/tot*100)+'</text>'});
return svg(W,H,s)}
function donut(R){const it=group(R,r=>r['Hata türü']).map(([k,x])=>[k,x.d]).filter(i=>i[1]>0).sort((a,b)=>b[1]-a[1]),tot=it.reduce((a,i)=>a+i[1],0);if(!tot)return 'Hatalı adet yok.';
let off=25,s='',lg='';it.forEach((i,n)=>{const v=i[1]/tot*100,c=COL[n%COL.length];s+='<circle cx="21" cy="21" r="15.915" fill="none" stroke="'+c+'" stroke-width="7" stroke-dasharray="'+v+' '+(100-v)+'" stroke-dashoffset="'+off+'"><title>'+esc(i[0])+'</title></circle>';off-=v;
lg+='<div><i style="background:'+c+'"></i>'+esc(i[0])+' — %'+v.toFixed(1).replace('.',',')+'</div>'});
return '<div style="max-width:210px;margin:auto">'+svg(42,42,s)+'</div><div class="lg">'+lg+'</div>'}
function trend(R){const it=rates(R,r=>r.Ay).sort((a,b)=>a[0].localeCompare(b[0]));const W=640,H=260,L=46,max=Math.max(...it.map(i=>i[1]))*1.3||1,x=i=>L+25+(W-L-60)*(it.length>1?i/(it.length-1):.5),y=v=>H-28-(H-48)*v/max;
let s=axis(W,L,y,max),p=it.map((i,n)=>x(n)+','+y(i[1]));
s+='<polygon fill="#24568a22" points="'+x(0)+','+y(0)+' '+p.join(' ')+' '+x(it.length-1)+','+y(0)+'"/>'+line(p,'#24568a');
it.forEach((i,n)=>s+=dot(x(n),y(i[1]),'#142d4c',4,i[0]+': '+pct(i[1]))+txt(x(n),y(i[1])-10,pct(i[1]))+txt(x(n),H-8,i[0]));return svg(W,H,s)}
function heat(R){const ms=[...new Set(R.map(r=>r.Makine))].sort(),vs=[...new Set(R.map(r=>r.Vardiya))].sort(),g=Object.fromEntries(rates(R,r=>r.Makine+'|'+r.Vardiya)),a=Object.values(g),lo=Math.min(...a),hi=Math.max(...a);
return '<table class="heat"><tr><th></th>'+vs.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr>'+ms.map(m=>'<tr><th>'+esc(m)+'</th>'+vs.map(v=>{const q=g[m+'|'+v];if(q===undefined)return '<td>-</td>';const t=hi>lo?(q-lo)/(hi-lo):0;
return '<td style="background:rgba(194,65,45,'+(0.06+t*.94)+');color:'+(t>.55?'#fff':'#1f2937')+'">'+pct(q)+'</td>'}).join('')+'</tr>').join('')+'</table>'}
function bars(it){const max=Math.max(...it.map(i=>i[1]),.0001);return it.map((i,n)=>'<div class="b'+(n?'':' hot')+'"><span>'+esc(i[0])+'</span><span><i style="width:'+i[1]/max*100+'%"></i></span><span>'+pct(i[1])+'</span></div>').join('')}
function draw(){const sel=[...document.querySelectorAll('select[data-k]')].filter(s=>s.value);
const R=D.rows.filter(r=>sel.every(s=>r[s.dataset.k]===s.value)),P=sum(R,'p'),Q=sum(R,'d'),all=sum(D.rows,'d')/sum(D.rows,'p');
$('k').innerHTML=[['Üretim',num(P),num(R.length)+' kayıt'],['Hatalı adet',num(Q),P?num(Q/P*1e6)+' PPM':''],['Hata oranı',P?pct(Q/P*100):'-','Tüm veri: '+pct(all*100),P&&Q/P>all+1e-9],['Kalite oranı',P?pct(100-Q/P*100):'-','Hatasız üretim payı']]
.map(x=>'<div class="c s3 kpi'+(x[3]?' bad':'')+'"><div class="m">'+x[0]+'</div><div class="v">'+x[1]+'</div><div class="m">'+x[2]+'</div></div>').join('');
if(!R.length){$('spc').innerHTML=$('ch').innerHTML='Bu filtrede kayıt yok.';return}
$('spc').innerHTML=control(R);
let h=card('s6','Isı haritası: makine x vardiya','Hata oranı; koyu renk yüksek',heat(R));
h+=card('s6','Makineye göre hata oranı','Yüksekten düşüğe',bars(rates(R,r=>r.Makine)));
if(has('Hata türü'))h+=card('s7','Pareto analizi','Sütun: hatalı adet · çizgi: kümülatif pay',pareto(R))+card('s5','Hata türü dağılımı','Hatalı adet içindeki pay',donut(R));
if(R[0].Ay)h+=card(has('Ürün')?'s7':'','Aylık hata oranı trendi','',trend(R));
if(has('Ürün'))h+=card(R[0].Ay?'s5':'','Ürüne göre hata oranı','Yüksekten düşüğe',bars(rates(R,r=>r['Ürün'])));
$('ch').innerHTML=h}
$('a').innerHTML='<tr><th>Öncelik</th><th>Aksiyon</th><th>Beklenen etki</th><th>Sorumlu</th></tr>'+D.actions.map(a=>'<tr>'+a.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('');
draw();
</script></body></html>"""
