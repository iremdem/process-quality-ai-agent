import streamlit as st
import streamlit.components.v1 as components

from src.exporters.html_exporter import build_html_report
from src.ingestion import load_dataframe
from src.pipeline import run_pipeline

st.set_page_config(
    page_title="Proaktif Analitik Paneli",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
      .block-container { padding-top: 0.75rem; padding-bottom: 0.5rem; max-width: 100%; }
      header[data-testid="stHeader"] { height: 2.5rem; background: transparent; }
    </style>
    """,
    unsafe_allow_html=True,
)

top_l, top_m, top_r = st.columns([3, 1, 1])
with top_l:
    uploaded = st.file_uploader("CSV / Excel Dosyası Yükle", type=["csv", "xlsx", "xls"], label_visibility="collapsed")
with top_m:
    run_btn = st.button("Analizi Çalıştır", use_container_width=True, type="primary")

if uploaded is not None:
    df = load_dataframe(uploaded)
    result = run_pipeline(df) if (run_btn or "pipeline_result" not in st.session_state) else st.session_state["pipeline_result"]
    st.session_state["pipeline_result"] = result

    live_html = build_html_report(
        result=result,
        df=df,
        filename=uploaded.name,
        domain=result.get("domain", "universal_analytics"),
        embed_mode=True,
    )
    export_html = build_html_report(
        result=result,
        df=df,
        filename=uploaded.name,
        domain=result.get("domain", "universal_analytics"),
        embed_mode=False,
    )
    with top_r:
        st.download_button(
            "HTML Sunum İndir",
            data=export_html.encode("utf-8"),
            file_name=f"{uploaded.name.rsplit('.', 1)[0]}_sunum.html",
            mime="text/html",
            use_container_width=True,
        )

    components.html(live_html, height=1180, scrolling=True)
else:
    empty_html = build_html_report(result={}, df=None, filename="Dosya Bekleniyor", embed_mode=True)
    components.html(empty_html, height=760, scrolling=True)
