from __future__ import annotations

import io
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

from ..ai_agent import AgentBrief, generate_agent_brief

NAVY = RGBColor(0x1B, 0x36, 0x5D)
SLATE = RGBColor(0x4A, 0x60, 0x7A)
RED = RGBColor(0xC0, 0x39, 0x2B)
TEAL = RGBColor(0x16, 0xA0, 0x85)
AMBER = RGBColor(0xD9, 0x77, 0x06)
BG = RGBColor(0xF3, 0xF4, 0xF6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEXT_DARK = RGBColor(0x1F, 0x29, 0x37)
BORDER = RGBColor(0xE5, 0xE7, 0xEB)

ACCENT_MAP = {"navy": NAVY, "red": RED, "teal": TEAL, "amber": AMBER}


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
    ax1.bar(x, vals, color="#1B365D", width=0.58)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=18, ha="right", fontsize=9)
    ax1.set_ylabel(metric_label, color="#1B365D", fontsize=10)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    ax2 = ax1.twinx()
    ax2.plot(x, cum, color="#C0392B", marker="o", linewidth=2.2)
    ax2.axhline(80, color="#D97706", linestyle=":", linewidth=1.5)
    ax2.set_ylim(0, 108)
    ax2.set_ylabel("Kümülatif %", color="#C0392B", fontsize=10)
    ax1.spines["top"].set_visible(False)
    ax2.spines["top"].set_visible(False)
    return _fig_to_bytes(fig)


def _make_driver_chart(drivers: list[tuple[str, float]]) -> io.BytesIO | None:
    if not drivers:
        return None
    labels = [d[0] for d in drivers][::-1]
    vals = [d[1] for d in drivers][::-1]
    colors = ["#C0392B" if v > 0 else "#16A085" for v in vals]

    fig, ax = plt.subplots(figsize=(7.2, 4.1))
    ax.barh(labels, vals, color=colors, height=0.6)
    ax.axvline(0, color="#374151", linewidth=1)
    ax.set_xlabel("Ortalamaya Göre Sapma (%)", fontsize=10)
    ax.set_title("Kök Neden Sapma Katkısı (Nötr Kayıtlar Hariç)", fontsize=11, fontweight="bold", color="#1B365D")
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    return _fig_to_bytes(fig)


def _make_ishikawa_chart(effect_title: str, branches: dict[str, list[str]]) -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(12.0, 5.1))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 6)
    ax.axis("off")

    # Ana omurga
    ax.annotate(
        "",
        xy=(9.6, 3.0),
        xytext=(0.7, 3.0),
        arrowprops=dict(arrowstyle="-|>", lw=3.0, color="#1B365D"),
    )

    # Problem / Etki kutusu
    ax.add_patch(plt.Rectangle((9.65, 2.35), 2.1, 1.3, facecolor="#C0392B", edgecolor="#922B21", lw=1.5, zorder=3))
    ax.text(10.7, 3.0, effect_title, color="white", fontsize=10.5, fontweight="bold", ha="center", va="center", wrap=True, zorder=4)

    top_cats = [("Makine", 2.7), ("Metot", 5.5), ("Malzeme", 8.3)]
    bot_cats = [("Ölçüm", 2.7), ("İnsan", 5.5), ("Çevre", 8.3)]

    for cat, x_end in top_cats:
        ax.plot([x_end - 1.1, x_end], [5.05, 3.0], color="#1B365D", lw=2.0)
        ax.text(x_end - 1.1, 5.2, cat.upper(), fontsize=10.5, fontweight="bold", color="#1B365D",
                ha="center", bbox=dict(boxstyle="round,pad=0.3", facecolor="#EBF2FA", edgecolor="#1B365D", lw=1.2))
        items = branches.get(cat, [])[:2]
        for i, txt in enumerate(items):
            yy = 4.45 - i * 0.65
            xx = x_end - 0.8 + i * 0.35
            ax.plot([xx - 1.15, xx], [yy, yy], color="#4A607A", lw=1.1)
            ax.text(xx - 1.2, yy + 0.06, txt[:42], fontsize=7.8, color="#1F2937", ha="right", va="bottom")

    for cat, x_end in bot_cats:
        ax.plot([x_end - 1.1, x_end], [0.95, 3.0], color="#1B365D", lw=2.0)
        ax.text(x_end - 1.1, 0.72, cat.upper(), fontsize=10.5, fontweight="bold", color="#1B365D",
                ha="center", bbox=dict(boxstyle="round,pad=0.3", facecolor="#EBF2FA", edgecolor="#1B365D", lw=1.2))
        items = branches.get(cat, [])[:2]
        for i, txt in enumerate(items):
            yy = 1.55 + i * 0.65
            xx = x_end - 0.8 + i * 0.35
            ax.plot([xx - 1.15, xx], [yy, yy], color="#4A607A", lw=1.1)
            ax.text(xx - 1.2, yy - 0.06, txt[:42], fontsize=7.8, color="#1F2937", ha="right", va="top")

    ax.set_title("6M Balık Kılçığı (Ishikawa) Kök Neden Diyagramı", fontsize=13, fontweight="bold", color="#1B365D", pad=8)
    return _fig_to_bytes(fig)


