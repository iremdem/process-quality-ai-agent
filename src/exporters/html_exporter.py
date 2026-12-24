from __future__ import annotations

import json
import math
from typing import Any

import pandas as pd


def _safe_num(val: Any, default: float = 0.0) -> float:
    try:
        num = float(val)
        return default if (math.isnan(num) or math.isinf(num)) else num
    except Exception:
        return default


def _detect_columns(df: pd.DataFrame) -> dict[str, Any]:
    cols = list(df.columns)
    lower_map = {str(c).strip().lower(): c for c in cols}

    def pick(candidates: list[str]) -> str | None:
        for cand in candidates:
            if cand.lower() in lower_map:
                return lower_map[cand.lower()]
        return None

    date_col = pick(["tarih", "date", "timestamp", "zaman", "gun", "ay", "period"])
    if not date_col:
        for c in cols:
            if pd.api.types.is_datetime64_any_dtype(df[c]):
                date_col = c
                break

    num_cols: list[str] = []
    cat_cols: list[str] = []
    for c in cols:
        if c == date_col:
            continue
        series_num = pd.to_numeric(df[c], errors="coerce")
        non_null_ratio = series_num.notna().mean()
        if non_null_ratio >= 0.7 and df[c].nunique(dropna=True) > 2:
            num_cols.append(c)
        else:
            nunique = df[c].nunique(dropna=True)
            if 1 < nunique <= 50:
                cat_cols.append(c)

    primary_num = pick(["uretilen_adet", "produced", "qty", "quantity", "tutar", "ciro", "revenue", "amount", "satis"]) or (num_cols[0] if num_cols else None)
    secondary_num = pick(["hatali_adet", "defects", "defect", "scrap", "fire", "gecikme", "delay"]) or (num_cols[1] if len(num_cols) > 1 else None)

    primary_cat = pick(["hata_turu", "defect_type", "kategori", "category", "urun", "product", "asset_id", "arac", "makine"]) or (cat_cols[0] if cat_cols else None)
    secondary_cat = pick(["makine", "machine", "vardiya", "shift", "traffic", "trafik", "bolge", "region", "durum", "status"]) or (cat_cols[1] if len(cat_cols) > 1 else None)

    return {
        "date_col": date_col,
        "num_cols": num_cols,
        "cat_cols": cat_cols,
        "primary_num": primary_num,
        "secondary_num": secondary_num,
        "primary_cat": primary_cat,
        "secondary_cat": secondary_cat,
    }


