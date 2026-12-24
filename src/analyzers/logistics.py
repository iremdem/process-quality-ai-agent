"""Sevkiyat gecikmesi verisi için ortak bulgular."""
from __future__ import annotations

from typing import Any
import pandas as pd


def _col(df: pd.DataFrame, *names: str) -> str | None:
    lower = {str(c).lower(): c for c in df.columns}
    return next((lower[n] for n in names if n in lower), None)


def build_logistics_findings(df: pd.DataFrame) -> dict[str, Any] | None:
    delay = _col(df, "logistics_delay", "delay", "gecikme")
    asset = _col(df, "asset_id", "truck_id", "arac", "araç")
    if not delay or not asset or not set(df[delay].dropna().unique()) <= {0, 1}:
        return None
    w = df.dropna(subset=[delay]).copy()
    cols = {"Araç": asset, "Trafik": _col(df, "traffic_status", "trafik"),
            "Sevkiyat durumu": _col(df, "shipment_status", "durum"),
            "Kayıtlı neden": _col(df, "logistics_delay_reason", "delay_reason", "gecikme_nedeni")}
    cols = {k: v for k, v in cols.items() if v}
    for c in cols.values():
        w[c] = w[c].fillna("(boş)").astype(str)
    n, late = len(w), int(w[delay].sum())
    if not n or not late:
        return None
    rate = late / n * 100

    def table(col: str) -> list[tuple[str, int, float]]:
        g = w.groupby(col)[delay].agg(["size", "mean"]).sort_values("mean", ascending=False)
        return [(str(k), int(r["size"]), float(r["mean"] * 100)) for k, r in g.iterrows()]

    groups = {label: table(col) for label, col in cols.items()}
    actions: list[tuple[str, str, str, str]] = []
    warnings: list[str] = []
    main = ""

    traffic = cols.get("Trafik")
    if traffic:
        name, size, r = groups["Trafik"][0]
        rest = w[w[traffic] != name][delay]
        if len(rest) and r - rest.mean() * 100 > 10:
            avoidable = size * (r / 100 - rest.mean())
            main = f"Trafik '{name}' olan {size} sevkiyatta gecikme %{r:.1f}, diğerlerinde %{rest.mean() * 100:.1f}."
            actions.append(("P1 - Yüksek", f"Trafik '{name}' uyarısında alternatif rota ve çıkış saati planla",
                            f"Üst sınır: yaklaşık {avoidable:.0f} gecikme önlenebilir", "Operasyon / Planlama"))
            if r == 100:
                warnings.append(f"Trafik '{name}' kayıtlarının tamamı gecikmiş. Gecikme etiketi bu alandan üretilmiş olabilir; kaynağını doğrula.")

    status = cols.get("Sevkiyat durumu")
    if status and any(r == 100 for _, _, r in groups["Sevkiyat durumu"]):
        warnings.append("'Delayed' durumundaki kayıtlar zaten gecikmeli sayılıyor: bu alan neden değil, sonuçtur.")

    reason = cols.get("Kayıtlı neden")
    if reason:
        on_time = w[w[delay] == 0]
        filled = int((on_time[reason] != "(boş)").sum())
        missing = int(((w[delay] == 1) & (w[reason] == "(boş)")).sum())
        if filled or missing:
            warnings.append(f"Neden kaydı tutarsız: zamanında olan {filled} sevkiyatta neden yazılı, "
                            f"geciken {missing} sevkiyatta neden boş. Bu alana göre kök neden çıkarılmamalı.")
            actions.append(("P1 - Yüksek", "Gecikme nedenini yalnızca gecikme olduğunda ve zorunlu alan olarak kaydet",
                            "Gerçek kök neden analizi yapılabilir", "Operasyon / IT"))

    assets = groups["Araç"]
    spread = 2 * (rate / 100 * (1 - rate / 100) / (n / len(assets))) ** 0.5 * 100
    close = [a for a in assets if abs(a[2] - rate) > spread]
    asset_note = (f"Ortalamadan belirgin ayrışan araç: {', '.join(a[0] for a in close)}." if close
                  else f"Araçlar arasında belirgin fark yok (%{assets[-1][2]:.1f} - %{assets[0][2]:.1f}); sorun araca özgü görünmüyor.")
    actions.append(("P2 - Orta", "Gecikme oranını haftalık, araç ve trafik durumuna göre takip et",
                    "İyileşme ya da kötüleşme erken görülür", "Operasyon"))

    monthly: list[tuple[str, int, int, float]] = []
    wait_col, date_col = _col(df, "waiting_time", "bekleme_suresi"), _col(df, "timestamp", "date", "tarih")
    if date_col:
        t = pd.to_datetime(w[date_col], errors="coerce")
        g = w[t.notna()].groupby(t.dropna().dt.strftime("%Y-%m"))[delay].agg(["size", "sum"])
        monthly = [(k, int(r["size"]), int(r["sum"]), float(r["sum"] / r["size"] * 100)) for k, r in g.iterrows()]

    return {
        "kind": "logistics", "records": n, "late": late, "rate": rate,
        "wait": float(pd.to_numeric(w[wait_col], errors="coerce").mean()) if wait_col else None,
        "cols": cols, "delay_col": delay, "date_col": date_col, "groups": groups, "monthly": monthly,
        "warnings": warnings, "asset_note": asset_note, "actions": actions,
        "summary": f"Gecikme oranı %{rate:.1f} ({late}/{n} sevkiyat). {main} {asset_note}".replace("  ", " "),
    }
