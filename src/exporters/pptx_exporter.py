from __future__ import annotations

import io
import math
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

NAVY = RGBColor(0x1B, 0x36, 0x5D)
SLATE = RGBColor(0x4A, 0x60, 0x7A)
RED = RGBColor(0xC0, 0x39, 0x2B)
TEAL = RGBColor(0x16, 0xA0, 0x85)
AMBER = RGBColor(0xD9, 0x77, 0x06)
BG = RGBColor(0xF3, 0xF4, 0xF6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEXT_DARK = RGBColor(0x1F, 0x29, 0x37)
BORDER = RGBColor(0xE5, 0xE7, 0xEB)


def _safe_num(val: Any, default: float = 0.0) -> float:
    try:
        n = float(val)
        return default if (math.isnan(n) or math.isinf(n)) else n
    except Exception:
        return default


def _detect_columns(df: pd.DataFrame) -> dict[str, Any]:
    cols = list(df.columns)
    lower_map = {str(c).strip().lower(): c for c in cols}

    def pick(candidates: list[str]) -> str | None:
        for cand in candidates:
            if cand.lower() in lower_map:
                return lower_map[cand.lower()]
        return None

    date_col = pick(["tarih", "date", "timestamp", "zaman", "gun", "ay", "period"])
    num_cols: list[str] = []
    cat_cols: list[str] = []
    for c in cols:
        if c == date_col:
            continue
        if pd.to_numeric(df[c], errors="coerce").notna().mean() >= 0.7 and df[c].nunique(dropna=True) > 2:
            num_cols.append(c)
        elif 1 < df[c].nunique(dropna=True) <= 60:
            cat_cols.append(c)

    primary_num = (
        pick(["uretilen_adet", "üretilen_adet", "produced", "qty", "quantity", "tutar", "ciro", "revenue", "amount"])
        or (num_cols[0] if num_cols else None)
    )
    secondary_num = (
        pick(["hatali_adet", "hatalı_adet", "defects", "defect", "scrap", "fire", "gecikme", "delay"])
        or (num_cols[1] if len(num_cols) > 1 else None)
    )
    primary_cat = (
        pick(["hata_turu", "hata_türü", "defect_type", "kategori", "category", "urun", "ürün", "product", "asset_id", "arac", "makine"])
        or (cat_cols[0] if cat_cols else None)
    )
    secondary_cat = (
        pick(["makine", "machine", "vardiya", "shift", "traffic", "trafik", "bolge", "region", "durum", "status"])
        or (cat_cols[1] if len(cat_cols) > 1 else None)
    )
    return {
        "date_col": date_col,
        "num_cols": num_cols,
        "cat_cols": cat_cols,
        "primary_num": primary_num,
        "secondary_num": secondary_num,
        "primary_cat": primary_cat,
        "secondary_cat": secondary_cat,
    }


def _set_bg(slide: Any, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_header(slide: Any, title: str, subtitle: str) -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.95))
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.14), Inches(12.0), Inches(0.45))
    p = tb.text_frame.paragraphs[0]
    p.text = title
    p.font.size = Pt(22)
    p.font.bold = True
    p.font.color.rgb = WHITE

    tb2 = slide.shapes.add_textbox(Inches(0.6), Inches(0.55), Inches(12.0), Inches(0.32))
    p2 = tb2.text_frame.paragraphs[0]
    p2.text = subtitle
    p2.font.size = Pt(11)
    p2.font.color.rgb = RGBColor(0xDB, 0xEA, 0xFE)


def _add_kpi_card(
    slide: Any,
    left: float,
    top: float,
    w: float,
    h: float,
    label: str,
    value: str,
    sub: str,
    accent: RGBColor,
) -> None:
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(w), Inches(h))
    card.fill.solid()
    card.fill.fore_color.rgb = WHITE
    card.line.color.rgb = BORDER

    strip = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(0.08), Inches(h))
    strip.fill.solid()
    strip.fill.fore_color.rgb = accent
    strip.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(left + 0.2), Inches(top + 0.14), Inches(w - 0.3), Inches(h - 0.24))
    tf = tb.text_frame
    tf.word_wrap = True

    p1 = tf.paragraphs[0]
    p1.text = label.upper()
    p1.font.size = Pt(10)
    p1.font.bold = True
    p1.font.color.rgb = SLATE

    p2 = tf.add_paragraph()
    p2.text = value
    p2.font.size = Pt(24)
    p2.font.bold = True
    p2.font.color.rgb = accent
    p2.space_before = Pt(4)

    p3 = tf.add_paragraph()
    p3.text = sub
    p3.font.size = Pt(9.5)
    p3.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)
    p3.space_before = Pt(3)


