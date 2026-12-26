from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from .analyzers.findings import build_findings
from .analyzers.logistics import build_logistics_findings

try:
    from google import genai as genai_sdk
except Exception:
    genai_sdk = None  # type: ignore[assignment]

GEMINI_MODELS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite")

NEUTRAL_VALUES = {
    "hata yok",
    "no defect",
    "no error",
    "none",
    "yok",
    "normal",
    "na",
    "n/a",
    "nan",
    "null",
    "belirsiz",
    "-",
    "",
}


def _is_neutral(val: Any) -> bool:
    return str(val).strip().lower() in NEUTRAL_VALUES


def detect_schema_and_domain(df: pd.DataFrame) -> dict[str, Any]:
    cols = list(df.columns)
    lower_map = {str(c).strip().lower(): c for c in cols}

    def pick(candidates: list[str]) -> str | None:
        for cand in candidates:
            if cand.lower() in lower_map:
                return lower_map[cand.lower()]
        for c in cols:
            cl = str(c).lower()
            if any(cand in cl for cand in candidates):
                return c
        return None

    date_col = pick(["tarih", "date", "timestamp", "zaman", "gun", "ay", "period"])
    num_cols: list[str] = []
    cat_cols: list[str] = []

    for c in cols:
        if c == date_col:
            continue
        series_num = pd.to_numeric(df[c], errors="coerce")
        if series_num.notna().mean() >= 0.7 and df[c].nunique(dropna=True) > 2:
            num_cols.append(c)
        elif 1 < df[c].nunique(dropna=True) <= 80:
            cat_cols.append(c)

    cols_text = " ".join(c.lower() for c in cols)
    if any(k in cols_text for k in ("hatali", "hatalı", "hata_turu", "defect", "scrap", "fire", "spc", "uretilen")):
        domain = "manufacturing_quality"
    elif any(k in cols_text for k in ("delay", "gecikme", "logistics", "lojistik", "truck", "arac", "rota", "sevkiyat", "shipment")):
        domain = "logistics_supply_chain"
    elif any(k in cols_text for k in ("inventory", "stok", "demand", "talep", "lead_time", "rop", "sku")):
        domain = "inventory_demand"
    else:
        domain = "process_analytics"

    return {
        "domain": domain,
        "date_col": date_col,
        "num_cols": num_cols,
        "cat_cols": cat_cols,
        "prod_col": pick(["uretilen_adet", "üretilen_adet", "produced", "qty", "quantity", "hacim", "volume"]) or (num_cols[0] if num_cols else None),
        "defect_col": pick(["hatali_adet", "hatalı_adet", "defect", "defects", "scrap", "fire", "gecikme", "delay"]),
        "error_col": pick(["hata_turu", "hata_türü", "defect_type", "error_type", "reason", "neden", "delay_reason"]),
        "machine_col": pick(["makine", "machine", "tezgah", "tezgâh", "istasyon", "station", "asset_id", "truck", "arac"])
        or next((c for c in cols if re.search(r"(^|[_ ])(hat|line)($|[_ ])", str(c).strip().lower())), None),
        "shift_col": pick(["vardiya", "shift", "traffic", "trafik", "durum", "status"]),
        "operator_col": pick(["operator", "operatör", "driver", "surucu"]),
        "lot_col": pick(["lot", "batch", "hammadde", "material", "tedarikci", "supplier"]),
        "product_col": pick(["urun", "ürün", "product", "sku", "item"]),
        "stock_col": pick(["inventory", "stok"]),
        "demand_col": pick(["demand", "talep"]),
        "wait_col": pick(["wait", "bekleme"]),
    }


def _get_gemini_api_key() -> str:
    try:
        if "GEMINI_API_KEY" in st.secrets:
            val = str(st.secrets["GEMINI_API_KEY"]).strip()
            if val:
                return val
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "").strip()


