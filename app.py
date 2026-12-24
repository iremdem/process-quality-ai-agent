from __future__ import annotations

import inspect
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.exporters.html_exporter import build_html_report
from src.exporters.pptx_exporter import build_pptx_report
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


def _normalize_result(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if hasattr(raw, "model_dump"):
        return raw.model_dump()
    if hasattr(raw, "to_dict"):
        return raw.to_dict()
    return {}


def _call_pipeline(
    df: pd.DataFrame,
    payload: Any,
    file_bytes: bytes | None = None,
    file_name: str = "upload.xlsx",
) -> dict[str, Any]:
    sig = inspect.signature(run_pipeline)
    params = list(sig.parameters.values())
    param_names = [p.name for p in params]

    if "data" in param_names and file_bytes is not None:
        kwargs: dict[str, Any] = {"data": file_bytes, "file_name": file_name}
        if "sheet_name" in param_names:
            kwargs["sheet_name"] = None
        return _normalize_result(run_pipeline(**kwargs))

    if len(params) >= 2:
        first_name = param_names[0]
        if first_name in {"data", "file_bytes", "raw_bytes"} and file_bytes is not None:
            return _normalize_result(run_pipeline(file_bytes, file_name))
        try:
            return _normalize_result(run_pipeline(df, payload))
        except Exception:
            if file_bytes is not None:
                return _normalize_result(run_pipeline(file_bytes, file_name))
            raise

    if len(params) == 1:
        first_name = param_names[0]
        if first_name in {"data", "file_bytes", "raw_bytes"} and file_bytes is not None:
            return _normalize_result(run_pipeline(file_bytes))
        if first_name in {"payload", "ingested"}:
            return _normalize_result(run_pipeline(payload))
        try:
            return _normalize_result(run_pipeline(df))
        except TypeError:
            return _normalize_result(run_pipeline(payload))

    return _normalize_result(run_pipeline())


def _build_html_safe(
    result: dict[str, Any],
    df: pd.DataFrame | None,
    filename: str,
    run_id: str,
    domain: str,
    embed_mode: bool,
) -> str:
    sig = inspect.signature(build_html_report)
    kwargs: dict[str, Any] = {
        "result": result,
        "df": df,
        "filename": filename,
        "run_id": run_id,
        "domain": domain,
    }
    if "embed_mode" in sig.parameters:
        kwargs["embed_mode"] = embed_mode
    return build_html_report(**kwargs)


def _payload_alerts_to_dicts(payload: Any) -> list[dict[str, Any]]:
    alerts_out: list[dict[str, Any]] = []
    for item in getattr(payload, "alerts", None) or []:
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


top_l, top_m, top_h, top_p = st.columns([2.8, 1.0, 1.2, 1.35])
with top_l:
    uploaded = st.file_uploader(
        "CSV / Excel Dosyası Yükle",
        type=["csv", "xlsx", "xls"],
        label_visibility="collapsed",
    )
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
        st.session_state["pipeline_result"] = _call_pipeline(
            ingested.df,
            ingested.payload,
            file_bytes=file_bytes,
            file_name=uploaded.name,
        )

    df: pd.DataFrame = st.session_state["df"]
    payload = st.session_state["payload"]
    result: dict[str, Any] = dict(st.session_state.get("pipeline_result") or {})
    if not result.get("alerts"):
        result["alerts"] = _payload_alerts_to_dicts(payload)

    run_id = str(result.get("run_id") or getattr(payload, "run_id", None) or "live-run")
    source_obj = getattr(payload, "source", None)
    domain = str(
        result.get("domain")
        or (source_obj.get("inferred_domain") if isinstance(source_obj, dict) else getattr(source_obj, "inferred_domain", None))
        or "process_analytics"
    )

    live_html = _build_html_safe(result, df, uploaded.name, run_id, domain, embed_mode=True)
    export_html = _build_html_safe(result, df, uploaded.name, run_id, domain, embed_mode=False)
    pptx_bytes = build_pptx_report(
        result=result,
        df=df,
        filename=uploaded.name,
        run_id=run_id,
        domain=domain,
    )
    stem = uploaded.name.rsplit(".", 1)[0]

    with top_h:
        st.download_button(
            "HTML Sunum İndir",
            data=export_html.encode("utf-8"),
            file_name=f"{stem}_sunum.html",
            mime="text/html",
            use_container_width=True,
        )
    with top_p:
        st.download_button(
            "PPTX Kök Neden İndir",
            data=pptx_bytes,
            file_name=f"{stem}_kok_neden_sunumu.pptx",
            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            use_container_width=True,
        )

    components.html(live_html, height=1320, scrolling=True)
else:
    with top_h:
        st.download_button("HTML Sunum İndir", data=b"", file_name="sunum.html", mime="text/html", use_container_width=True, disabled=True)
    with top_p:
        st.download_button("PPTX Kök Neden İndir", data=b"", file_name="sunum.pptx", mime="application/vnd.openxmlformats-officedocument.presentationml.presentation", use_container_width=True, disabled=True)
    empty_html = _build_html_safe({}, None, "Dosya Bekleniyor", "ready", "universal_analytics", embed_mode=True)
    components.html(empty_html, height=760, scrolling=True)