def _fig_to_bytes(fig: plt.Figure) -> io.BytesIO:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180, bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    buf.seek(0)
    return buf


def _make_pareto_chart(pareto_rows: list[tuple[str, float, float]], metric_label: str) -> io.BytesIO | None:
    if not pareto_rows:
        return None
    labels = [r[0] for r in pareto_rows]
    vals = [r[1] for r in pareto_rows]
    cum = [r[2] for r in pareto_rows]

    fig, ax1 = plt.subplots(figsize=(7.6, 4.2))
    x = np.arange(len(labels))
    ax1.bar(x, vals, color="#1B365D", width=0.58, label=metric_label)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=18, ha="right", fontsize=9)
    ax1.set_ylabel(metric_label, color="#1B365D", fontsize=10)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    ax2 = ax1.twinx()
    ax2.plot(x, cum, color="#C0392B", marker="o", linewidth=2.2, label="Kümülatif %")
    ax2.axhline(80, color="#D97706", linestyle=":", linewidth=1.5)
    ax2.set_ylim(0, 108)
    ax2.set_ylabel("Kümülatif %", color="#C0392B", fontsize=10)
    ax2.spines["top"].set_visible(False)
    ax1.spines["top"].set_visible(False)
    return _fig_to_bytes(fig)


def _make_spc_chart(df: pd.DataFrame, meta: dict[str, Any]) -> io.BytesIO | None:
    d_col = meta["date_col"]
    p_num = meta["primary_num"]
    s_num = meta["secondary_num"]
    if not d_col or not p_num:
        return None

    tmp = df.copy()
    tmp["_dt"] = pd.to_datetime(tmp[d_col], errors="coerce")
    tmp["_n1"] = pd.to_numeric(tmp[p_num], errors="coerce").fillna(0)
    tmp["_n2"] = pd.to_numeric(tmp[s_num], errors="coerce").fillna(0) if s_num else tmp["_n1"]
    tmp = tmp.dropna(subset=["_dt"]).sort_values("_dt")
    if len(tmp) < 4:
        return None

    daily = tmp.groupby(tmp["_dt"].dt.strftime("%m-%d"), as_index=False)[["_n1", "_n2"]].sum().tail(25)
    if s_num:
        rates = np.where(daily["_n1"] > 0, daily["_n2"] / daily["_n1"] * 100.0, 0.0)
        y_label = "Oran (%)"
    else:
        rates = daily["_n1"].to_numpy(dtype=float)
        y_label = p_num

    mean = float(np.mean(rates))
    sd = float(np.std(rates, ddof=1)) if len(rates) > 1 else 0.0
    ucl = mean + 3 * sd
    lcl = max(0.0, mean - 3 * sd)

    fig, ax = plt.subplots(figsize=(11.8, 3.8))
    xs = np.arange(len(daily))
    ax.plot(xs, rates, color="#1B365D", linewidth=2, marker="o", markersize=4, label="Gözlem")
    ax.axhline(ucl, color="#C0392B", linestyle="--", linewidth=1.4, label=f"UCL ({ucl:.2f})")
    ax.axhline(mean, color="#16A085", linestyle="-.", linewidth=1.3, label=f"Ortalama ({mean:.2f})")
    ax.axhline(lcl, color="#D97706", linestyle="--", linewidth=1.4, label=f"LCL ({lcl:.2f})")

    ooc_mask = (rates > ucl) | (rates < lcl)
    if np.any(ooc_mask):
        ax.scatter(xs[ooc_mask], rates[ooc_mask], color="#C0392B", s=55, zorder=5, label="Kontrol Dışı (OOC)")

    ax.set_xticks(xs)
    ax.set_xticklabels(daily.iloc[:, 0].tolist(), rotation=30, ha="right", fontsize=8.5)
    ax.set_ylabel(y_label, fontsize=10)
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper right", fontsize=8.5, ncol=3)
    return _fig_to_bytes(fig)