def _build_domain_facts(df: pd.DataFrame, meta: dict[str, Any]) -> dict[str, Any]:
    domain = meta["domain"]
    row_count = len(df)
    missing_cells = int(df.isna().sum().sum())
    dup_rows = int(df.duplicated().sum())
    total_cells = max(1, row_count * max(1, len(df.columns)))
    hygiene = round(max(0.0, 100.0 - (missing_cells / total_cells) * 100.0 - (dup_rows / max(1, row_count)) * 50.0), 1)

    kpis: list[dict[str, str]] = []
    pareto_rows: list[tuple[str, float, float]] = []
    top_drivers: list[tuple[str, float]] = []
    ooc_count = 0
    spc_summary = ""
    top_error = ""
    top_machine = ""
    top_shift = ""
    top_lot = ""
    top3_share = 0.0

    # --- 1) ÜRETİM / KALİTE ---
    if domain == "manufacturing_quality" and meta["prod_col"] and meta["defect_col"]:
        prod_s = pd.to_numeric(df[meta["prod_col"]], errors="coerce").fillna(0)
        def_s = pd.to_numeric(df[meta["defect_col"]], errors="coerce").fillna(0)
        total_prod = float(prod_s.sum())
        total_def = float(def_s.sum())
        rate = (total_def / total_prod * 100.0) if total_prod > 0 else 0.0
        ppm = (total_def / total_prod * 1_000_000.0) if total_prod > 0 else 0.0

        if meta["error_col"]:
            err_df = df.assign(_d=def_s).copy()
            err_df = err_df[(err_df["_d"] > 0) & (~err_df[meta["error_col"]].apply(_is_neutral))]
            grp = err_df.groupby(meta["error_col"], dropna=False)["_d"].sum().sort_values(ascending=False)
            tot = float(grp.sum()) or 1.0
            cum = 0.0
            for idx, (k, v) in enumerate(grp.head(6).items()):
                sh = float(v) / tot * 100.0
                cum += sh
                if idx == 0:
                    top_error = str(k)
                if idx < 3:
                    top3_share += sh
                pareto_rows.append((str(k), round(float(v), 1), round(cum, 1)))

        overall_rate = rate
        cand_cols = [c for c in [meta["machine_col"], meta["shift_col"], meta["operator_col"], meta["lot_col"], meta["product_col"]] if c]
        for col in cand_cols:
            tmp = df.assign(_p=prod_s, _d=def_s)
            g = tmp.groupby(col, dropna=False)[["_p", "_d"]].sum()
            g = g[g["_p"] > 0]
            g["_r"] = g["_d"] / g["_p"] * 100.0
            for k, r in g["_r"].items():
                if _is_neutral(k):
                    continue
                diff_pct = ((float(r) - overall_rate) / max(overall_rate, 0.01)) * 100.0
                top_drivers.append((f"{col}: {k}", round(diff_pct, 1)))
        top_drivers.sort(key=lambda x: x[1], reverse=True)
        for lbl, _ in top_drivers:
            if not top_machine and meta["machine_col"] and lbl.startswith(f"{meta['machine_col']}:"):
                top_machine = lbl.split(":", 1)[1].strip()
            if not top_shift and meta["shift_col"] and lbl.startswith(f"{meta['shift_col']}:"):
                top_shift = lbl.split(":", 1)[1].strip()
            if not top_lot and meta["lot_col"] and lbl.startswith(f"{meta['lot_col']}:"):
                top_lot = lbl.split(":", 1)[1].strip()

        if meta["date_col"]:
            tmp = df.assign(_p=prod_s, _d=def_s)
            tmp["_dt"] = pd.to_datetime(tmp[meta["date_col"]], errors="coerce")
            tmp = tmp.dropna(subset=["_dt"])
            daily = tmp.groupby(tmp["_dt"].dt.strftime("%Y-%m-%d"), as_index=False)[["_p", "_d"]].sum()
            daily = daily[daily["_p"] > 0]
            if len(daily) >= 5:
                rates = daily["_d"] / daily["_p"] * 100.0
                mean_r = float(rates.mean())
                sd_r = float(rates.std(ddof=1)) if len(rates) > 1 else 0.0
                ucl = mean_r + 3 * sd_r
                lcl = max(0.0, mean_r - 3 * sd_r)
                ooc_count = int(((rates > ucl) | (rates < lcl)).sum())
                spc_summary = f"Günlük ortalama %{mean_r:.2f}, UCL %{ucl:.2f}, LCL %{lcl:.2f}, kontrol dışı gün: {ooc_count}."

        kpis = [
            {"label": "Toplam Üretim", "value": f"{total_prod:,.0f}".replace(",", "."), "sub": f"{row_count} kayıt", "accent": "navy"},
            {"label": "Toplam Hatalı", "value": f"{total_def:,.0f}".replace(",", "."), "sub": f"{int(ppm):,} PPM".replace(",", "."), "accent": "red"},
            {"label": "Hata Oranı", "value": f"%{rate:.2f}".replace(".", ","), "sub": "Genel fire oranı", "accent": "amber"},
            {"label": "Top-3 Hata Payı", "value": f"%{top3_share:.1f}".replace(".", ","), "sub": f"Lider: {top_error or '-'}", "accent": "navy"},
            {"label": "En Riskli Makine", "value": top_machine or "-", "sub": "En yüksek pozitif sapma", "accent": "red"},
            {"label": "SPC Kontrol Dışı", "value": f"{ooc_count} gün", "sub": "±3σ dışı gözlem", "accent": "teal" if ooc_count == 0 else "red"},
        ]

    # --- 2) LOJİSTİK / SEVKİYAT ---
    elif domain == "logistics_supply_chain":
        delay_col = meta["defect_col"]
        wait_col = meta["wait_col"]
        d_rate = 0.0
        if delay_col:
            ds = pd.to_numeric(df[delay_col], errors="coerce").fillna(0)
            d_rate = float(ds.mean() * 100.0) if ds.max() <= 1.0 else float((ds > 0).mean() * 100.0)
        avg_wait = float(pd.to_numeric(df[wait_col], errors="coerce").mean()) if wait_col else 0.0
        kpis = [
            {"label": "Toplam Sevkiyat", "value": f"{row_count:,}".replace(",", "."), "sub": "Aktif kayıt", "accent": "navy"},
            {"label": "Gecikme Oranı", "value": f"%{d_rate:.2f}".replace(".", ","), "sub": "Hedef < %35", "accent": "red" if d_rate > 35 else "teal"},
            {"label": "Ort. Bekleme", "value": f"{avg_wait:.1f} dk", "sub": "Sevkiyat başı", "accent": "amber"},
            {"label": "Veri Hijyeni", "value": f"%{hygiene:.1f}".replace(".", ","), "sub": f"Boş: {missing_cells} • Tekrar: {dup_rows}", "accent": "teal" if hygiene >= 95 else "amber"},
        ]
        if meta["error_col"]:
            grp = df[~df[meta["error_col"]].apply(_is_neutral)][meta["error_col"]].value_counts().head(6)
            tot = float(grp.sum()) or 1.0
            cum = 0.0
            for idx, (k, v) in enumerate(grp.items()):
                sh = float(v) / tot * 100.0
                cum += sh
                if idx == 0:
                    top_error = str(k)
                if idx < 3:
                    top3_share += sh
                pareto_rows.append((str(k), float(v), round(cum, 1)))

    # --- 3) STOK / TALEP veya GENEL ---
    else:
        p_num = meta["prod_col"]
        total_p = float(pd.to_numeric(df[p_num], errors="coerce").fillna(0).sum()) if p_num else float(row_count)
        kpis = [
            {"label": "Toplam Kayıt", "value": f"{row_count:,}".replace(",", "."), "sub": f"{len(df.columns)} sütun", "accent": "navy"},
            {"label": p_num or "Ana Toplam", "value": f"{total_p:,.0f}".replace(",", "."), "sub": "Toplam hacim", "accent": "teal"},
            {"label": "Veri Hijyeni", "value": f"%{hygiene:.1f}".replace(".", ","), "sub": f"Boş: {missing_cells} • Tekrar: {dup_rows}", "accent": "teal" if hygiene >= 95 else "amber"},
            {"label": "Sayısal Boyut", "value": str(len(meta["num_cols"])), "sub": f"{len(meta['cat_cols'])} kategori", "accent": "navy"},
        ]

    ishikawa_6m = {
        "Makine": [
            f"Yüksek sapma: {top_machine}" if top_machine else "Ekipman/hat bazlı performans farkı",
            "Kalibrasyon ve bakım aralığı kontrolü",
        ],
        "Metot": [
            f"En sık problem: {top_error}" if top_error else "Standart iş akışı sapması",
            "Vardiya/hat geçişlerinde kontrol listesi",
        ],
        "Malzeme": [
            f"Riskli lot/kaynak: {top_lot}" if top_lot else "Hammadde/girdi lot değişkenliği",
            "Girdi kalite sertifikası doğrulaması",
        ],
        "Ölçüm": [
            "MSA / Gauge R&R doğrulaması (ölçü hataları)",
            "Otomatik veri doğrulama ve SPC takibi",
        ],
        "İnsan": [
            f"Öncelikli vardiya/durum: {top_shift}" if top_shift else "Operatör/ekipler arası eğitim farkı",
            "Görsel standart (OPL) eğitimi",
        ],
        "Çevre": [
            "Sıcaklık/nem/taşıma koşulları (çizik/çatlak riski)",
            "5S / istifleme ve ergonomi düzeni",
        ],
    }

    actions: list[tuple[str, str, str, str]] = []
    if top_error:
        method = (
            "MSA / Kalibrasyon"
            if "ölçü" in top_error.lower()
            else ("5S / Koruyucu Taşıma" if "çizik" in top_error.lower() else "Poka-Yoke / 5 Neden")
        )
        actions.append(("P1 - Yüksek", f"'{top_error}' için {method} çalışması başlat", f"İlk 3 problem payı (%{top3_share:.1f}) düşer", "Kalite / Üretim"))
    if top_machine:
        actions.append(("P1 - Yüksek", f"{top_machine} makinesinde SMED/parametre ve bakım denetimi yap", "Ortalamadan pozitif sapmayı kapatır", "Bakım / Süreç"))
    if ooc_count > 0:
        actions.append(("P1 - Yüksek", f"SPC sınır dışı çıkan {ooc_count} günü lot ve vardiya bazında incele", "Süreç kararlılığını artırır", "Kalite Müh."))
    if missing_cells > 0 or dup_rows > 0:
        actions.append(("P2 - Orta", f"Veri hijyeni için ({missing_cells} boş, {dup_rows} tekrar) giriş kuralı ekle", "Rapor güvenilirliğini %99+ yapar", "Veri / IT"))
    if not actions:
        actions.append(("P2 - Orta", "Sürekli izleme ve haftalık Pareto/SPC gözden geçirme rutini kur", "Erken sapma tespiti sağlar", "Operasyon"))

    summary_bullets: list[str] = []
    if domain == "manufacturing_quality":
        if top_error:
            summary_bullets.append(f"En büyük kalite kaybı '{top_error}' kaynaklıdır; ilk 3 hata türü toplam firenin %{top3_share:.1f}'ini oluşturmaktadır.")
        if top_machine:
            summary_bullets.append(f"Makine bazlı sapma analizinde '{top_machine}' ortalamanın üzerinde hata üreterek birincil iyileştirme noktası olarak öne çıkmaktadır.")
        summary_bullets.append(spc_summary if spc_summary else "Zaman serisi boyunca süreç genel kontrol sınırları dahilindedir.")
    else:
        summary_bullets.append(f"Yüklenen veri seti '{domain}' olarak sınıflandırıldı ({row_count} kayıt, veri hijyeni %{hygiene:.1f}).")
        if top_error:
            summary_bullets.append(f"Öncelikli etki '{top_error}' kırılımında yoğunlaşmaktadır (İlk 3 payı: %{top3_share:.1f}).")

    findings = build_findings(df, meta)
    if findings:
        actions = findings["actions"]
        summary_bullets = [findings["summary"]]
        ooc_count = findings["ooc_high"]
        top_machine = findings["combo_name"].split(" / ")[0]
        spc_summary = (f"Kayıt bazlı p-grafiği: {findings['ooc_high']} kayıt üst sınırın üzerinde, "
                       f"{findings['ooc_low']} kayıt alt sınırın altında.")
        for k in kpis:
            if k["label"] == "SPC Kontrol Dışı":
                k.update(label="Üst Sınır Aşımı", value=f"{ooc_count} kayıt", sub="p-grafiği, +3σ")
            elif k["label"] == "En Riskli Makine":
                k.update(value=top_machine, sub=findings["combo_name"])

    logistics = None if findings else build_logistics_findings(df)
    if logistics:
        findings = logistics
        domain = "logistics_supply_chain"
        actions = logistics["actions"]
        summary_bullets = [logistics["summary"], *logistics["warnings"]]
        kpis = [{"label": "Sevkiyat", "value": str(logistics["records"]), "sub": "Kayıt", "accent": "navy"},
                {"label": "Gecikme Oranı", "value": f"%{logistics['rate']:.1f}", "sub": f"{logistics['late']} geciken", "accent": "red"}]
        top_machine, top_error, pareto_rows, top_drivers, spc_summary, ooc_count = "", "", [], [], "", 0

    return {
        "findings": findings,
        "domain": domain,
        "row_count": row_count,
        "hygiene": hygiene,
        "missing_cells": missing_cells,
        "dup_rows": dup_rows,
        "top_error": top_error,
        "top_machine": top_machine,
        "top_shift": top_shift,
        "top_lot": top_lot,
        "top3_share": round(top3_share, 1),
        "ooc_count": ooc_count,
        "spc_summary": spc_summary,
        "kpis": kpis,
        "pareto_rows": pareto_rows,
        "top_drivers": top_drivers[:8],
        "ishikawa_6m": ishikawa_6m,
        "actions": actions,
        "summary_bullets": summary_bullets,
        "meta": meta,
    }