def _build_dynamic_payload(result: dict[str, Any], df: pd.DataFrame | None) -> dict[str, Any]:
    summary = result.get("summary") or {}
    kpis = result.get("kpis") or summary.get("kpis") or {}
    findings = result.get("findings") or []
    alerts = result.get("alerts") or result.get("warnings") or []
    actions = result.get("actions") or result.get("recommendations") or []

    if df is None or df.empty:
        return {
            "row_count": 0,
            "kpis": [
                {"label": "Toplam Kayıt", "value": "0", "sub": "Veri bekleniyor", "accent": "navy", "badge": ""},
                {"label": "Ana Metrik", "value": "0", "sub": "—", "accent": "teal", "badge": ""},
                {"label": "Risk / Oran", "value": "%0,00", "sub": "—", "accent": "red", "badge": ""},
                {"label": "Kırılım Sayısı", "value": str(len(findings)), "sub": "Analiz bulgusu", "accent": "amber", "badge": ""},
            ],
            "slicers": [],
            "records": [],
            "pareto": {"title": "Pareto / Konsantrasyon", "labels": [], "values": [], "cum": []},
            "trend": {"title": "Zaman Serisi / SPC", "labels": [], "values": [], "ucl": None, "lcl": None, "mean": None},
            "secondary_bar": {"title": "İkincil Kırılım", "labels": [], "values": []},
            "heatmap": {"title": "Çapraz Yoğunluk Matrisi", "rows": [], "cols": [], "matrix": []},
            "alerts": alerts,
            "actions": actions,
            "findings": findings[:60],
        }

    meta = _detect_columns(df)
    p_num = meta["primary_num"]
    s_num = meta["secondary_num"]
    p_cat = meta["primary_cat"]
    s_cat = meta["secondary_cat"]
    d_col = meta["date_col"]

    # İstemci tarafında dilimleyicilerin (slicer) gerçek çalışması için hafif kayıt dizisi
    keep_cols = [c for c in [d_col, p_cat, s_cat, p_num, s_num] if c is not None]
    keep_cols = list(dict.fromkeys(keep_cols))
    sample_df = df[keep_cols].head(1500).copy()

    records: list[dict[str, Any]] = []
    for _, row in sample_df.iterrows():
        rec: dict[str, Any] = {}
        if d_col:
            dt = pd.to_datetime(row[d_col], errors="coerce")
            rec["_d"] = dt.strftime("%Y-%m-%d") if pd.notna(dt) else str(row[d_col])
        if p_cat:
            rec["_c1"] = str(row[p_cat]) if pd.notna(row[p_cat]) else "Belirsiz"
        if s_cat:
            rec["_c2"] = str(row[s_cat]) if pd.notna(row[s_cat]) else "Belirsiz"
        rec["_n1"] = _safe_num(row[p_num], 1.0) if p_num else 1.0
        rec["_n2"] = _safe_num(row[s_num], 0.0) if s_num else 0.0
        records.append(rec)

    total_n1 = sum(r["_n1"] for r in records)
    total_n2 = sum(r["_n2"] for r in records)
    ratio = (total_n2 / total_n1 * 100.0) if total_n1 else 0.0

    kpi_cards = [
        {
            "label": "Toplam Kayıt",
            "value": f"{len(df):,}".replace(",", "."),
            "sub": f"{len(meta['num_cols'])} sayısal • {len(meta['cat_cols'])} boyut",
            "accent": "navy",
            "badge": "CANLI",
        },
        {
            "label": p_num or "Ana Toplam",
            "value": f"{total_n1:,.0f}".replace(",", "."),
            "sub": "Filtrelenebilir toplam hacim",
            "accent": "teal",
            "badge": "",
        },
        {
            "label": f"{s_num} / {p_num} Oranı" if (p_num and s_num) else "İkincil Toplam",
            "value": f"%{ratio:.2f}".replace(".", ",") if (p_num and s_num) else f"{total_n2:,.0f}".replace(",", "."),
            "sub": f"Toplam {s_num}: {total_n2:,.0f}".replace(",", ".") if s_num else "İkinci metrik yok",
            "accent": "red" if ratio >= 10 else "amber",
            "badge": "KRİTİK" if ratio >= 15 else ("İZLE" if ratio >= 5 else "NORMAL"),
        },
        {
            "label": "Proaktif Bulgu",
            "value": str(len(findings) or len(alerts)),
            "sub": f"{len(alerts)} uyarı • {len(actions)} aksiyon",
            "accent": "amber",
            "badge": "AI",
        },
    ]

    # İlk iki kategori kolonu için dinamik slicer listeleri
    slicers = []
    if p_cat:
        vals = sorted({r["_c1"] for r in records})[:15]
        slicers.append({"key": "_c1", "label": p_cat, "options": vals})
    if s_cat:
        vals = sorted({r["_c2"] for r in records})[:12]
        slicers.append({"key": "_c2", "label": s_cat, "options": vals})

    # Otomatik uyarı & aksiyon fallback'i (alan bağımsız)
    if not alerts:
        alerts = [
            {
                "level": "KRİTİK" if ratio >= 10 else "BİLGİ",
                "title": f"{p_cat or 'Ana Boyut'} Sapma Taraması",
                "detail": f"Yüklenen veri setinde {len(df)} kayıt incelendi; oran %{ratio:.2f}. En yüksek katkıyı veren ilk kategorileri kontrol edin.",
            },
            {
                "level": "VERİ HİJYENİ",
                "title": "Eksik & Aykırı Değer Kontrolü",
                "detail": f"Toplam {int(df.isna().sum().sum())} boş hücre tespit edildi. Rapor öncesi zorunlu kolonları doğrulayın.",
            },
        ]
    if not actions:
        actions = [
            f"Pareto grafiğinde ilk %80'e giren {p_cat or 'kategoriler'} için kök neden analizi başlatın.",
            f"SPC / zaman serisinde kontrol sınırını aşan dönemleri {s_cat or 'alt kırılımlar'} ile çaprazlayın.",
            "Aksiyon listesini tamamlayıp sunum modunda PDF/Yazdır ile paylaşın.",
        ]

    return {
        "row_count": len(df),
        "has_date": bool(d_col),
        "has_secondary_num": bool(s_num),
        "primary_cat_label": p_cat or "Kategori",
        "secondary_cat_label": s_cat or "Alt Kırılım",
        "primary_num_label": p_num or "Değer",
        "secondary_num_label": s_num or "İkincil Değer",
        "kpis": kpi_cards,
        "slicers": slicers,
        "records": records,
        "alerts": alerts,
        "actions": actions,
        "findings": findings[:60],
    }