def _make_root_cause_chart(df: pd.DataFrame, meta: dict[str, Any]) -> tuple[io.BytesIO | None, list[dict[str, str]]]:
    p_cat = meta["primary_cat"]
    s_cat = meta["secondary_cat"]
    metric_col = meta["secondary_num"] or meta["primary_num"]
    drivers: list[dict[str, str]] = []

    if not metric_col:
        return None, drivers

    vals = pd.to_numeric(df[metric_col], errors="coerce").fillna(0)
    tmp = df.assign(_v=vals)
    overall_mean = float(tmp["_v"].mean()) or 1.0

    # 1. Katkı Ayrıştırması (en yüksek sapma yaratan boyutlar)
    contrib_items: list[tuple[str, float]] = []
    for col in [c for c in [p_cat, s_cat] if c]:
        grp = tmp.groupby(col, dropna=False)["_v"].mean()
        for k, v in grp.items():
            diff_pct = (float(v) - overall_mean) / abs(overall_mean) * 100.0
            contrib_items.append((f"{col}: {k}", round(diff_pct, 1)))
    contrib_items.sort(key=lambda x: abs(x[1]), reverse=True)
    top_drivers = contrib_items[:8]

    # 5 Neden zinciri (otomatik)
    top_d1 = top_drivers[0][0] if len(top_drivers) > 0 else (p_cat or "Ana Boyut")
    top_d2 = top_drivers[1][0] if len(top_drivers) > 1 else (s_cat or "Alt Boyut")
    drivers = [
        {"step": "1. Belirti", "text": f"{metric_col} metriğinde ortalamadan sapma ve yoğunlaşma tespit edildi."},
        {"step": "2. Doğrudan Neden", "text": f"En yüksek pozitif sapma '{top_d1}' kırılımında görülüyor."},
        {"step": "3. Operasyonel Neden", "text": f"İkincil etkileşim '{top_d2}' segmentinde belirginleşiyor."},
        {"step": "4. Sistem / Süreç", "text": "Vardiya/hat/lot geçişlerinde standart kontrol ve ön-kalibrasyon eksikliği."},
        {"step": "5. Kök Neden", "text": "Erken uyarı eşiklerinin ve ERP/MES çapraz doğrulama kurallarının otomatikleşmemesi."},
    ]

    if not top_drivers:
        return None, drivers

    fig, ax = plt.subplots(figsize=(7.2, 4.3))
    labels = [x[0] for x in top_drivers][::-1]
    scores = [x[1] for x in top_drivers][::-1]
    colors = ["#C0392B" if s > 0 else "#16A085" for s in scores]
    ax.barh(labels, scores, color=colors, height=0.6)
    ax.axvline(0, color="#374151", linewidth=1)
    ax.set_xlabel("Ortalamaya Göre Sapma (%)", fontsize=10)
    ax.set_title("Kök Neden Katkı Ayrıştırması (Driver Variance)", fontsize=11, fontweight="bold", color="#1B365D")
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _fig_to_bytes(fig), drivers