def _call_gemini_with_error(prompt: str) -> tuple[str | None, str | None]:
    api_key = _get_gemini_api_key()
    if not api_key:
        return None, "GEMINI_API_KEY bulunamadı (Streamlit Secrets veya ortam değişkeni boş)."

    errors: list[str] = []

    if genai_sdk is None:
        return None, "google-genai paketi kurulu değil."

    try:
        client = genai_sdk.Client(api_key=api_key)
        for model_name in GEMINI_MODELS:
            try:
                resp = client.models.generate_content(model=model_name, contents=prompt)
                text = (getattr(resp, "text", None) or "").strip()
                if text:
                    return text, None
            except Exception as exc:
                errors.append(f"{model_name}: {exc}")
    except Exception as exc:
        errors.append(f"genai_client: {exc}")

    return None, " | ".join(errors[-2:]) if errors else "Bilinmeyen Gemini API hatası."


@dataclass
class AgentBrief:
    facts: dict[str, Any]
    executive_summary: str
    ishikawa_6m: dict[str, list[str]]
    actions: list[tuple[str, str, str, str]]
    used_llm: bool = False
    llm_error: str | None = None
    notes: list[str] = field(default_factory=list)


def generate_agent_brief(df: pd.DataFrame, user_notes: list[str] | None = None) -> AgentBrief:
    meta = detect_schema_and_domain(df)
    facts = _build_domain_facts(df, meta)
    notes = list(user_notes or [])

    exec_summary = " ".join(facts["summary_bullets"])
    ishikawa = facts["ishikawa_6m"]
    actions = facts["actions"]
    used_llm = False
    llm_error: str | None = None

    compact = {
        "domain": facts["domain"],
        "row_count": facts["row_count"],
        "top_error": facts["top_error"],
        "top_machine": facts["top_machine"],
        "top3_share": facts["top3_share"],
        "ooc_count": facts["ooc_count"],
        "hygiene": facts["hygiene"],
        "pareto": facts["pareto_rows"][:5],
        "drivers": facts["top_drivers"][:6],
        "findings_summary": exec_summary,
        "computed_actions": actions,
        "user_decisions": notes[-5:],
    }
    prompt = (
        "Sen kıdemli bir endüstri ve kalite mühendisisin. Aşağıdaki doğrulanmış veri özetine göre Türkçe olarak "
        "yalnızca geçerli bir JSON döndür:\n"
        '{"executive_summary":"2-3 cümle net mühendislik yorumu",'
        '"ishikawa_6m":{"Makine":["..."],"Metot":["..."],"Malzeme":["..."],"Ölçüm":["..."],"İnsan":["..."],"Çevre":["..."]},'
        '"actions":[["P1 - Yüksek","somut aksiyon ve yöntem","beklenen etki","sorumlu"]]}\n'
        f"VERİ: {json.dumps(compact, ensure_ascii=False)}"
    )
    raw, err = _call_gemini_with_error(prompt)
    llm_error = err
    if raw:
        try:
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            parsed = json.loads(m.group(0) if m else raw)
            if parsed.get("executive_summary"):
                exec_summary = str(parsed["executive_summary"])
            if isinstance(parsed.get("ishikawa_6m"), dict):
                ishikawa = {str(k): [str(x) for x in v[:2]] for k, v in parsed["ishikawa_6m"].items()}
            if not facts["findings"] and isinstance(parsed.get("actions"), list) and parsed["actions"]:
                actions = [tuple(str(x) for x in row[:4]) for row in parsed["actions"] if len(row) >= 4]
            used_llm = True
            llm_error = None
        except Exception as exc:
            llm_error = f"JSON ayrıştırma hatası: {exc}"

    return AgentBrief(
        facts=facts,
        executive_summary=exec_summary,
        ishikawa_6m=ishikawa,
        actions=actions,
        used_llm=used_llm,
        llm_error=llm_error,
        notes=notes,
    )


