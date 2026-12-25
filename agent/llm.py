"""Gemini: planı önerir, sonuçları yorumlar ve soruları yanıtlar. Sayı hesaplamaz."""
from __future__ import annotations

import json
import os
import re
from typing import Any

import pandas as pd

from .analyze import fmt
from .plan import Plan, valid

MODELS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite")


def api_key() -> str:
    try:
        import streamlit as st

        if "GEMINI_API_KEY" in st.secrets:
            return str(st.secrets["GEMINI_API_KEY"]).strip()
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "").strip()


def ask(prompt: str) -> tuple[str | None, str | None]:
    key = api_key()
    if not key:
        return None, "GEMINI_API_KEY tanımlı değil."
    error = "Yanıt alınamadı."
    try:
        from google import genai

        client = genai.Client(api_key=key)
        for model in MODELS:
            try:
                text = (client.models.generate_content(model=model, contents=prompt).text or "").strip()
                if text:
                    return text, None
            except Exception as exc:
                error = f"{model}: {exc}"
    except Exception as exc:
        error = str(exc)
    return None, error[:300]


def _json(text: str | None) -> Any:
    try:
        return json.loads(re.search(r"\{.*\}", text, re.DOTALL).group(0))
    except Exception:
        return None


def refine_plan(df: pd.DataFrame, plan: Plan) -> Plan:
    cols = {c: {"tip": str(df[c].dtype), "örnek": [str(v) for v in df[c].dropna().unique()[:4]]} for c in df.columns}
    text, _ = ask(
        "Bir veri analisti olarak bu tablo için analiz planını düzelt. Yalnızca JSON döndür, anahtarlar: "
        "kind (oran|ikili|toplam|ortalama), value, base (yalnız oran için), date, dims (en çok 6), lower_is_better. "
        "Sütun adlarını aynen kullan; koordinat ve kimlik sütunlarını gösterge yapma.\n"
        f"SÜTUNLAR: {json.dumps(cols, ensure_ascii=False)}\nMEVCUT PLAN: {json.dumps(plan.to_dict(), ensure_ascii=False)}")
    data = _json(text)
    if not isinstance(data, dict):
        return plan
    try:
        new = Plan(data["kind"], data["value"], data.get("base") if data["kind"] == "oran" else None, data.get("date"),
                   [d for d in data.get("dims", []) if d != data["value"]][:6], bool(data.get("lower_is_better", True)))
        return new if valid(new, df) else plan
    except Exception:
        return plan


def context(r: dict) -> str:
    plan = r["plan"]
    return json.dumps({
        "gösterge": plan.title, "genel": fmt(r["total"], plan), "özet": r["summary"], "uyarılar": r["warnings"],
        "odaklar": [{"grup": f["label"], "değer": fmt(f["value"], plan), "kayıt": f["count"]} for f in r["focuses"]],
        "kırılımlar": {d: [[i["name"], fmt(i["value"], plan), i["count"]] for i in items[:12]] for d, items in r["groups"].items()},
        "aylar": [[m["month"], fmt(m["value"], plan)] for m in r["months"][-12:]],
        "aksiyonlar": r["actions"]}, ensure_ascii=False)


def ideas(r: dict) -> list[str]:
    """Alana özgü olası neden ve çözüm fikirleri (hipotez)."""
    text, _ = ask("Aşağıdaki doğrulanmış sonuçlar için Türkçe, en çok 5 madde olası neden ve çözüm öner. Her madde en çok "
                  "200 karakter. Yeni sayı uydurma. Yalnızca JSON: {\"ideas\": [\"...\"]}\n" + context(r))
    data = _json(text)
    return [str(x)[:220] for x in data.get("ideas", [])][:5] if isinstance(data, dict) else []


def answer(question: str, r: dict, history: list[dict], decisions: list[str]) -> str:
    text, error = ask(
        "Kıdemli bir endüstri mühendisi asistanısın. Türkçe, kısa ve aksiyon odaklı yanıtla. Yalnızca verilen rakamları "
        "kullan; veride olmayan bir şey sorulursa bunu söyle. Nedenleri hipotez olarak sun. Eksik bilgi ve karar "
        f"gerektiren noktaları belirt.\nSONUÇLAR: {context(r)}\nKARARLAR: {decisions}\n"
        f"SOHBET: {[(m['role'], m['content'][:500]) for m in history[-6:]]}\nSORU: {question}")
    if text:
        return text
    lines = "\n".join(f"- **{a[0]}** {a[1]}. {a[2]}." for a in r["actions"])
    return f"{r['summary']}\n\n{lines}\n\n*(Gemini yanıtı alınamadı: {error})*"
