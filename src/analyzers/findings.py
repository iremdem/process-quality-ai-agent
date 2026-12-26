"""Üretim kalitesi verisinden tüm çıktıların ortak kullandığı bulgular."""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

NEUTRAL = {"hata yok", "no defect", "yok", "none"}


def _rates(df: pd.DataFrame, cols: list[str], p: str, d: str) -> pd.DataFrame:
    g = df.groupby(cols)[[p, d]].sum()
    g = g[g[p] > 0]
    g["rate"] = g[d] / g[p] * 100
    # Fazla hata: grup, geri kalan üretimin oranında çalışsaydı olmayacak adet
    rest = (df[d].sum() - g[d]) / (df[p].sum() - g[p]).replace(0, np.nan)
    g["excess"] = g[d] - g[p] * rest
    return g.sort_values("rate", ascending=False)


def _periods(w: pd.DataFrame, meta: dict[str, Any], p: str, d: str, m: str, s: str, top: tuple) -> list[dict[str, Any]]:
    """Ay ay değişim: oran, en çok katkı yapan makine/vardiya, lider hata."""
    if not meta.get("date_col"):
        return []
    t = w.assign(_t=pd.to_datetime(w[meta["date_col"]], errors="coerce")).dropna(subset=["_t"])
    err = meta.get("error_col")
    out: list[dict[str, Any]] = []
    prev = None
    for month, g in t.groupby(t["_t"].dt.strftime("%Y-%m")):
        prod, bad = float(g[p].sum()), float(g[d].sum())
        parts = g.groupby([m, s])[d].sum() / prod * 100  # toplamı ayın hata oranıdır
        combo = g[(g[m] == top[0]) & (g[s] == top[1])]
        item = {"month": month, "days": int(g["_t"].dt.date.nunique()), "prod": prod, "def": bad,
                "rate": bad / prod * 100, "delta": None, "clear": False, "driver": "", "driver_delta": 0.0,
                "combo_rate": float(combo[d].sum() / combo[p].sum() * 100) if combo[p].sum() else None,
                "top_error": ""}
        if err:
            e = g[~g[err].astype(str).str.strip().str.lower().isin(NEUTRAL)].groupby(err)[d].sum()
            item["top_error"] = str(e.idxmax()) if len(e) else ""
        if prev:
            item["delta"] = item["rate"] - prev["rate"]
            pb = (bad + prev["def"]) / (prod + prev["prod"])
            item["clear"] = abs(item["delta"]) / 100 > 2 * np.sqrt(pb * (1 - pb) * (1 / prod + 1 / prev["prod"]))
            change = parts.sub(prev["parts"], fill_value=0)
            key = change.idxmax() if item["delta"] >= 0 else change.idxmin()
            item["driver"], item["driver_delta"] = f"{key[0]} / {key[1]}", float(change[key])
        item["parts"] = parts
        out.append(item)
        prev = item
    for item in out:
        item.pop("parts")
    return out