def answer_user_question(
    question: str,
    df: pd.DataFrame,
    brief: AgentBrief,
    chat_history: list[dict[str, str]] | None = None,
) -> str:
    facts = brief.facts
    recent_turns = (chat_history or [])[-6:]
    compact = {
        "domain": facts["domain"],
        "kpis": facts["kpis"],
        "top_error": facts["top_error"],
        "top_machine": facts["top_machine"],
        "top3_share": facts["top3_share"],
        "ooc_count": facts["ooc_count"],
        "pareto": facts["pareto_rows"][:5],
        "drivers": facts["top_drivers"][:6],
        "spc_summary": facts["spc_summary"],
        "findings_summary": brief.executive_summary,
        "actions": brief.actions,
    }
    prompt = (
        "Sen kıdemli bir endüstri ve süreç mühendisliği AI asistanısın. "
        "Sadece verilen doğrulanmış rakamlara dayanarak Türkçe, net ve aksiyon odaklı yanıt ver. "
        "Veri dışında sayı uydurma.\n"
        f"VERİ ÖZETİ: {json.dumps(compact, ensure_ascii=False)}\n"
        f"SON SOHBET: {json.dumps(recent_turns, ensure_ascii=False)}\n"
        f"KULLANICI SORUSU: {question}"
    )
    llm_ans, err = _call_gemini_with_error(prompt)
    if llm_ans:
        brief.used_llm = True
        brief.llm_error = None
        return llm_ans

    brief.llm_error = err
    q = question.lower()
    if facts["findings"] and any(k in q for k in ("öner", "çözüm", "aksiyon", "ne yap")):
        return "\n".join(f"- **{a[0]}** {a[1]}. {a[2]}." for a in brief.actions)
    if facts["findings"] and any(k in q for k in ("vardiya", "makine", "risk", "en kötü", "araç", "gecik", "neden", "trafik")):
        return brief.executive_summary
    if any(k in q for k in ("makine", "hat", "en kötü", "risk", "sapma")):
        if facts["top_machine"]:
            return f"Mevcut veride en yüksek pozitif sapma **{facts['top_machine']}** kırılımında görülüyor. Öncelikle bu makinede parametre/bakım ve vardiya karşılaştırması yapılmasını öneririm."
    if any(k in q for k in ("hata", "pareto", "neden", "öncelik")):
        if facts["top_error"]:
            return f"Lider problem **{facts['top_error']}**; ilk 3 kategori toplam etkinin **%{facts['top3_share']:.1f}**'ini oluşturuyor. Müdahaleye buradan başlamak en hızlı geri dönüşü verir."
    if any(k in q for k in ("spc", "kararlı", "ooc", "kontrol")):
        return facts["spc_summary"] or f"Aykırı / kontrol dışı kayıt sayısı: **{facts['ooc_count']}**."
    return (
        f"**Yönetici Özeti:** {brief.executive_summary}\n\n"
        f"*(Canlı Gemini yanıtı alınamadı — Tanı: `{err or 'Bilinmiyor'}`)*"
    )
