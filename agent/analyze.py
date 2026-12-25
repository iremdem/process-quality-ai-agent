"""Plana göre tüm sayıları hesaplar. Yapay zekâ burada sayı üretmez."""
from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd

from .data import has
from .plan import BAD, Plan

EMPTY = "(boş)"
NO_PROBLEM = {EMPTY, "hata yok", "no defect", "yok", "none"}


def is_type(dim: str, plan: Plan) -> bool:
    """Hata türü / neden gibi sütunlar: oran değil, sorunlu adedin dağılımı anlamlıdır."""
    return plan.kind in ("oran", "ikili") and has(dim, "neden", "reason", "cause", "sebep", "turu", "type")


def prepare(df: pd.DataFrame, plan: Plan) -> pd.DataFrame:
    """Her kayıt: pay (_n), payda (_d), tarih (_t) ve kırılımlar (metin)."""
    w = pd.DataFrame(index=df.index)
    w["_n"] = pd.to_numeric(df[plan.value], errors="coerce")
    w["_d"] = pd.to_numeric(df[plan.base], errors="coerce") if plan.kind == "oran" else 1.0
    w["_t"] = pd.to_datetime(df[plan.date], errors="coerce") if plan.date else pd.NaT
    for d in plan.dims:
        w[d] = df[d].astype(object).where(df[d].notna(), EMPTY).astype(str)
    return w[w["_n"].notna() & w["_d"].notna() & (w["_d"] > 0)].reset_index(drop=True)


def scale(plan: Plan) -> float:
    return 100.0 if plan.kind in ("oran", "ikili") else 1.0


def measure(w: pd.DataFrame, plan: Plan) -> float:
    if not len(w):
        return 0.0
    if plan.kind == "toplam":
        return float(w["_n"].sum())
    return float(w["_n"].sum() / w["_d"].sum() * scale(plan))


def fmt(x: float, plan: Plan) -> str:
    if plan.kind in ("oran", "ikili"):
        return "%" + f"{x:.2f}".replace(".", ",")
    return f"{x:,.0f}".replace(",", ".") if abs(x) >= 100 else f"{x:.2f}".replace(".", ",")


def breakdown(w: pd.DataFrame, plan: Plan, cols: list[str]) -> list[dict[str, Any]]:
    g = w.groupby(cols)[["_n", "_d"]].sum()
    count = w.groupby(cols).size()
    out = []
    total_n, total_d = w["_n"].sum(), w["_d"].sum()
    for key, r in g.iterrows():
        name = " / ".join(map(str, key)) if isinstance(key, tuple) else str(key)
        value = r["_n"] if plan.kind == "toplam" else r["_n"] / r["_d"] * scale(plan)
        rest_d = total_d - r["_d"]
        excess = float(r["_n"] - r["_d"] * (total_n - r["_n"]) / rest_d) if rest_d > 0 and plan.kind != "toplam" else 0.0
        out.append({"name": name, "key": key if isinstance(key, tuple) else (key,), "value": float(value),
                    "count": int(count[key]), "sum": float(r["_n"]), "base": float(r["_d"]), "excess": excess})
    return sorted(out, key=lambda x: x["value"], reverse=True)


def significant(item: dict, w: pd.DataFrame, plan: Plan) -> bool:
    """Grup genelden rastlantıyla açıklanamayacak kadar ayrışıyor mu (3 sigma)."""
    total = measure(w, plan)
    if item["count"] < 10 or plan.kind == "toplam":
        return False
    if plan.kind in ("oran", "ikili"):
        p = total / 100
        sigma = np.sqrt(max(p * (1 - p), 0) / item["base"]) * 100
    else:
        sigma = w["_n"].std(ddof=1) / np.sqrt(item["count"])
    diff = item["value"] - total
    bad = diff > 0 if plan.lower_is_better else diff < 0
    return bool(bad and sigma > 0 and abs(diff) > 3 * sigma)


