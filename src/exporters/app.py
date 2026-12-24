from __future__ import annotations

import json
import streamlit as st

from src.exporters import export_analysis_excel, export_executive_pptx, export_html_dashboard
from src.pipeline import run_pipeline

st.set_page_config(page_title="Universal Process & Quality AI Agent", page_icon="📊", layout="wide")
st.title("📊 Universal Process & Quality AI Agent")
st.caption("CSV/XLSX dosyasını yüklediğinizde otomatik profilleme, analiz, doğrulama ve çıktı üretimi yapar.")

uploaded = st.file_uploader("Veri dosyanızı yükleyin (.xlsx, .xls, .csv)", type=["xlsx", "xls", "csv"])

if uploaded is None:
    st.info("Analizi başlatmak için bir dosya yükleyin.")
    st.stop()

sheet_name = None
if uploaded.name.lower().endswith((".xlsx", ".xls")):
    import io
    import pandas as pd

    xls = pd.ExcelFile(io.BytesIO(uploaded.getvalue()))
    if len(xls.sheet_names) > 1:
        sheet_name = st.selectbox("Çalışma sayfası seçin", xls.sheet_names)

df, payload = run_pipeline(uploaded.getvalue(), file_name=uploaded.name, sheet_name=sheet_name)

# KPI Kartları
kpis = payload.get("kpis", [])
if kpis:
    cols = st.columns(min(len(kpis), 4))
    for i, item in enumerate(kpis[:4]):
        cols[i].metric(item.get("label", "KPI"), f"{item.get('value')} {item.get('unit', '')}".strip())

tab_ozet, tab_dq, tab_br, tab_export = st.tabs(["Genel Özet", "Veri Kalitesi & Uyarılar", "Kırılımlar & Matrisler", "Dışa Aktar"])

with tab_ozet:
    st.json(payload.get("source", {}))
    st.dataframe(df.head(50), use_container_width=True)

with tab_dq:
    dq = payload.get("data_quality", {})
    st.write(f"Durum: **{dq.get('status', 'ok').upper()}** | Tekrarlı: **{dq.get('duplicate_rows', 0)}** | Boş hücre: **{dq.get('missing_cells', 0)}**")
    for alt in payload.get("alerts", []):
        st.warning(f"[{alt.get('severity')}] {alt.get('title')} — {alt.get('recommended_action', '')}")

with tab_br:
    for bd in payload.get("breakdowns", []):
        rows = bd.get("rows", [])
        if rows:
            st.subheader(f"{bd.get('method')} — {bd.get('dimension', bd.get('metric', ''))}")
            st.dataframe(rows, use_container_width=True)

with tab_export:
    st.download_button(
        "JSON Rapor İndir",
        data=json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"),
        file_name="analysis_payload.json",
        mime="application/json",
    )
    st.download_button(
        "HTML Dashboard İndir",
        data=export_html_dashboard(payload).encode("utf-8"),
        file_name="dashboard.html",
        mime="text/html",
    )
    st.download_button(
        "Excel Analiz İndir",
        data=export_analysis_excel(df, payload),
        file_name="analiz_raporu.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    st.download_button(
        "PowerPoint Sunumu İndir",
        data=export_executive_pptx(payload),
        file_name="yonetici_sunumu.pptx",
        mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )
