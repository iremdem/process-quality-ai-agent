from __future__ import annotations

import inspect
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.exporters.html_exporter import build_html_report
from src.ingestion import ingest_bytes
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
      div[data-testid="stFileUploader"] section { padding: 0.45rem 0.75rem; min-height: unset; }
    </style>
    """,
    unsafe_allow_html=True,
)


def _call_pipeline(df: pd.DataFrame, payload: Any) -> dict[str, Any]:
    sig = inspect.signature(run_pipeline)
    params = list(sig.parameters.values())
    if len(params) >= 2:
        raw = run_pipeline(df, payload)
    else:
        try:
            raw = run_pipeline(df)
        except TypeError:
            raw = run_pipeline(payload)

    if isinstance(raw, dict):
        return raw
    if hasattr(raw, "model_dump"):
        return raw.model_dump()
    if hasattr(raw, "to_dict"):
        return raw.to_dict()
    return {}


def _payload_alerts_to_dicts(payload: Any) -> list[dict[str, Any]]:
    alerts_out: list[dict[str, Any]] = []
    raw_alerts = getattr(payload, "alerts", None) or []
    for item in raw_alerts:
        if isinstance(item, dict):
            alerts_out.append(item)
        else:
            alerts_out.append(
                {
                    "level": str(getattr(item, "severity", "UYARI")).upper(),
                    "title": getattr(item, "title", ""),
                    "detail": getattr(item, "recommended_action", ""),
                }
            )
    return alerts_out


top_l, top_m, top_r = st.columns([3.2, 1.0, 1.2])
with top_l:
    uploaded = st.file_uploader(
        "CSV / Excel Dosyası Yükle",
        type=["csv", "xlsx", "xls"],
        label_visibility="collapsed",
    )
with top_m:
    run_btn = st.button("Analizi Çalıştır", use_container_width=True, type="primary")

if uploaded is not None:
    file_bytes = uploaded.getvalue()
    file_sig = f"{uploaded.name}:{len(file_bytes)}"

    if st.session_state.get("file_sig") != file_sig:
        ingested = ingest_bytes(file_bytes, uploaded.name)
        st.session_state["file_sig"] = file_sig
        st.session_state["df"] = ingested.df
        st.session_state["payload"] = ingested.payload
        st.session_state["pipeline_result"] = _call_pipeline(ingested.df, ingested.payload)
    elif run_btn:
        ingested = ingest_bytes(file_bytes, uploaded.name)
        st.session_state["df"] = ingested.df
        st.session_state["payload"] = ingested.payload
        st.session_state["pipeline_result"] = _call_pipeline(ingested.df, ingested.payload)

    df: pd.DataFrame = st.session_state["df"]
    payload = st.session_state["payload"]
    result: dict[str, Any] = dict(st.session_state.get("pipeline_result") or {})

    if not result.get("alerts"):
        result["alerts"] = _payload_alerts_to_dicts(payload)

    run_id = getattr(payload, "run_id", "live-run")
    source_obj = getattr(payload, "source", None)
    domain = getattr(source_obj, "inferred_domain", "process_analytics")

    live_html = build_html_report(
        result=result,
        df=df,
        filename=uploaded.name,
        run_id=run_id,
        domain=domain,
        embed_mode=True,
    )
    export_html = build_html_report(
        result=result,
        df=df,
        filename=uploaded.name,
        run_id=run_id,
        domain=domain,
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
    empty_html = build_html_report(
        result={},
        df=None,
        filename="Dosya Bekleniyor",
        run_id="ready",
        domain="universal_analytics",
        embed_mode=True,
    )
    components.html(empty_html, height=760, scrolling=True)
