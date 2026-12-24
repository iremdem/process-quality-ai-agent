from __future__ import annotations

import io
from typing import Any
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt


def export_executive_pptx(payload: dict[str, Any]) -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    navy = RGBColor(0x1B, 0x36, 0x5D)
    bg = RGBColor(0xF4, 0xF6, 0xF9)
    white = RGBColor(0xFF, 0xFF, 0xFF)
    dark = RGBColor(0x1F, 0x29, 0x37)

    # Kapak
    s1 = prs.slides.add_slide(blank)
    s1.background.fill.solid()
    s1.background.fill.fore_color.rgb = navy
    tb = s1.shapes.add_textbox(Inches(1.0), Inches(2.2), Inches(11.3), Inches(2.2))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "OTOMATİK SÜREÇ & KALİTE ANALİZİ"
    p.font.size = Pt(38)
    p.font.bold = True
    p.font.color.rgb = white
    src = payload.get("source", {})
    p2 = tf.add_paragraph()
    p2.space_before = Pt(16)
    p2.text = f"Dosya: {src.get('file_name', '-')} | Kayıt: {src.get('row_count', 0)} | Alan: {src.get('inferred_domain', '-')}"
    p2.font.size = Pt(15)
    p2.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)

    # KPI ve Uyarılar
    s2 = prs.slides.add_slide(blank)
    s2.background.fill.solid()
    s2.background.fill.fore_color.rgb = bg
    hdr = s2.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(0.9))
    hdr.fill.solid()
    hdr.fill.fore_color.rgb = navy
    hdr.line.fill.background()
    ht = s2.shapes.add_textbox(Inches(0.6), Inches(0.2), Inches(12), Inches(0.5))
    hp = ht.text_frame.paragraphs[0]
    hp.text = "Yönetici Özeti — KPI ve Proaktif Uyarılar"
    hp.font.size = Pt(22)
    hp.font.bold = True
    hp.font.color.rgb = white

    kpi_box = s2.shapes.add_textbox(Inches(0.6), Inches(1.25), Inches(5.8), Inches(5.5))
    ktf = kpi_box.text_frame
    ktf.word_wrap = True
    kp0 = ktf.paragraphs[0]
    kp0.text = "Temel KPI'lar"
    kp0.font.size = Pt(16)
    kp0.font.bold = True
    kp0.font.color.rgb = navy
    for item in payload.get("kpis", [])[:8]:
        p = ktf.add_paragraph()
        p.space_before = Pt(6)
        p.text = f"• {item.get('label')}: {item.get('value')} {item.get('unit', '')} ({item.get('status')})"
        p.font.size = Pt(13)
        p.font.color.rgb = dark

    alt_box = s2.shapes.add_textbox(Inches(6.8), Inches(1.25), Inches(5.9), Inches(5.5))
    atf = alt_box.text_frame
    atf.word_wrap = True
    ap0 = atf.paragraphs[0]
    ap0.text = "Uyarılar ve Önerilen Aksiyonlar"
    ap0.font.size = Pt(16)
    ap0.font.bold = True
    ap0.font.color.rgb = navy
    for alt in payload.get("alerts", [])[:6]:
        p = atf.add_paragraph()
        p.space_before = Pt(8)
        p.text = f"• [{alt.get('severity', '').upper()}] {alt.get('title')} → {alt.get('recommended_action', '')}"
        p.font.size = Pt(12.5)
        p.font.color.rgb = dark

    buf = io.BytesIO()
    prs.save(buf)
    buf.seek(0)
    return buf.getvalue()
