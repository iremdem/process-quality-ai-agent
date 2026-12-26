"""Lojistik sunumu ve dashboard'u."""
from __future__ import annotations

import html
import io
import json
import pandas as pd
from pptx import Presentation
from pptx.util import Inches

from .quality_dashboard import TEMPLATE
from .quality_pptx import GREY, NAVY, RED, SOFT, WHITE, _bar, _box, _month, _slide, _table, _text


def build_logistics_pptx(f: dict, filename: str, decisions: list[str]) -> bytes:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    s = prs.slides.add_slide(prs.slide_layouts[6])
    _box(s, 0, 0, 13.333, 7.5, NAVY)
    _box(s, 0.9, 2.3, 1.2, 0.09, RED)
    _text(s, 0.8, 2.6, 11.5, 1.0, "Sevkiyat Gecikme Analizi", 44, WHITE, True)
    _text(s, 0.8, 3.7, 11.5, 0.6, "Bulgular, çözüm önerileri ve gelecek dönem planı", 20, WHITE)
    _text(s, 0.8, 5.8, 11.5, 0.5, f"{filename}  |  {f['records']} kayıt", 13, WHITE)

    s = _slide(prs, f"Sevkiyatlarda gecikme oranı %{f['rate']:.1f}")
    kpis = [("Sevkiyat", str(f["records"])), ("Geciken", str(f["late"])), ("Gecikme oranı", f"%{f['rate']:.1f}")]
    if f["wait"] is not None:
        kpis.append(("Ort. bekleme süresi", f"{f['wait']:.1f}"))
    for i, (label, value) in enumerate(kpis):
        x = 0.6 + i * 3.07
        _box(s, x, 1.9, 2.9, 1.7, SOFT)
        _text(s, x + 0.15, 2.05, 2.6, 0.4, label, 13, GREY)
        _text(s, x + 0.15, 2.5, 2.6, 0.9, value, 32, NAVY, True)
    _text(s, 0.6, 4.3, 12.1, 2.5, f["summary"], 18)

    if f["monthly"]:
        m = f["monthly"][-12:]
        s = _slide(prs, "Aylık gecikme oranı (%)")
        _bar(s, 0.6, 1.7, 12.1, 5.2, [_month(x[0]) for x in m], [x[3] for x in m], "0.0", None)
        rows = [["Ay", "Sevkiyat", "Geciken", "Oran", "Değişim"]]
        for i, x in enumerate(m):
            rows.append([_month(x[0]), x[1], x[2], f"%{x[3]:.1f}", "-" if not i else f"{x[3] - m[i - 1][3]:+.1f} puan"])
        s = _slide(prs, "Ay ay performans")
        _table(s, 0.6, 1.7, [3.2, 2.2, 2.2, 2.2, 2.3], rows, min(0.55, 5.2 / len(rows)), 13)
        _text(s, 0.6, 6.95, 12.1, 0.35, "Aylık kayıt sayısı az olduğunda birkaç puanlık değişim rastlantı olabilir.", 11, GREY)

    for label, items in f["groups"].items():
        items = items[:10]
        title = {"Araç": f["asset_note"], "Trafik": "Trafik durumuna göre gecikme oranı (%)",
                 "Kayıtlı neden": "Kayıtlı nedene göre gecikme oranı (%)"}.get(label, f"{label}: gecikme oranı (%)")
        s = _slide(prs, title)
        _bar(s, 0.6, 1.8, 12.1, 5.1, [a[0] for a in items], [a[2] for a in items], "0.0", 0)

    if f["warnings"]:
        s = _slide(prs, "Karar vermeden önce: veride dikkat edilmesi gerekenler")
        for i, note in enumerate(f["warnings"]):
            _box(s, 0.6, 1.8 + i * 1.55, 12.1, 1.35, SOFT)
            _text(s, 0.8, 2.0 + i * 1.55, 11.7, 1.1, note, 17)

    s = _slide(prs, "Çözüm önerileri ve aksiyon planı")
    _table(s, 0.6, 1.8, [1.5, 5.4, 3.4, 1.8], [["Öncelik", "Aksiyon", "Beklenen etki", "Sorumlu"]] + [list(a) for a in f["actions"]], 1.0, 13)

    s = _slide(prs, "Gelecek dönem planı: 90 gün")
    stages = [("0-30 gün: Veriyi düzelt", ["Gecikme tanımını netleştir", "Neden alanını zorunlu yap", "Haftalık başlangıç oranını kaydet"]),
              ("31-60 gün: Dene", ["Trafik uyarısında rota planı uygula", "Seçili rotalarda çıkış saatini değiştir", "Haftalık sonucu izle"]),
              ("61-90 gün: Yaygınlaştır", ["Önce / sonra karşılaştır", "İşe yarayanı standart yap", "Yeni hedef belirle"])]
    for i, (name, items) in enumerate(stages):
        x = 0.6 + i * 4.1
        _box(s, x, 1.9, 3.9, 0.9, RED if i == 1 else NAVY)
        _text(s, x + 0.15, 2.1, 3.6, 0.5, name, 18, WHITE, True)
        _box(s, x, 2.8, 3.9, 3.6, SOFT)
        for n, item in enumerate(items):
            _text(s, x + 0.15, 3.05 + n * 1.05, 3.6, 0.95, "• " + item, 15)

    for start in range(0, len(decisions), 4):
        s = _slide(prs, "Alınan kararlar")
        for n, note in enumerate(decisions[start:start + 4]):
            note = note.replace("**", "")
            _text(s, 0.6, 1.8 + n * 1.3, 12.1, 1.2, f"{start + n + 1}. {note[:280]}", 15)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def build_logistics_dashboard(df: pd.DataFrame, f: dict, filename: str) -> str:
    w = df.dropna(subset=[f["delay_col"]])
    month = pd.to_datetime(w[f["date_col"]], errors="coerce").dt.strftime("%Y-%m") if f["date_col"] else None
    rows = []
    for i, r in w.iterrows():
        rec = {k: ("(boş)" if pd.isna(r[c]) else str(r[c])) for k, c in f["cols"].items()}
        rec["late"] = int(r[f["delay_col"]])
        rec["Ay"] = "" if month is None or pd.isna(month[i]) else month[i]
        rows.append(rec)
    data = json.dumps({"rows": rows, "dims": list(f["cols"]), "actions": f["actions"], "warnings": f["warnings"]},
                      ensure_ascii=False).replace("<", "\\u003c")
    style = TEMPLATE[TEMPLATE.index("<style>"):TEMPLATE.index("</style>") + 8]
    return PAGE.replace("__STYLE__", style).replace("__FILE__", html.escape(filename)).replace("__DATA__", data)


