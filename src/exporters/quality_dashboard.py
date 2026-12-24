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
        rec.update(p=float(p), d=0.0 if pd.isna(d) else float(d), Ay="" if pd.isna(t) else t.strftime("%Y-%m"))
        rows.append(rec)
    data = json.dumps({"rows": rows, "dims": list(dims), "actions": f["actions"]}, ensure_ascii=False).replace("<", "\\u003c")
    return TEMPLATE.replace("__FILE__", html.escape(filename)).replace("__DATA__", data)


TEMPLATE = """<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kalite Dashboard</title><style>
body{margin:0;background:#f3f5f8;color:#1f2937;font:14px system-ui,Segoe UI,sans-serif;padding:16px}
h1{margin:0;color:#142d4c;font-size:22px}h2{margin:0 0 10px;font-size:14px;color:#142d4c}
.g{display:grid;gap:12px;margin-top:12px}.k{grid-template-columns:repeat(auto-fit,minmax(180px,1fr))}
.two{grid-template-columns:repeat(auto-fit,minmax(380px,1fr))}
.c{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:14px;overflow:auto}
.v{font-size:30px;font-weight:700;color:#142d4c}.m{color:#6b7280;font-size:12px}
.b{display:grid;grid-template-columns:110px 1fr 70px;gap:8px;align-items:center;margin:6px 0}
.b i{display:block;height:16px;background:#142d4c;border-radius:3px}.b.hot i{background:#c2412d}
select{margin:10px 8px 0 0;padding:6px;border-radius:6px;border:1px solid #cbd5e1;background:#fff}
table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left}
</style></head><body><h1>Üretim Kalite Dashboard</h1><div class="m">__FILE__</div><div id="f"></div>
<div class="g k" id="k"></div><div class="g two" id="ch"></div>
<div class="c g"><h2>Aksiyon planı (tüm veriye göre)</h2><table id="a"></table></div>
<script>
const D=__DATA__,$=i=>document.getElementById(i);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const num=n=>Math.round(n).toLocaleString('tr-TR'),pct=n=>'%'+n.toFixed(2).replace('.',',');
D.dims.forEach(k=>{const s=document.createElement('select');s.dataset.k=k;s.onchange=draw;
s.innerHTML='<option value="">'+esc(k)+': tümü</option>'+[...new Set(D.rows.map(r=>r[k]))].sort().map(v=>'<option>'+esc(v)+'</option>').join('');$('f').append(s)});
function group(rows,key){const g={};rows.forEach(r=>{const x=g[key(r)]||(g[key(r)]={p:0,d:0});x.p+=r.p;x.d+=r.d});return Object.entries(g)}
function bars(title,items,fmt,hot){const max=Math.max(...items.map(i=>i[1]),0.0001);return '<div class="c"><h2>'+title+'</h2>'+items.map((i,n)=>
'<div class="b'+(hot&&n==0?' hot':'')+'"><span>'+esc(i[0])+'</span><span><i style="width:'+i[1]/max*100+'%"></i></span><span>'+fmt(i[1])+'</span></div>').join('')+'</div>'}
function draw(){const sel=[...document.querySelectorAll('select')].filter(s=>s.value);
const R=D.rows.filter(r=>sel.every(s=>r[s.dataset.k]===s.value));const P=R.reduce((a,r)=>a+r.p,0),Q=R.reduce((a,r)=>a+r.d,0);
$('k').innerHTML=[['Üretim',num(P)],['Hatalı adet',num(Q)],['Hata oranı',P?pct(Q/P*100):'-'],['Kayıt',num(R.length)]].map(x=>'<div class="c"><div class="m">'+x[0]+'</div><div class="v">'+x[1]+'</div></div>').join('');
if(!R.length){$('ch').innerHTML='<div class="c">Bu filtrede kayıt yok.</div>';return}
const rate=key=>group(R,key).map(([k,x])=>[k,x.d/x.p*100]).sort((a,b)=>b[1]-a[1]);
let h=bars('Makine + vardiya: en yüksek hata oranları',rate(r=>r.Makine+' / '+r.Vardiya).slice(0,6),pct,true);
h+=bars('Makineye göre hata oranı',rate(r=>r.Makine),pct,true);
if(D.dims.includes('Ürün'))h+=bars('Ürüne göre hata oranı',rate(r=>r['Ürün']),pct,true);
if(D.dims.includes('Hata türü'))h+=bars('Pareto: hata türüne göre hatalı adet',group(R,r=>r['Hata türü']).map(([k,x])=>[k,x.d]).filter(i=>i[1]>0).sort((a,b)=>b[1]-a[1]),num,false);
if(R[0].Ay)h+=bars('Aylık hata oranı',rate(r=>r.Ay).sort((a,b)=>a[0].localeCompare(b[0])),pct,false);
$('ch').innerHTML=h}
$('a').innerHTML='<tr><th>Öncelik</th><th>Aksiyon</th><th>Beklenen etki</th><th>Sorumlu</th></tr>'+D.actions.map(a=>'<tr>'+a.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('');
draw();
</script></body></html>"""