def build_pptx_report(
    result: dict[str, Any] | None = None,
    df: pd.DataFrame | None = None,
    filename: str = "Analiz_Raporu.xlsx",
    run_id: str = "live-run",
    domain: str = "process_analytics",
    agent_brief: AgentBrief | None = None,
) -> bytes:
    safe_df = df if df is not None else pd.DataFrame()
    brief = agent_brief or generate_agent_brief(safe_df)
    facts = brief.facts

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # 1. Kapak
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1, NAVY)
    bar = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(2.2), Inches(1.2), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = TEAL
    bar.line.fill.background()

    tb = s1.shapes.add_textbox(Inches(0.8), Inches(2.5), Inches(11.5), Inches(1.7))
    p = tb.text_frame.paragraphs[0]
    p.text = "Mühendislik Analiz Özeti,\n6M Balık Kılçığı & Aksiyon Sunumu"
    p.font.size = Pt(36)
    p.font.bold = True
    p.font.color.rgb = WHITE

    sub = s1.shapes.add_textbox(Inches(0.8), Inches(4.5), Inches(11.5), Inches(0.8))
    sp = sub.text_frame.paragraphs[0]
    sp.text = f"Dosya: {filename}   |   Alan: {facts['domain']}   |   Kayıt: {facts['row_count']:,}   |   Run ID: {run_id}"
    sp.font.size = Pt(14)
    sp.font.color.rgb = RGBColor(0xBF, 0xDB, 0xFE)

    # 2. Veriye Özel KPI'lar + Yönetici Özeti
    s2 = prs.slides.add_slide(blank)
    _set_bg(s2, BG)
    _add_header(s2, "1. Yönetici Özeti & Veriye Özel KPI Göstergeleri", f"Algılanan alan: {facts['domain']} ({'AI Agent aktif' if brief.used_llm else 'Deterministik mühendislik motoru'})")

    kpis = facts["kpis"][:6]
    cols = 3
    w, h = 3.85, 1.55
    for idx, k in enumerate(kpis):
        r, c = divmod(idx, cols)
        left = 0.6 + c * 4.14
        top = 1.3 + r * 1.75
        card = s2.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(w), Inches(h))
        card.fill.solid()
        card.fill.fore_color.rgb = WHITE
        card.line.color.rgb = BORDER
        acc = ACCENT_MAP.get(k.get("accent", "navy"), NAVY)
        strip = s2.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(0.08), Inches(h))
        strip.fill.solid()
        strip.fill.fore_color.rgb = acc
        strip.line.fill.background()
        t = s2.shapes.add_textbox(Inches(left + 0.2), Inches(top + 0.14), Inches(w - 0.3), Inches(h - 0.2))
        tf = t.text_frame
        tf.word_wrap = True
        p1 = tf.paragraphs[0]
        p1.text = k["label"].upper()
        p1.font.size = Pt(10)
        p1.font.bold = True
        p1.font.color.rgb = SLATE
        p2 = tf.add_paragraph()
        p2.text = k["value"]
        p2.font.size = Pt(24)
        p2.font.bold = True
        p2.font.color.rgb = acc
        p3 = tf.add_paragraph()
        p3.text = k["sub"]
        p3.font.size = Pt(9.5)
        p3.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)

    sum_box = s2.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), Inches(5.05), Inches(12.13), Inches(1.85))
    sum_box.fill.solid()
    sum_box.fill.fore_color.rgb = WHITE
    sum_box.line.color.rgb = BORDER
    sb = s2.shapes.add_textbox(Inches(0.85), Inches(5.2), Inches(11.65), Inches(1.55))
    stf = sb.text_frame
    stf.word_wrap = True
    sp1 = stf.paragraphs[0]
    sp1.text = "MÜHENDİSLİK DEĞERLENDİRMESİ"
    sp1.font.size = Pt(11)
    sp1.font.bold = True
    sp1.font.color.rgb = NAVY
    sp2 = stf.add_paragraph()
    sp2.text = brief.executive_summary
    sp2.font.size = Pt(12.5)
    sp2.font.color.rgb = TEXT_DARK
    sp2.space_before = Pt(6)

    # 3. Pareto (Hata Yok hariç)
    if facts["pareto_rows"]:
        s3 = prs.slides.add_slide(blank)
        _set_bg(s3, BG)
        _add_header(s3, "2. Pareto Analizi (Nötr / 'Hata Yok' Kayıtları Hariç)", "Öncelikli iyileştirme etkisi yaratan ilk kalemler")
        img = _make_pareto_chart(facts["pareto_rows"], "Değer")
        if img:
            s3.shapes.add_picture(img, Inches(0.6), Inches(1.4), width=Inches(7.6))
        rows = len(facts["pareto_rows"]) + 1
        tbl = s3.shapes.add_table(rows, 3, Inches(8.4), Inches(1.4), Inches(4.35), Inches(0.58 * rows)).table
        for c_idx, h_txt in enumerate(["Kategori", "Değer", "Küm. %"]):
            cell = tbl.cell(0, c_idx)
            cell.text = h_txt
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY
            cell.text_frame.paragraphs[0].font.bold = True
            cell.text_frame.paragraphs[0].font.size = Pt(11)
            cell.text_frame.paragraphs[0].font.color.rgb = WHITE
        for r_idx, (k, v, cum) in enumerate(facts["pareto_rows"], start=1):
            for c_idx, val in enumerate((k, f"{v:,.0f}".replace(",", "."), f"%{cum:.1f}".replace(".", ","))):
                cell = tbl.cell(r_idx, c_idx)
                cell.text = val
                cell.fill.solid()
                cell.fill.fore_color.rgb = WHITE
                cell.text_frame.paragraphs[0].font.size = Pt(10.5)

    # 4. Çizimli 6M Balık Kılçığı (Ishikawa)
    s4 = prs.slides.add_slide(blank)
    _set_bg(s4, BG)
    _add_header(s4, "3. 6M Balık Kılçığı (Ishikawa) Kök Neden Diyagramı", "Veri sinyalleri ve doğrulanacak mühendislik hipotezleri")
    effect = f"{facts['top_error'] or 'Ana Problem'}\n({facts['top_machine'] or facts['domain']})"
    fish_img = _make_ishikawa_chart(effect, brief.ishikawa_6m)
    s4.shapes.add_picture(fish_img, Inches(0.55), Inches(1.25), width=Inches(12.2))

    # 5. Sapma Katkısı (Driver Variance)
    if facts["top_drivers"]:
        s5 = prs.slides.add_slide(blank)
        _set_bg(s5, BG)
        _add_header(s5, "4. Kök Neden Sapma Katkısı (Driver Variance)", "Ortalamadan en çok sapan makine, vardiya, lot ve operatör kırılımları")
        d_img = _make_driver_chart(facts["top_drivers"])
        if d_img:
            s5.shapes.add_picture(d_img, Inches(0.6), Inches(1.35), width=Inches(8.2))
        note_box = s5.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(9.0), Inches(1.35), Inches(3.75), Inches(4.5))
        note_box.fill.solid()
        note_box.fill.fore_color.rgb = WHITE
        note_box.line.color.rgb = BORDER
        nt = s5.shapes.add_textbox(Inches(9.2), Inches(1.55), Inches(3.35), Inches(4.1)).text_frame
        nt.word_wrap = True
        p0 = nt.paragraphs[0]
        p0.text = "YORUM & ÖNCELİK"
        p0.font.size = Pt(11)
        p0.font.bold = True
        p0.font.color.rgb = NAVY
        for lbl, val in facts["top_drivers"][:4]:
            pi = nt.add_paragraph()
            pi.text = f"• {lbl}: {val:+.1f}%"
            pi.font.size = Pt(11)
            pi.font.color.rgb = RED if val > 0 else TEAL
            pi.space_before = Pt(8)

    # 6. Aksiyon Planı
    s6 = prs.slides.add_slide(blank)
    _set_bg(s6, BG)
    _add_header(s6, "5. Öncelikli Aksiyon Planı & Yöntem Önerileri", "Bulgularla doğrudan eşleşen, çelişkisiz uygulama adımları")
    a_rows = len(brief.actions) + 1
    at = s6.shapes.add_table(a_rows, 4, Inches(0.6), Inches(1.4), Inches(12.13), Inches(0.95 * a_rows)).table
    at.columns[0].width = Inches(1.6)
    at.columns[1].width = Inches(4.8)
    at.columns[2].width = Inches(3.6)
    at.columns[3].width = Inches(2.13)
    for c_idx, h_txt in enumerate(["Öncelik", "Aksiyon & Mühendislik Yöntemi", "Beklenen Etki", "Sorumlu"]):
        cell = at.cell(0, c_idx)
        cell.text = h_txt
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        cell.text_frame.paragraphs[0].font.bold = True
        cell.text_frame.paragraphs[0].font.size = Pt(12)
        cell.text_frame.paragraphs[0].font.color.rgb = WHITE
    for r_idx, row_vals in enumerate(brief.actions, start=1):
        for c_idx, val in enumerate(row_vals):
            cell = at.cell(r_idx, c_idx)
            cell.text = val
            cell.fill.solid()
            cell.fill.fore_color.rgb = WHITE if r_idx % 2 == 1 else RGBColor(0xF9, 0xFA, 0xFB)
            p = cell.text_frame.paragraphs[0]
            p.font.size = Pt(11.5)
            p.font.bold = (c_idx == 0)
            p.font.color.rgb = RED if (c_idx == 0 and "P1" in val) else TEXT_DARK

    # 7. Sohbette alınan kararlar (slayt başına 4)
    for start in range(0, len(brief.notes), 4):
        s7 = prs.slides.add_slide(blank)
        _set_bg(s7, BG)
        _add_header(s7, "6. Alınan Kararlar", "AI Agent sohbetinde kaydedilen kararlar")
        box = s7.shapes.add_textbox(Inches(0.6), Inches(1.3), Inches(12.13), Inches(5.8)).text_frame
        box.word_wrap = True
        for n, note in enumerate(brief.notes[start:start + 4]):
            para = box.paragraphs[0] if n == 0 else box.add_paragraph()
            text = note.replace("**", "")
            para.text = f"{start + n + 1}. " + (text if len(text) <= 320 else text[:317] + "...")
            para.font.size = Pt(14)
            para.font.color.rgb = TEXT_DARK
            para.space_after = Pt(14)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
