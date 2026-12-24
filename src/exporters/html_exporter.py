from __future__ import annotations

import json
from typing import Any


def export_html_dashboard(payload: dict[str, Any]) -> str:
    safe_json = json.dumps(payload, ensure_ascii=False, indent=2).replace("</", "<\\/")
    src = payload.get("source", {})
    title = f"Analiz Dashboardu — {src.get('file_name', 'Veri Seti')}"

    return f"""<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; background: #f4f6f9; color: #1f2937; }}
    header {{ background: #1b365d; color: #fff; padding: 20px 28px; }}
    header p {{ margin: 6px 0 0; opacity: 0.85; font-size: 14px; }}
    .wrap {{ max-width: 1200px; margin: 24px auto; padding: 0 20px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 20px; }}
    .card {{ background: #fff; border-radius: 10px; padding: 16px; border: 1px solid #e5e7eb; }}
    .kpi-lbl {{ font-size: 12px; color: #4a607a; font-weight: 600; }}
    .kpi-val {{ font-size: 26px; font-weight: 700; color: #1b365d; margin-top: 6px; }}
    .alert {{ background: #fff; border-left: 4px solid #c0392b; padding: 12px 14px; margin-bottom: 10px; border-radius: 6px; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px; overflow: hidden; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid #e5e7eb; text-align: left; font-size: 13px; }}
    th {{ background: #1b365d; color: #fff; }}
  </style>
</head>
<body>
  <header>
    <h1>{title}</h1>
    <p>Run ID: {payload.get("run_id", "-")} | Alan: {src.get("inferred_domain", "-")} | Kayıt: {src.get("row_count", 0)}</p>
  </header>
  <div class="wrap">
    <div id="kpis" class="grid"></div>
    <h3>Proaktif Uyarılar</h3>
    <div id="alerts"></div>
    <h3>Kırılım Özeti</h3>
    <div class="card"><table><thead><tr><th>Yöntem</th><th>Boyut</th><th>Anahtar</th><th>Değer</th><th>Pay (%)</th></tr></thead><tbody id="rows"></tbody></table></div>
  </div>
  <script>
    const PAYLOAD = {safe_json};
    const kpiEl = document.getElementById("kpis");
    (PAYLOAD.kpis || []).forEach(k => {{
      kpiEl.innerHTML += `<div class="card"><div class="kpi-lbl">${{k.label}}</div><div class="kpi-val">${{k.value ?? "-"}} ${{k.unit || ""}}</div></div>`;
    }});
    const altEl = document.getElementById("alerts");
    (PAYLOAD.alerts || []).forEach(a => {{
      altEl.innerHTML += `<div class="alert"><strong>[${{String(a.severity || "").toUpperCase()}}]</strong> ${{a.title}} — <em>${{a.recommended_action || ""}}</em></div>`;
    }});
    const rowEl = document.getElementById("rows");
    (PAYLOAD.breakdowns || []).forEach(bd => {{
      (bd.rows || []).slice(0, 15).forEach(r => {{
        rowEl.innerHTML += `<tr><td>${{bd.method || ""}}</td><td>${{bd.dimension || bd.metric || ""}}</td><td>${{r.key}}</td><td>${{r.value}}</td><td>${{r.share_pct ?? "-"}}</td></tr>`;
      }});
    }});
  </script>
</body>
</html>
"""