PAGE = """<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sevkiyat Dashboard</title>__STYLE__</head><body><header><h1>Sevkiyat Gecikme Dashboard</h1><div>__FILE__</div></header><div id="f"></div>
<div class="g" id="k"></div><div class="g" id="ch"></div>
<div class="g"><div class="c"><h2>Veri uyarıları</h2><ul id="w"></ul></div><div class="c"><h2>Aksiyon planı (tüm veriye göre)</h2><table id="a"></table></div></div>
<script>
const D=__DATA__,$=i=>document.getElementById(i);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const pct=n=>'%'+n.toFixed(1).replace('.',',');
D.dims.forEach(k=>{const s=document.createElement('select');s.dataset.k=k;s.onchange=draw;
s.innerHTML='<option value="">'+esc(k)+': tümü</option>'+[...new Set(D.rows.map(r=>r[k]))].sort().map(v=>'<option>'+esc(v)+'</option>').join('');$('f').append(s)});
function rates(R,k){const g={};R.forEach(r=>{const x=g[r[k]]||(g[r[k]]=[0,0]);x[0]++;x[1]+=r.late});return Object.entries(g).map(([n,x])=>[n,x[1]/x[0]*100,x[0]])}
function bars(title,it){return '<div class="c s6"><h2>'+esc(title)+'</h2><div class="m">Gecikme oranı (kayıt sayısı)</div>'+it.map(i=>
'<div class="b"><span>'+esc(i[0])+'</span><span><i style="width:'+i[1]+'%"></i></span><span>'+pct(i[1])+' ('+i[2]+')</span></div>').join('')+'</div>'}
function draw(){const sel=[...document.querySelectorAll('select')].filter(s=>s.value);const R=D.rows.filter(r=>sel.every(s=>r[s.dataset.k]===s.value));
const late=R.reduce((a,r)=>a+r.late,0);
$('k').innerHTML=[['Sevkiyat',R.length],['Geciken',late],['Zamanında',R.length-late],['Gecikme oranı',R.length?pct(late/R.length*100):'-']]
.map(x=>'<div class="c s3 kpi"><div class="m">'+x[0]+'</div><div class="v">'+x[1]+'</div></div>').join('');
let h='';if(R.length&&R[0].Ay)h+=bars('Aylık trend',rates(R,'Ay').sort((a,b)=>a[0].localeCompare(b[0]))).replace('s6','');
D.dims.forEach(k=>h+=bars(k,rates(R,k).sort((a,b)=>b[1]-a[1])));$('ch').innerHTML=h||'<div class="c">Bu filtrede kayıt yok.</div>'}
$('w').innerHTML=D.warnings.map(x=>'<li>'+esc(x)+'</li>').join('')||'<li>Belirgin bir tutarsızlık bulunmadı.</li>';
$('a').innerHTML='<tr><th>Öncelik</th><th>Aksiyon</th><th>Beklenen etki</th><th>Sorumlu</th></tr>'+D.actions.map(a=>'<tr>'+a.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('');
draw();
</script></body></html>"""