def build_findings(df: pd.DataFrame, meta: dict[str, Any]) -> dict[str, Any] | None:
    p, d, m, s = (meta.get(k) for k in ("prod_col", "defect_col", "machine_col", "shift_col"))
    if meta.get("domain") != "manufacturing_quality" or not all((p, d, m, s)) or len({p, d, m, s}) < 4:
        return None
    w = df.copy()
    w[p] = pd.to_numeric(w[p], errors="coerce").fillna(0)
    w[d] = pd.to_numeric(w[d], errors="coerce").fillna(0)
    w = w[w[p] > 0]
    total_p, total_d = float(w[p].sum()), float(w[d].sum())
    if not total_p or not total_d or w[m].nunique() < 2 or w[s].nunique() < 2:
        return None
    rate = total_d / total_p * 100

    combo = _rates(w, [m, s], p, d)
    (top_m, top_s), top = combo.index[0], combo.iloc[0]
    others = w[~((w[m] == top_m) & (w[s] == top_s))]

    # Ürün ve lot: en kötü kombinasyon dışarıda bırakılınca da yüksek mi?
    checks = []
    for key, label in (("product_col", "Ürün"), ("lot_col", "Lot")):
        col = meta.get(key)
        if not col:
            continue
        g = _rates(w, [col], p, d)
        name, row = g.index[0], g.iloc[0]
        name = name[0] if isinstance(name, tuple) else name
        o = others[others[col] == name]
        other_rate = float(o[d].sum() / o[p].sum() * 100) if o[p].sum() else 0.0
        checks.append({"label": label, "name": str(name), "rate": float(row.rate),
                       "excess": float(row.excess), "rate_without_top": other_rate})

    pareto: list[tuple[str, float, float]] = []
    err = meta.get("error_col")
    if err:
        e = w[~w[err].astype(str).str.strip().str.lower().isin(NEUTRAL)]
        g = e.groupby(err)[d].sum().sort_values(ascending=False)
        pareto = [(str(k), float(v), float(c)) for k, v, c in zip(g.index, g, g.cumsum() / g.sum() * 100)]

    # p-kontrol grafiği (kayıt bazında)
    pbar = total_d / total_p
    z = (w[d] / w[p] - pbar) / np.sqrt(pbar * (1 - pbar) / w[p])
    high, low = int((z > 3).sum()), int((z < -3).sum())

    monthly: list[tuple[str, float]] = []
    if meta.get("date_col"):
        t = w.assign(_t=pd.to_datetime(w[meta["date_col"]], errors="coerce")).dropna(subset=["_t"])
        g = t.groupby(t["_t"].dt.strftime("%Y-%m"))[[p, d]].sum()
        monthly = [(k, float(r[d] / r[p] * 100)) for k, r in g.iterrows()]

    combo_name = f"{top_m} / {top_s}"
    actions = [("P1 - Yüksek",
                f"{combo_name}: 2 hafta boyunca ayar, bakım ve devir-teslim kayıtlarını diğer vardiyalarla karşılaştır (5 Neden)",
                f"Diğer üretimin oranına inerse yaklaşık {top.excess:.0f} hatalı adet azalır (%{top.excess / total_d * 100:.1f})",
                "Bakım + Vardiya amiri")]
    for c in checks:
        how = "proses parametreleri ve kalıp/aparat kontrolü" if c["label"] == "Ürün" else "girdi kalite kontrolü ve tedarikçi incelemesi"
        if c["rate_without_top"] <= rate:
            # Etki en kötü kombinasyon çıkarılınca kayboluyor: ayrı bir neden gibi sunma
            actions.append(("P3 - İzle", f"{c['label']} {c['name']}: önce {combo_name} incelemesiyle birlikte kontrol et",
                            f"{combo_name} hariç oran %{c['rate_without_top']:.2f}; ayrı bir sorun olduğu görülmüyor", "Kalite Müh."))
            continue
        actions.append(("P1 - Yüksek" if c["excess"] > 0.05 * total_d else "P2 - Orta",
                        f"{c['label']} {c['name']}: {how}",
                        f"Oran %{c['rate']:.2f}; diğerleriyle eşitlenirse yaklaşık {c['excess']:.0f} hatalı adet azalır",
                        "Kalite Müh."))
    if pareto:
        method = "ölçüm sistemi analizi (Gauge R&R) ve kalibrasyon" if "ölçü" in pareto[0][0].lower() else "5 Neden ve Poka-Yoke"
        actions.append(("P2 - Orta", f"{pareto[0][0]}: {method}",
                        f"Hataların %{pareto[0][1] / total_d * 100:.1f}'ini oluşturan kalem hedeflenir", "Kalite / Üretim"))

    actions.sort(key=lambda a: a[0])
    extra = "".join(f" {c['label']} {c['name']} da yüksek (%{c['rate']:.2f}) ve bu durum {combo_name} dışında da sürüyor."
                    for c in checks if c["rate_without_top"] > rate)

    return {
        "cols": {"prod": p, "def": d, "machine": m, "shift": s},
        "total_prod": total_p, "total_def": total_d, "rate": rate,
        "combo_name": combo_name, "combo_rate": float(top.rate), "combo_excess": float(top.excess),
        "heat_rows": [str(x) for x in sorted(w[m].unique())],
        "heat_cols": [str(x) for x in sorted(w[s].unique())],
        "heat": {f"{a}|{b}": float(r) for (a, b), r in combo["rate"].items()},
        "machines": [(str(k[0] if isinstance(k, tuple) else k), float(r)) for k, r in _rates(w, [m], p, d)["rate"].items()],
        "checks": checks, "periods": _periods(w, meta, p, d, m, s, (top_m, top_s)),
        "target_rate": (total_d - 0.5 * max(float(top.excess), 0.0)) / total_p * 100,
        "pareto": pareto, "monthly": monthly,
        "ooc_high": high, "ooc_low": low, "records": len(w),
        "actions": actions,
        "summary": (f"Genel hata oranı %{rate:.2f}. En yüksek oran {combo_name} kombinasyonunda (%{top.rate:.2f}); "
                    f"p-grafiğinde {len(w)} kaydın {high} tanesi üst kontrol sınırının üzerinde." + extra),
    }