def monthly(w: pd.DataFrame, plan: Plan, focus: dict | None) -> list[dict[str, Any]]:
    t = w[w["_t"].notna()]
    out: list[dict[str, Any]] = []
    prev = None
    for month, g in t.groupby(t["_t"].dt.strftime("%Y-%m")):
        item = {"month": month, "value": measure(g, plan), "count": len(g), "days": int(g["_t"].dt.date.nunique()),
                "delta": None, "driver": "", "focus": None}
        if focus:
            sel = g
            for col, val in zip(focus["cols"], focus["key"]):
                sel = sel[sel[col] == val]
            item["focus"] = measure(sel, plan) if len(sel) else None
        if plan.dims:
            den = 1.0 if plan.kind == "toplam" else g["_d"].sum() / scale(plan)
            parts = g.groupby(plan.dims[0])["_n"].sum() / den
        else:
            parts = pd.Series(dtype=float)
        if prev is not None:
            item["delta"] = item["value"] - prev[0]
            if len(parts) and plan.kind != "ortalama":
                change = parts.sub(prev[1], fill_value=0)
                key = change.idxmax() if item["delta"] >= 0 else change.idxmin()
                item["driver"] = f"{plan.dims[0]} {key}"
        out.append(item)
        prev = (item["value"], parts)
    return out


def control(w: pd.DataFrame, plan: Plan) -> list[dict[str, Any]]:
    """Günlük kontrol grafiği: oranlarda p-grafiği, diğerlerinde bireysel değer grafiği."""
    t = w[w["_t"].notna()]
    groups = [(str(k), g) for k, g in t.groupby(t["_t"].dt.strftime("%Y-%m-%d"))]
    if len(groups) < 8:
        return []
    values = np.array([measure(g, plan) for _, g in groups])
    center = measure(t, plan) if plan.kind in ("oran", "ikili") else float(values.mean())
    sigma_i = float(np.abs(np.diff(values)).mean() / 1.128)
    points = []
    for (day, g), v in zip(groups, values):
        if plan.kind in ("oran", "ikili"):
            p = center / 100
            sigma = float(np.sqrt(max(p * (1 - p), 0) / g["_d"].sum()) * 100)
        else:
            sigma = sigma_i
        ucl, lcl = center + 3 * sigma, max(0.0, center - 3 * sigma) if values.min() >= 0 else center - 3 * sigma
        points.append({"x": day, "y": float(v), "c": center, "u": float(ucl), "l": float(lcl),
                       "out": bool(v > ucl or v < lcl)})
    return points


def warnings_for(w: pd.DataFrame, plan: Plan, groups: dict) -> list[str]:
    notes = []
    if len(w) < 30:
        notes.append(f"Yalnızca {len(w)} kayıt var; sonuçlar güvenilir olmayabilir.")
    if plan.kind == "ikili":
        for dim, items in groups.items():
            full = [i for i in items if i["count"] >= 10 and i["value"] in (0.0, 100.0)]
            if full:
                notes.append(f"{dim} = {', '.join(i['name'] for i in full)} kayıtlarında oran %{full[0]['value']:.0f}. "
                             "Bu alan sonucun kendisi ya da kaynağı olabilir; neden saymadan önce doğrula.")
        for dim in plan.dims:
            if has(dim, "neden", "reason", "cause", "sebep"):
                filled = int(((w["_n"] == 0) & (w[dim] != EMPTY)).sum())
                missing = int(((w["_n"] == 1) & (w[dim] == EMPTY)).sum())
                if filled and missing:
                    notes.append(f"{dim} tutarsız: sorunsuz {filled} kayıtta neden yazılı, sorunlu {missing} kayıtta boş.")
    months = w["_t"].dropna().dt.strftime("%Y-%m")
    if months.nunique() > 1:
        days = w[w["_t"].notna()].groupby(months)["_t"].apply(lambda s: s.dt.date.nunique())
        if days.iloc[-1] < 0.6 * days.median():
            notes.append(f"Son ay ({days.index[-1]}) eksik görünüyor; toplamları diğer aylarla karşılaştırırken dikkat et.")
    return notes


