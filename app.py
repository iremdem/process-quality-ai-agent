from __future__ import annotations

import inspect
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.ai_agent import answer_user_question, generate_agent_brief
from src.exporters.html_exporter import build_html_report
from src.exporters.pptx_exporter import build_pptx_report
from src.ingestion import ingest_bytes
from src.pipeline import run_pipeline

st.set_page_config(
    page_title="Proaktif Analitik & AI Agent Paneli",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
      .block-container { padding-top: 0.75rem; padding-bottom: 1rem; max-width: 100%; }
      header[data-testid="stHeader"] { height: 2.5rem; background: transparent; }
      div[data-testid="stFileUploader"] section { padding: 0.45rem 0.75rem; min-height: unset; }
    </style>
    """,
    unsafe_allow_html=True,
)


def _normalize_result(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, tuple):  # run_pipeline (df, sonuç) döndürür
        raw = raw[-1]
    if isinstance(raw, dict):
        return raw
    if hasattr(raw, "model_dump"):
        return raw.model_dump()
    if hasattr(raw, "to_dict"):
        return raw.to_dict()
    return {}


def _call_pipeline(df: pd.DataFrame, payload: Any, file_bytes: bytes | None = None, file_name: str = "upload.xlsx") -> dict[str, Any]:
    sig = inspect.signature(run_pipeline)
    param_names = [p.name for p in sig.parameters.values()]
    if "data" in param_names and file_bytes is not None:
        kwargs: dict[str, Any] = {"data": file_bytes, "file_name": file_name}
        if "sheet_name" in param_names:
            kwargs["sheet_name"] = None
        return _normalize_result(run_pipeline(**kwargs))
    if len(param_names) >= 2:
        try:
            return _normalize_result(run_pipeline(df, payload))
        except Exception:
            if file_bytes is not None:
                return _normalize_result(run_pipeline(file_bytes, file_name))
            raise
    return _normalize_result(run_pipeline(df))


def _build_html_safe(result: dict[str, Any], df: pd.DataFrame | None, filename: str, run_id: str, domain: str, embed_mode: bool) -> str:
    sig = inspect.signature(build_html_report)
    kwargs: dict[str, Any] = {"result": result, "df": df, "filename": filename, "run_id": run_id, "domain": domain}
    if "embed_mode" in sig.parameters:
        kwargs["embed_mode"] = embed_mode
    return build_html_report(**kwargs)


top_l, top_m, top_h, top_p = st.columns([2.8, 1.0, 1.2, 1.4])
with top_l:
    uploaded = st.file_uploader("CSV / Excel Dosyası Yükle", type=["csv", "xlsx", "xls"], label_visibility="collapsed")
with top_m:
    run_btn = st.button("Analizi Çalıştır", use_container_width=True, type="primary", disabled=uploaded is None)

if uploaded is not None:
    file_bytes = uploaded.getvalue()
    file_sig = f"{uploaded.name}:{len(file_bytes)}"

    if st.session_state.get("file_sig") != file_sig or run_btn:
        ingested = ingest_bytes(file_bytes, uploaded.name)
        st.session_state["file_sig"] = file_sig
        st.session_state["df"] = ingested.df
        st.session_state["payload"] = ingested.payload
        st.session_state["pipeline_result"] = _call_pipeline(ingested.df, ingested.payload, file_bytes=file_bytes, file_name=uploaded.name)
        st.session_state["chat_history"] = []
        st.session_state["agent_brief"] = generate_agent_brief(ingested.df)

    df: pd.DataFrame = st.session_state["df"]
    payload = st.session_state["payload"]
    result: dict[str, Any] = dict(st.session_state.get("pipeline_result") or {})
    brief = st.session_state["agent_brief"]
    run_id = str(result.get("run_id") or getattr(payload, "run_id", None) or "live-run")
    domain = brief.facts["domain"]

    live_html = _build_html_safe(result, df, uploaded.name, run_id, domain, embed_mode=True)
    export_html = _build_html_safe(result, df, uploaded.name, run_id, domain, embed_mode=False)
    pptx_bytes = build_pptx_report(result=result, df=df, filename=uploaded.name, run_id=run_id, domain=domain, agent_brief=brief)
    stem = uploaded.name.rsplit(".", 1)[0]

    with top_h:
        st.download_button("HTML Sunum İndir", data=export_html.encode("utf-8"), file_name=f"{stem}_sunum.html", mime="text/html", use_container_width=True)
    with top_p:
        st.download_button(
            "PPTX 6M Sunum İndir",
            data=pptx_bytes,
            file_name=f"{stem}_muhendislik_sunumu.pptx",
            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            use_container_width=True,
        )

    components.html(live_html, height=1320, scrolling=True)

    st.divider()
    st.subheader("AI Agent — Soru Sor & Karar Üret")
    status_txt = "Gemini API bağlı (gerçek LLM modu)" if brief.used_llm else "Hibrit yedek mod (Gemini API anahtarı eklenirse canlı LLM aktif olur)"
    st.caption(status_txt)

    for msg in st.session_state.get("chat_history", []):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_q = st.chat_input("Örn: En riskli makine hangisi? Hangi aksiyonu önceliklendirmeliyiz?")
    if user_q:
        st.session_state["chat_history"].append({"role": "user", "content": user_q})
        ans = answer_user_question(user_q, df, brief)
        st.session_state["chat_history"].append({"role": "assistant", "content": ans})
        st.rerun()
else:
    with top_h:
        st.download_button("HTML Sunum İndir", data=b"", file_name="sunum.html", mime="text/html", use_container_width=True, disabled=True)
    with top_p:
        st.download_button("PPTX 6M Sunum İndir", data=b"", file_name="sunum.pptx", mime="application/vnd.openxmlformats-officedocument.presentationml.presentation", use_container_width=True, disabled=True)
    empty_html = _build_html_safe({}, None, "Dosya Bekleniyor", "ready", "universal_analytics", embed_mode=True)
    components.html(empty_html, height=760, scrolling=True)