def _extract_insights(df: pd.DataFrame, result: dict[str, Any]) -> dict[str, Any]:
    meta = _detect_columns(df)
    p_num = meta["primary_num"]
    s_num = meta["secondary_num"]
    p_cat = meta["primary_cat"]
    s_cat = meta["secondary_cat"]

    row_count = len(df)
    missing_cells = int(df.isna().sum().sum())
    dup_rows = int(df.duplicated().sum())
    total_cells = max(1, row_count * max(1, len(df.columns)))
    hygiene = round(max(0.0, 100.0 - (missing_cells / total_cells) * 100.0 - (dup_rows / max(1, row_count)) * 50.0), 1)

    total_n1 = float(pd.to_numeric(df[p_num], errors="coerce").fillna(0).sum()) if p_num else float(row_count)
    total_n2 = float(pd.to_numeric(df[s_num], errors="coerce").fillna(0).sum()) if s_num else 0.0
    ratio = (total_n2 / total_n1 * 100.0) if (p_num and s_num and total_n1 > 0) else 0.0

    ooc_count = 0
    if p_num:
        s_main = pd.to_numeric(df[p_num], errors="coerce").dropna()
        if len(s_main) >= 8:
            q1, q3 = float(np.percentile(s_main, 25)), float(np.percentile(s_main, 75))
            iqr = q3 - q1
            ooc_count = int(((s_main < q1 - 1.5 * iqr) | (s_main > q3 + 1.5 * iqr)).sum())

    pareto_rows: list[tuple[str, float, float]] = []
    top3_share = 0.0
    metric_col = s_num or p_num
    if p_cat and metric_col and not df.empty:
        vals = pd.to_numeric(df[metric_col], errors="coerce").fillna(0)
        grp = df.assign(_m=vals).groupby(p_cat, dropna=False)["_m"].sum().sort_values(ascending=False)
        tot = float(grp.sum()) or 1.0
        cum = 0.0
        for idx, (k, v) in enumerate(grp.head(6).items()):
            share = float(v) / tot * 100.0
            cum += share
            if idx < 3:
                top3_share += share
            pareto_rows.append((str(k), round(float(v), 1), round(cum, 1)))

    problems: list[tuple[str, str, str]] = []
    for a in result.get("alerts") or result.get("warnings") or []:
        if isinstance(a, dict):
            problems.append((str(a.get("level", "UYARI")).upper(), str(a.get("title", "")), str(a.get("detail", ""))))
    if ooc_count > 0:
        problems.append(("KRİTİK", f"{ooc_count} aykırı / kontrol dışı (IQR) kayıt", f"{p_num} metriğinde sınır dışı sapmalar tespit edildi."))
    if top3_share >= 60:
        problems.append(("KONSANTRASYON", f"İlk 3 {p_cat or 'kategori'} etkinin %{top3_share:.1f}'ini oluşturuyor", "Kök neden odaklı müdahale yüksek geri dönüş sağlar."))
    if missing_cells > 0 or dup_rows > 0:
        problems.append(("VERİ HİJYENİ", f"Veri Hijyeni Skoru: %{hygiene:.1f}", f"{missing_cells} boş hücre ve {dup_rows} tekrarlı satır var."))
    if not problems:
        problems.append(("BİLGİ", "Kritik eşik aşımı görülmedi", "Süreç temel kontrol sınırları içinde."))

    top_cat_name = pareto_rows[0][0] if pareto_rows else (p_cat or "ana kategori")
    actions = [
        ("P1 - Yüksek", f"'{top_cat_name}' için 5 Neden & Balık Kılçığı aksiyonu aç", f"İlk 3 yoğunlaşma (%{top3_share:.1f}) yükünü azaltır", "Kalite / Üretim"),
        ("P1 - Yüksek", f"Sınır dışı {ooc_count} kayıtta ekipman/sensör ve lot doğrulaması yap", "SPC kararlılığını artırır", "Süreç Mühendisi"),
        ("P2 - Orta", f"{s_cat or 'Alt kırılım'} varyansını azaltan standart iş adımı yayınla", "Hat/vardiya/rota sapmasını düşürür", "Operasyon"),
        ("P2 - Orta", f"Eksik ({missing_cells}) ve tekrarlı ({dup_rows}) kayıtlar için giriş kontrolü ekle", "Veri hijyenini %99+ seviyesine çıkarır", "Veri / IT"),
    ]

    return {
        "meta": meta,
        "row_count": row_count,
        "missing_cells": missing_cells,
        "dup_rows": dup_rows,
        "hygiene": hygiene,
        "total_n1": total_n1,
        "total_n2": total_n2,
        "ratio": ratio,
        "ooc_count": ooc_count,
        "top3_share": round(top3_share, 1),
        "pareto_rows": pareto_rows,
        "problems": problems[:5],
        "actions": actions,
    }