def build_html_report(
    result: dict[str, Any] | None = None,
    df: pd.DataFrame | None = None,
    filename: str = "Analiz_Raporu.xlsx",
    run_id: str = "live-run",
    domain: str = "universal_analytics",
    embed_mode: bool = False,
) -> str:
    payload = _build_dynamic_payload(result or {}, df)
    payload_json = json.dumps(payload, ensure_ascii=False)

    toolbar_html = "" if embed_mode else """
      <button onclick="window.print()" class="px-3 py-1.5 rounded-lg bg-white/15 hover:bg-white/25 text-xs font-semibold border border-white/20 cursor-pointer">
        PDF / Yazdır
      </button>
    """

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Proaktif Analitik Paneli — {filename}</title>
<script src="https://cdn.tailwindcss.com"></script>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<script>
tailwind.config = {{
  theme: {{
    extend: {{
      fontFamily: {{ sans: ['Inter', 'sans-serif'] }},
      colors: {{ pbi: {{ navy: '#1B365D', slate: '#4A607A', bg: '#F3F4F6', border: '#E5E7EB', red: '#C0392B', teal: '#16A085', amber: '#D97706' }} }}
    }}
  }}
}}
</script>
<style>
body {{ background: #F3F4F6; color: #1F2937; font-family: 'Inter', sans-serif; }}
.pbi-card {{ background: #FFF; border: 1px solid #E5E7EB; border-radius: 0.75rem; box-shadow: 0 1px 3px rgba(0,0,0,0.04); }}
.tab-btn.active {{ color: #1B365D; font-weight: 700; border-bottom: 3px solid #1B365D; }}
.slicer-btn.active {{ background: #1B365D; color: #FFF; border-color: #1B365D; font-weight: 600; }}
@media print {{ .no-print {{ display: none !important; }} body {{ background: #FFF; }} .pbi-card {{ break-inside: avoid; }} }}
</style>
</head>
<body class="min-h-screen flex flex-col">
<header class="bg-pbi-navy text-white shadow-md">
  <div class="max-w-[1600px] mx-auto px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
    <div>
      <h1 class="text-lg font-bold tracking-tight">Proaktif Analitik &amp; Karar Destek Paneli</h1>
      <p class="text-xs text-blue-100/85">{filename} &bull; Run: {run_id} &bull; Alan: {domain} &bull; {payload["row_count"]:,} kayıt</p>
    </div>
    <div class="flex items-center gap-2 no-print">
      <span class="px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-500/20 text-emerald-100 border border-emerald-400/30">Dinamik Şema Aktif</span>
      <button onclick="resetAll()" class="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-semibold border border-white/20 cursor-pointer">Filtreleri Sıfırla</button>
      {toolbar_html}
    </div>
  </div>
</header>

<div class="bg-white border-b border-pbi-border no-print">
  <div class="max-w-[1600px] mx-auto px-5">
    <div class="flex items-center gap-6 overflow-x-auto border-b border-gray-100">
      <button class="tab-btn active py-3 text-sm whitespace-nowrap cursor-pointer" onclick="switchTab('overview', this)">Genel Bakış (KPI)</button>
      <button class="tab-btn py-3 text-sm text-gray-500 whitespace-nowrap cursor-pointer" onclick="switchTab('alerts', this)">Proaktif AI Uyarılar &amp; Aksiyon</button>
      <button class="tab-btn py-3 text-sm text-gray-500 whitespace-nowrap cursor-pointer" onclick="switchTab('matrix', this)">Çapraz Matris &amp; Bulgular</button>
    </div>
    <div id="slicerBar" class="py-2.5 flex flex-wrap items-center gap-4 text-xs"></div>
  </div>
</div>

<main class="max-w-[1600px] w-full mx-auto px-5 py-5 space-y-5 flex-1">
  <div id="kpiGrid" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"></div>

  <section id="sec-overview" class="space-y-5">
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div class="pbi-card p-5 lg:col-span-7">
        <div class="flex items-center justify-between mb-2">
          <div>
            <h2 id="paretoTitle" class="text-sm font-bold text-pbi-navy">Pareto &amp; %80 Kümülatif Etki</h2>
            <p class="text-xs text-gray-500">Çubuğa tıklayarak filtreleyebilirsiniz</p>
          </div>
          <span class="text-[11px] font-semibold px-2 py-0.5 rounded bg-red-50 text-pbi-red border border-red-200">80/20</span>
        </div>
        <div class="h-[290px]"><canvas id="paretoChart"></canvas></div>
      </div>
      <div class="pbi-card p-5 lg:col-span-5">
        <div class="mb-2">
          <h2 id="secBarTitle" class="text-sm font-bold text-pbi-navy">Alt Kırılım Dağılımı</h2>
          <p class="text-xs text-gray-500">Seçili filtrelere göre anlık güncellenir</p>
        </div>
        <div class="h-[290px]"><canvas id="secBarChart"></canvas></div>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div class="pbi-card p-5 lg:col-span-8">
        <div class="mb-2">
          <h2 id="trendTitle" class="text-sm font-bold text-pbi-navy">Trend &amp; Kontrol Sınırları (SPC)</h2>
          <p id="trendSub" class="text-xs text-gray-500">Zaman bazlı değişim ve ±3σ kontrol bandı</p>
        </div>
        <div class="h-[260px]"><canvas id="trendChart"></canvas></div>
      </div>
      <div class="pbi-card p-5 lg:col-span-4 flex flex-col justify-between bg-gradient-to-br from-white to-slate-50">
        <div>
          <h2 class="text-sm font-bold text-pbi-navy mb-2">Akıllı Yönetici Özeti</h2>
          <div id="smartBox" class="text-xs text-gray-700 space-y-2.5 leading-relaxed"></div>
        </div>
        <button onclick="document.querySelectorAll('.tab-btn')[1].click()" class="mt-4 w-full py-2 rounded-lg bg-pbi-navy text-white text-xs font-semibold cursor-pointer">
          Uyarılar &amp; Aksiyon Planına Git →
        </button>
      </div>
    </div>
  </section>

  <section id="sec-alerts" class="hidden space-y-5">
    <div id="alertsGrid" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4"></div>
    <div class="pbi-card p-5">
      <div class="flex items-center justify-between mb-3">
        <h2 class="text-base font-bold text-pbi-navy">Aksiyon Kontrol Listesi</h2>
        <span id="chkProg" class="text-xs font-bold text-pbi-navy">0%</span>
      </div>
      <div id="actionsGrid" class="grid grid-cols-1 md:grid-cols-2 gap-3"></div>
    </div>
  </section>

  <section id="sec-matrix" class="hidden space-y-5">
    <div class="pbi-card p-5 overflow-x-auto">
      <h2 id="matrixTitle" class="text-sm font-bold text-pbi-navy mb-3">Çapraz Yoğunluk Matrisi</h2>
      <div id="matrixBox" class="text-xs"></div>
    </div>
    <div class="pbi-card p-5 overflow-x-auto">
      <h2 class="text-sm font-bold text-pbi-navy mb-3">Analiz Bulguları</h2>
      <div id="findingsBox" class="text-xs"></div>
    </div>
  </section>
</main>

<script>
const P = {payload_json};
const filters = {{ _c1: 'ALL', _c2: 'ALL' }};
let charts = {{}};

function resetAll() {{
  filters._c1 = 'ALL'; filters._c2 = 'ALL';
  renderSlicers(); updateAll();
}}

function switchTab(id, el) {{
  document.querySelectorAll('.tab-btn').forEach(b => {{ b.classList.remove('active'); b.classList.add('text-gray-500'); }});
  el.classList.add('active'); el.classList.remove('text-gray-500');
  ['overview', 'alerts', 'matrix'].forEach(s => document.getElementById('sec-' + s).classList.toggle('hidden', s !== id));
  setTimeout(() => Object.values(charts).forEach(c => c && c.resize()), 50);
}}

function filteredRecords() {{
  return (P.records || []).filter(r =>
    (filters._c1 === 'ALL' || r._c1 === filters._c1) &&
    (filters._c2 === 'ALL' || r._c2 === filters._c2)
  );
}}

function renderSlicers() {{
  const bar = document.getElementById('slicerBar');
  if (!P.slicers || !P.slicers.length) {{ bar.innerHTML = '<span class="text-gray-400">Dilimleyici kolon bulunamadı</span>'; return; }}
  bar.innerHTML = P.slicers.map(s => {{
    const opts = s.options.map(o => `<option value="${{o}}" ${{filters[s.key]===o?'selected':''}}>${{o}}</option>`).join('');
    return `<div class="flex items-center gap-1.5">
      <span class="font-semibold text-pbi-slate uppercase text-[11px]">${{s.label}}:</span>
      <select onchange="filters['${{s.key}}']=this.value; updateAll();" class="border border-gray-200 rounded-md px-2 py-1 bg-gray-50 font-semibold text-pbi-navy">
        <option value="ALL">Tümü</option>${{opts}}
      </select>
    </div>`;
  }}).join('');
}}

function renderAlertsAndActions() {{
  document.getElementById('alertsGrid').innerHTML = (P.alerts || []).map(a => {{
    const lvl = String(a.level || 'UYARI').toUpperCase();
    const border = lvl.includes('KRİT') || lvl.includes('WARN') ? 'border-t-pbi-red' : 'border-t-pbi-amber';
    return `<div class="pbi-card p-4 border-t-4 ${{border}}">
      <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-red-50 text-pbi-red">${{lvl}}</span>
      <h3 class="text-sm font-bold text-pbi-navy mt-2">${{a.title || ''}}</h3>
      <p class="text-xs text-gray-600 mt-1">${{a.detail || ''}}</p>
    </div>`;
  }}).join('');

  document.getElementById('actionsGrid').innerHTML = (P.actions || []).map((act, i) => `
    <label class="flex items-start gap-2.5 p-3 rounded-lg bg-gray-50 border border-gray-200 text-xs cursor-pointer">
      <input type="checkbox" class="act-chk mt-0.5 accent-pbi-navy" onchange="updateChk()">
      <span><strong>${{i+1}}.</strong> ${{act}}</span>
    </label>
  `).join('');
}}

function updateChk() {{
  const chks = document.querySelectorAll('.act-chk');
  const done = Array.from(chks).filter(c => c.checked).length;
  document.getElementById('chkProg').textContent = `${{chks.length ? Math.round(done/chks.length*100) : 0}}% (${{done}}/${{chks.length}})`;
}}

function updateAll() {{
  const recs = filteredRecords();
  const n1 = recs.reduce((a, r) => a + (r._n1 || 0), 0);
  const n2 = recs.reduce((a, r) => a + (r._n2 || 0), 0);
  const ratio = n1 ? (n2 / n1 * 100) : 0;

  const cards = [
    {{ l: 'Aktif Kayıt', v: recs.length.toLocaleString('tr-TR'), s: `Toplam ${{P.row_count.toLocaleString('tr-TR')}} kayıt`, c: 'border-l-pbi-navy', tc: 'text-pbi-navy' }},
    {{ l: P.primary_num_label, v: Math.round(n1).toLocaleString('tr-TR'), s: 'Filtrelenmiş hacim', c: 'border-l-pbi-teal', tc: 'text-pbi-teal' }},
    {{ l: P.has_secondary_num ? 'Oran' : P.secondary_num_label, v: P.has_secondary_num ? `%${{ratio.toFixed(2).replace('.',',')}}` : Math.round(n2).toLocaleString('tr-TR'), s: `${{P.secondary_num_label}}: ${{Math.round(n2).toLocaleString('tr-TR')}}`, c: 'border-l-pbi-red', tc: 'text-pbi-red' }},
    {{ l: 'Uyarı / Bulgu', v: String((P.alerts||[]).length + (P.findings||[]).length), s: 'Proaktif tarama', c: 'border-l-pbi-amber', tc: 'text-pbi-amber' }},
  ];
  document.getElementById('kpiGrid').innerHTML = cards.map(k => `
    <div class="pbi-card p-4 border-l-4 ${{k.c}}">
      <div class="text-xs font-semibold text-pbi-slate uppercase">${{k.l}}</div>
      <div class="text-2xl font-extrabold ${{k.tc}} mt-1.5">${{k.v}}</div>
      <div class="text-[11px] text-gray-500 mt-1">${{k.s}}</div>
    </div>
  `).join('');

  // Pareto
  const map1 = {{}};
  recs.forEach(r => {{ const k = r._c1 || 'Genel'; map1[k] = (map1[k] || 0) + (P.has_secondary_num ? r._n2 : r._n1); }});
  const sorted1 = Object.entries(map1).sort((a,b) => b[1]-a[1]).slice(0, 8);
  const tot1 = sorted1.reduce((a,x)=>a+x[1],0) || 1;
  let cum = 0;
  const pLabels = sorted1.map(x=>x[0]);
  const pVals = sorted1.map(x=>x[1]);
  const pCum = sorted1.map(x=>{{ cum += x[1]/tot1*100; return +cum.toFixed(1); }});
  document.getElementById('paretoTitle').textContent = `Pareto — ${{P.primary_cat_label}}`;

  if (charts.pareto) charts.pareto.destroy();
  charts.pareto = new Chart(document.getElementById('paretoChart'), {{
    data: {{
      labels: pLabels,
      datasets: [
        {{ type: 'bar', label: P.has_secondary_num ? P.secondary_num_label : P.primary_num_label, data: pVals, backgroundColor: '#1B365D', borderRadius: 5, yAxisID: 'y' }},
        {{ type: 'line', label: 'Kümülatif %', data: pCum, borderColor: '#C0392B', borderWidth: 2.5, yAxisID: 'y1' }}
      ]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      onClick: (_, el) => {{ if (el.length) {{ const k = pLabels[el[0].index]; filters._c1 = filters._c1===k?'ALL':k; renderSlicers(); updateAll(); }} }},
      scales: {{ y: {{ beginAtZero: true }}, y1: {{ position: 'right', min: 0, max: 100, ticks: {{ callback: v=>v+'%' }} }} }}
    }}
  }});

  // İkincil kırılım
  const map2 = {{}};
  recs.forEach(r => {{ const k = r._c2 || 'Genel'; map2[k] = (map2[k] || 0) + (r._n1 || 0); }});
  const sorted2 = Object.entries(map2).sort((a,b)=>b[1]-a[1]).slice(0, 7);
  document.getElementById('secBarTitle').textContent = `${{P.secondary_cat_label}} Dağılımı`;
  if (charts.sec) charts.sec.destroy();
  charts.sec = new Chart(document.getElementById('secBarChart'), {{
    type: 'bar',
    data: {{ labels: sorted2.map(x=>x[0]), datasets: [{{ label: P.primary_num_label, data: sorted2.map(x=>x[1]), backgroundColor: '#16A085', borderRadius: 5 }}] }},
    options: {{ responsive: true, maintainAspectRatio: false, plugins: {{ legend: {{ display: false }} }} }}
  }});

  // Trend / SPC
  const tMap = {{}};
  recs.forEach((r, idx) => {{ const k = r._d || `#${{idx+1}}`; if (!tMap[k]) tMap[k]={{n1:0,n2:0}}; tMap[k].n1+=r._n1; tMap[k].n2+=r._n2; }});
  const tKeys = Object.keys(tMap).sort().slice(-30);
  const tVals = tKeys.map(k => P.has_secondary_num && tMap[k].n1 ? +(tMap[k].n2/tMap[k].n1*100).toFixed(2) : +tMap[k].n1.toFixed(1));
  const mean = tVals.length ? tVals.reduce((a,b)=>a+b,0)/tVals.length : 0;
  const sd = tVals.length>1 ? Math.sqrt(tVals.reduce((a,b)=>a+(b-mean)**2,0)/(tVals.length-1)) : 0;
  const ucl = +(mean + 3*sd).toFixed(2);
  const lcl = +Math.max(0, mean - 3*sd).toFixed(2);
  document.getElementById('trendSub').textContent = `Ortalama: ${{mean.toFixed(2)}} • UCL: ${{ucl}} • LCL: ${{lcl}}`;

  if (charts.trend) charts.trend.destroy();
  charts.trend = new Chart(document.getElementById('trendChart'), {{
    type: 'line',
    data: {{
      labels: tKeys,
      datasets: [
        {{ label: P.has_secondary_num ? 'Oran %' : 'Seri', data: tVals, borderColor: '#1B365D', borderWidth: 2, tension: 0.25 }},
        {{ label: 'UCL', data: tKeys.map(()=>ucl), borderColor: '#C0392B', borderDash: [5,4], pointRadius: 0 }},
        {{ label: 'LCL', data: tKeys.map(()=>lcl), borderColor: '#D97706', borderDash: [5,4], pointRadius: 0 }}
      ]
    }},
    options: {{ responsive: true, maintainAspectRatio: false }}
  }});

  // Yönetici özeti
  const topKey = sorted1[0] ? sorted1[0][0] : '—';
  document.getElementById('smartBox').innerHTML = `
    <p>Seçili kesitte <strong>${{recs.length.toLocaleString('tr-TR')}}</strong> kayıt incelendi.</p>
    <p>En yüksek etki <strong>${{topKey}}</strong> kategorisinde; aktif oran <strong>%${{ratio.toFixed(2).replace('.',',')}}</strong>.</p>
    <p class="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900"><strong>Öneri:</strong> Kontrol dışı noktaları ve ilk 2 Pareto kategorisini aksiyon sekmesinde önceliklendirin.</p>
  `;

  // Matris & Bulgular
  const rows = [...new Set(recs.map(r=>r._c1||'Genel'))].slice(0,10);
  const cols = [...new Set(recs.map(r=>r._c2||'Genel'))].slice(0,6);
  const mat = rows.map(rk => cols.map(ck => recs.filter(r=>(r._c1||'Genel')===rk && (r._c2||'Genel')===ck).reduce((a,r)=>a+(P.has_secondary_num?r._n2:r._n1),0)));
  const maxM = Math.max(1, ...mat.flat());
  let mHtml = '<table class="w-full border-collapse text-center"><thead><tr><th class="p-2 bg-gray-100 text-left">Satır / Sütun</th>' + cols.map(c=>`<th class="p-2 bg-gray-100">${{c}}</th>`).join('') + '</tr></thead><tbody>';
  rows.forEach((rk,i) => {{
    mHtml += `<tr><td class="p-2 font-bold text-pbi-navy text-left border">${{rk}}</td>`;
    cols.forEach((_,j) => {{ const v = mat[i][j]||0; const a = Math.min(0.85, Math.max(0.08, v/maxM)); mHtml += `<td class="p-2 border ${{a>0.45?'text-white font-bold':''}}" style="background:rgba(27,54,93,${{a}})">${{Math.round(v).toLocaleString('tr-TR')}}</td>`; }});
    mHtml += '</tr>';
  }});
  document.getElementById('matrixBox').innerHTML = mHtml + '</tbody></table>';

  const fRows = (P.findings || []).map(f => `<tr class="border-b"><td class="p-2 font-semibold text-pbi-navy">${{f.method||''}}</td><td class="p-2">${{f.dimension||''}}</td><td class="p-2">${{f.key||''}}</td><td class="p-2 text-right">${{f.value??''}}</td></tr>`).join('');
  document.getElementById('findingsBox').innerHTML = fRows ? `<table class="w-full border-collapse"><thead><tr class="bg-pbi-navy text-white"><th class="p-2 text-left">Yöntem</th><th class="p-2 text-left">Boyut</th><th class="p-2 text-left">Anahtar</th><th class="p-2 text-right">Değer</th></tr></thead><tbody>${{fRows}}</tbody></table>` : '<p class="text-gray-500">Ek bulgu satırı yok.</p>';
}}

renderSlicers();
renderAlertsAndActions();
updateAll();
</script>
</body>
</html>"""