def analyze(df: pd.DataFrame, plan: Plan) -> dict[str, Any]:
    w = prepare(df, plan)
    if not len(w):
        raise ValueError("Seçilen sütunlarda analiz edilebilir kayıt yok.")
    total = measure(w, plan)
    groups = {d: breakdown(w, plan, [d]) for d in plan.dims}
    # Sorun odakları: tekli ve ikili kırılımlar
    candidates = []
    outcome_like = {d for d, items in groups.items() if any(i["value"] in (0.0, 100.0) and i["count"] >= 10 for i in items)}
    # Değerleri sonucun kendisini söyleyen sütun (ör. "Delayed") neden sayılmaz
    usable = [d for d in plan.dims if not is_type(d, plan)
              and not (d in outcome_like and any(has(str(v), *BAD) for v in w[d].unique()))]
    for cols in [[d] for d in usable] + [list(c) for c in combinations(usable, 2)]:
        for item in breakdown(w, plan, cols):
            if EMPTY not in item["key"] and significant(item, w, plan):
                candidates.append({**item, "cols": cols, "label": " + ".join(f"{c}={v}" for c, v in zip(cols, item["key"]))})
    # Hem etkisi büyük hem de genelden uzak olan önce gelsin
    candidates.sort(key=lambda x: abs(x["excess"] * (x["value"] - total)), reverse=True)

    # Birbirini açıklayan odakları ele: öncekiler çıkarılınca hâlâ ayrışanlar kalsın
    focuses: list[dict] = []
    rest = w
    for c in candidates:
        sel = rest
        for col, val in zip(c["cols"], c["key"]):
            sel = sel[sel[col] == val]
        if len(sel) < 10:
            continue
        again = next((i for i in breakdown(rest, plan, c["cols"]) if i["key"] == c["key"]), None)
        if again and significant(again, rest, plan):
            focuses.append({**c, "extra": again["excess"]})  # öncekilerle örtüşmeyen fazla
            rest = rest.drop(sel.index)
        if len(focuses) == 3:
            break

    lead = focuses[0] if focuses else None
    heat = None
    if len(usable) >= 2:
        a, b = (lead["cols"] if lead and len(lead["cols"]) == 2 else usable[:2])
        cells = {i["key"]: i["value"] for i in breakdown(w, plan, [a, b])}
        rows, cols = sorted(w[a].unique())[:10], sorted(w[b].unique())[:8]
        heat = {"a": a, "b": b, "rows": rows, "cols": cols, "cells": [[cells.get((r, c)) for c in cols] for r in rows]}

    months = monthly(w, plan, lead)
    points = control(w, plan)
    actions = []
    for i, f in enumerate(focuses):
        effect = (f"Diğerlerinin seviyesine gelirse yaklaşık {abs(f['extra']):.0f} birim {plan.value} azalır"
                  if plan.kind in ("oran", "ikili") and plan.lower_is_better else
                  f"Mevcut {fmt(f['value'], plan)}, genel {fmt(total, plan)}")
        actions.append((f"P{1 if i == 0 else 2}", f"{f['label']}: kayıtları diğerleriyle karşılaştır, 5 Neden uygula", effect))
    if not focuses and plan.kind == "toplam" and groups:
        d = plan.dims[0]
        best, worst = groups[d][0], groups[d][-1]
        actions.append(("P1", f"{d} = {worst['name']}: düşük sonucun nedenini incele", f"En yüksek {best['name']}: {fmt(best['value'], plan)}"))
    if not actions:
        actions.append(("P2", "Belirgin ayrışan grup yok; süreç genelinde iyileştirme hedefle", "Genel göstergede iyileşme"))
    actions.append(("P3", f"{plan.title} göstergesini aylık takip et", "Değişim erken görülür"))

    composition = None
    types = [d for d in plan.dims if is_type(d, plan)]
    if types:
        d = next((x for x in types if not has(x, "neden", "reason", "cause", "sebep")), types[0])
        g = w[~w[d].str.lower().isin(NO_PROBLEM)].groupby(d)["_n"].sum().sort_values(ascending=False)
        if len(g) > 1 and g.sum() > 0:
            composition = {"dim": d, "items": [(str(k), float(v)) for k, v in g.items()]}

    summary = f"{plan.title}: {fmt(total, plan)} ({len(w)} kayıt)."
    if lead:
        summary += f" En belirgin odak {lead['label']}: {fmt(lead['value'], plan)}."
    elif plan.kind == "toplam" and groups:
        top = groups[plan.dims[0]][0]
        summary += f" En yüksek {plan.dims[0]}: {top['name']} ({fmt(top['value'], plan)})."
    else:
        summary += " Rastlantıdan belirgin biçimde ayrışan bir grup bulunmadı."
    if len(months) > 1:
        summary += f" İlk ay {fmt(months[0]['value'], plan)}, son ay {fmt(months[-1]['value'], plan)}."

    return {"plan": plan, "composition": composition, "types": types, "records": len(w), "total": total, "sum": float(w["_n"].sum()), "groups": groups,
            "focuses": focuses, "heat": heat, "months": months, "control": points, "actions": actions,
            "warnings": warnings_for(w, plan, groups), "summary": summary, "frame": w}