def build_pptx_report(
    result: dict[str, Any] | None = None,
    df: pd.DataFrame | None = None,
    filename: str = "Analiz_Raporu.xlsx",
    run_id: str = "live-run",
    domain: str = "process_analytics",
) -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    safe_df = df if df is not None else pd.DataFrame()
    data = _extract_insights(safe_df, result or {})
    meta = data["meta"]

    # 1. Kapak
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1, NAVY)
    accent = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(2.2), Inches(1.2), Inches(0.08))
    accent.fill.solid()
    accent.fill.fore_color.rgb = TEAL
    accent.line.fill.background()

    tb = s1.shapes.add_textbox(Inches(0.8), Inches(2.5), Inches(11.5), Inches(1.6))
    p = tb.text_frame.paragraphs[0]
    p.text = "Yönetici Analiz Özeti,\nKök Neden & Aksiyon Sunumu"
    p.font.size = Pt(38)
    p.font.bold = True
    p.font.color.rgb = WHITE

    sub = s1.shapes.add_textbox(Inches(0.8), Inches(4.5), Inches(11.5), Inches(0.8))
    sp = sub.text_frame.paragraphs[0]
    sp.text = f"Dosya: {filename}   |   Alan: {domain}   |   Kayıt: {data['row_count']:,}   |   Run ID: {run_id}"
    sp.font.size = Pt(14)
    sp.font.color.rgb = RGBColor(0xBF, 0xDB, 0xFE)

    # 2. KPI Özeti
    s2 = prs.slides.add_slide(blank)
    _set_bg(s2, BG)
    _add_header(s2, "1. Yönetici Özeti & KPI Göstergeleri", f"{filename} için otomatik hesaplanan performans metrikleri")
    _add_kpi_card(s2, 0.6, 1.35, 3.85, 1.65, "Toplam Kayıt", f"{data['row_count']:,}".replace(",", "."), f"{len(meta['num_cols'])} sayısal • {len(meta['cat_cols'])} boyut", NAVY)
    _add_kpi_card(s2, 4.74, 1.35, 3.85, 1.65, meta["primary_num"] or "Ana Hacim", f"{data['total_n1']:,.0f}".replace(",", "."), "Toplam hacim", TEAL)
    _add_kpi_card(
        s2, 8.88, 1.35, 3.85, 1.65,
        f"{meta['secondary_num']} Oranı" if meta["secondary_num"] else "İkincil Özet",
        f"%{data['ratio']:.2f}".replace(".", ",") if meta["secondary_num"] else "-",
        f"Toplam: {data['total_n2']:,.0f}".replace(",", ".") if meta["secondary_num"] else "İkinci metrik yok",
        RED if data["ratio"] >= 10 else AMBER,
    )
    _add_kpi_card(s2, 0.6, 3.35, 3.85, 1.65, "Veri Hijyeni", f"%{data['hygiene']:.1f}".replace(".", ","), f"Boş: {data['missing_cells']} • Tekrar: {data['dup_rows']}", TEAL if data["hygiene"] >= 95 else AMBER)
    _add_kpi_card(s2, 4.74, 3.35, 3.85, 1.65, "Top-3 Yoğunlaşma", f"%{data['top3_share']:.1f}".replace(".", ","), f"İlk 3 {meta['primary_cat'] or 'kategori'}", NAVY)
    _add_kpi_card(s2, 8.88, 3.35, 3.85, 1.65, "Aykırı / OOC Kayıt", str(data["ooc_count"]), "IQR 1.5× sınır dışı", RED if data["ooc_count"] > 0 else TEAL)

    # 3. Sorunlar & Riskler
    s3 = prs.slides.add_slide(blank)
    _set_bg(s3, BG)
    _add_header(s3, "2. Tespit Edilen Sorunlar & Riskler", "Yapay zekâ destekli otomatik tarama bulguları")
    y = 1.35
    for lvl, title, detail in data["problems"]:
        box = s3.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), Inches(y), Inches(12.13), Inches(0.95))
        box.fill.solid()
        box.fill.fore_color.rgb = WHITE
        box.line.color.rgb = BORDER
        tb_box = s3.shapes.add_textbox(Inches(0.85), Inches(y + 0.1), Inches(11.6), Inches(0.75))
        tf = tb_box.text_frame
        tf.word_wrap = True
        p1 = tf.paragraphs[0]
        p1.text = f"[{lvl}]  {title}"
        p1.font.size = Pt(14)
        p1.font.bold = True
        p1.font.color.rgb = NAVY
        p2 = tf.add_paragraph()
        p2.text = detail
        p2.font.size = Pt(11.5)
        p2.font.color.rgb = TEXT_DARK
        y += 1.12

    # 4. Pareto Görseli + Tablo
    s4 = prs.slides.add_slide(blank)
    _set_bg(s4, BG)
    _add_header(s4, "3. Pareto Analizi & %80 Kümülatif Etki", f"{meta['primary_cat'] or 'Kategori'} kırılımında öncelikli dağılım")
    pareto_img = _make_pareto_chart(data["pareto_rows"], meta["secondary_num"] or meta["primary_num"] or "Değer")
    if pareto_img:
        s4.shapes.add_picture(pareto_img, Inches(0.6), Inches(1.35), width=Inches(7.6))

    rows = max(2, len(data["pareto_rows"]) + 1)
    tbl = s4.shapes.add_table(rows, 3, Inches(8.4), Inches(1.35), Inches(4.35), Inches(0.58 * rows)).table
    for c_idx, h in enumerate(["Kategori", "Değer", "Küm. %"]):
        cell = tbl.cell(0, c_idx)
        cell.text = h
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        p = cell.text_frame.paragraphs[0]
        p.font.bold = True
        p.font.size = Pt(11)
        p.font.color.rgb = WHITE
    for r_idx, (k, v, cum) in enumerate(data["pareto_rows"], start=1):
        for c_idx, val in enumerate((k, f"{v:,.0f}".replace(",", "."), f"%{cum:.1f}".replace(".", ","))):
            cell = tbl.cell(r_idx, c_idx)
            cell.text = val
            cell.fill.solid()
            cell.fill.fore_color.rgb = WHITE
            cell.text_frame.paragraphs[0].font.size = Pt(10.5)

    # 5. Kök Neden Analizi (Görsel + 5 Neden)
    s5 = prs.slides.add_slide(blank)
    _set_bg(s5, BG)
    _add_header(s5, "4. Kök Neden Analizi (Katkı Ayrıştırması & 5 Neden)", "Ortalamadan en çok sapan boyutlar ve neden-sonuç zinciri")
    rc_img, five_whys = _make_root_cause_chart(safe_df, meta)
    if rc_img:
        s5.shapes.add_picture(rc_img, Inches(0.6), Inches(1.35), width=Inches(7.1))

    card5 = s5.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.9), Inches(1.35), Inches(4.85), Inches(5.35))
    card5.fill.solid()
    card5.fill.fore_color.rgb = WHITE
    card5.line.color.rgb = BORDER
    tb5 = s5.shapes.add_textbox(Inches(8.12), Inches(1.52), Inches(4.42), Inches(5.0))
    tf5 = tb5.text_frame
    tf5.word_wrap = True
    for idx, item in enumerate(five_whys):
        p = tf5.paragraphs[0] if idx == 0 else tf5.add_paragraph()
        p.text = f"{item['step']}: {item['text']}"
        p.font.size = Pt(11.5)
        p.font.color.rgb = NAVY if idx in (0, 4) else TEXT_DARK
        p.font.bold = idx in (0, 4)
        p.space_after = Pt(10)

    # 6. SPC Kontrol Grafiği
    s6 = prs.slides.add_slide(blank)
    _set_bg(s6, BG)
    _add_header(s6, "5. Süreç Kararlılığı & Kontrol Sınırları (SPC)", "Zaman serisi değişimi ve ±3σ kontrol dışı (OOC) noktalar")
    spc_img = _make_spc_chart(safe_df, meta)
    if spc_img:
        s6.shapes.add_picture(spc_img, Inches(0.6), Inches(1.4), width=Inches(12.1))
    else:
        tb6 = s6.shapes.add_textbox(Inches(0.8), Inches(2.2), Inches(11.5), Inches(1.0))
        tb6.text_frame.paragraphs[0].text = "Bu dosyada tarih/zaman serisi SPC grafiği için yeterli sütun bulunamadı."

    # 7. Aksiyon Planı
    s7 = prs.slides.add_slide(blank)
    _set_bg(s7, BG)
    _add_header(s7, "6. Yapılması Gerekenler & Öncelikli Aksiyon Planı", "Sunum sonrası uygulanacak somut adımlar")
    a_rows = len(data["actions"]) + 1
    at = s7.shapes.add_table(a_rows, 4, Inches(0.6), Inches(1.4), Inches(12.13), Inches(0.9 * a_rows)).table
    at.columns[0].width = Inches(1.6)
    at.columns[1].width = Inches(4.7)
    at.columns[2].width = Inches(3.7)
    at.columns[3].width = Inches(2.13)
    for c_idx, h in enumerate(["Öncelik", "Aksiyon / Öneri", "Beklenen Etki", "Sorumlu"]):
        cell = at.cell(0, c_idx)
        cell.text = h
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        p = cell.text_frame.paragraphs[0]
        p.font.bold = True
        p.font.size = Pt(12)
        p.font.color.rgb = WHITE
    for r_idx, row_vals in enumerate(data["actions"], start=1):
        for c_idx, val in enumerate(row_vals):
            cell = at.cell(r_idx, c_idx)
            cell.text = val
            cell.fill.solid()
            cell.fill.fore_color.rgb = WHITE if r_idx % 2 == 1 else RGBColor(0xF9, 0xFA, 0xFB)
            p = cell.text_frame.paragraphs[0]
            p.font.size = Pt(11.5)
            p.font.bold = (c_idx == 0)
            p.font.color.rgb = RED if (c_idx == 0 and "P1" in val) else TEXT_DARK

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
