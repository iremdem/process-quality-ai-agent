"""PowerPoint sunumu ve Excel raporu."""
from __future__ import annotations

import io

import openpyxl
from openpyxl.styles import Font, PatternFill
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

from .analyze import fmt

NAVY, RED = RGBColor(0x14, 0x2D, 0x4C), RGBColor(0xC2, 0x41, 0x2D)
GREY, INK = RGBColor(0x6B, 0x72, 0x80), RGBColor(0x1F, 0x29, 0x37)
SOFT, WHITE = RGBColor(0xF3, 0xF5, 0xF8), RGBColor(0xFF, 0xFF, 0xFF)
MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def month_name(key: str) -> str:
    return f"{MONTHS[int(key[5:]) - 1]} {key[:4]}"


def _text(s, x, y, w, h, text, size=14, color=INK, bold=False):
    tf = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = str(text)
    p.font.size, p.font.bold, p.font.color.rgb = Pt(size), bold, color


def _box(s, x, y, w, h, color):
    b = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    b.fill.solid()
    b.fill.fore_color.rgb = color
    b.line.fill.background()


def _slide(prs, title):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    _box(s, 0.6, 0.45, 0.9, 0.07, RED)
    _text(s, 0.5, 0.6, 12.3, 0.9, title, 24 if len(title) < 75 else 20, NAVY, True)
    return s


def _table(s, rows, widths, y=1.8, row_h=0.6, size=13):
    t = s.shapes.add_table(len(rows), len(widths), Inches(0.6), Inches(y), Inches(sum(widths)), Inches(row_h * len(rows))).table
    for i, w in enumerate(widths):
        t.columns[i].width = Inches(w)
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            cell = t.cell(r, c)
            cell.text = str(v)
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY if r == 0 else (SOFT if r % 2 == 0 else WHITE)
            p = cell.text_frame.paragraphs[0]
            p.font.size, p.font.bold, p.font.color.rgb = Pt(size), r == 0, WHITE if r == 0 else INK
    return t


def _chart(s, kind, cats, series, pct):
    data = CategoryChartData()
    data.categories = [str(c)[:22] for c in cats]
    for name, values in series:
        data.add_series(name, [None if v is None else round(v, 2) for v in values])
    ch = s.shapes.add_chart(kind, Inches(0.6), Inches(1.7), Inches(12.1), Inches(5.3), data).chart
    ch.has_title = False
    ch.has_legend = len(series) > 1
    ch.font.size = Pt(12)
    ch.value_axis.has_major_gridlines = True
    ch.value_axis.tick_labels.number_format = '0.0' if pct else '#,##0'
    ch.value_axis.tick_labels.number_format_is_linked = False
    if kind == XL_CHART_TYPE.COLUMN_CLUSTERED:
        plot = ch.plots[0]
        plot.has_data_labels = len(cats) <= 14
        if plot.has_data_labels:
            plot.data_labels.number_format = '0.0' if pct else '#,##0'
            plot.data_labels.number_format_is_linked = False
    for ser, color in zip(ch.plots[0].series, (NAVY, RED)):
        fill = ser.format.line if kind == XL_CHART_TYPE.LINE_MARKERS else ser.format
        if kind == XL_CHART_TYPE.LINE_MARKERS:
            fill.color.rgb = color
            ser.smooth = False
        else:
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = color


def _bullets(prs, title, items, per=4):
    for start in range(0, len(items), per):
        s = _slide(prs, title)
        for n, item in enumerate(items[start:start + per]):
            _box(s, 0.6, 1.8 + n * 1.3, 12.1, 1.15, SOFT)
            _text(s, 0.8, 1.95 + n * 1.3, 11.7, 0.95, str(item).replace("**", "")[:300], 15)


def build_deck(r: dict, file_name: str, decisions: list[str], ideas: list[str]) -> bytes:
    plan = r["plan"]
    pct = plan.kind in ("oran", "ikili")
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    s = prs.slides.add_slide(prs.slide_layouts[6])
    _box(s, 0, 0, 13.333, 7.5, NAVY)
    _box(s, 0.9, 2.2, 1.2, 0.09, RED)
    _text(s, 0.8, 2.5, 11.7, 1.8, f"{plan.title} analizi", 40, WHITE, True)
    _text(s, 0.8, 4.4, 11.5, 0.6, "Bulgular, çözüm önerileri ve gelecek dönem planı", 20, WHITE)
    _text(s, 0.8, 5.9, 11.5, 0.5, f"{file_name}  |  {r['records']} kayıt", 13, WHITE)

    s = _slide(prs, "Yönetici özeti")
    kpis = [("Ana gösterge", fmt(r["total"], plan)), ("Kayıt", f"{r['records']:,}".replace(",", ".")),
            ("Dönem (ay)", len(r["months"]) or "-"), ("Belirgin sorun odağı", len(r["focuses"]))]
    for i, (label, value) in enumerate(kpis):
        x = 0.6 + i * 3.07
        _box(s, x, 1.8, 2.9, 1.7, SOFT)
        _text(s, x + 0.15, 1.95, 2.6, 0.4, label, 13, GREY)
        _text(s, x + 0.15, 2.4, 2.7, 0.9, value, 30, NAVY, True)
    _text(s, 0.6, 4.0, 12.1, 3.0, r["summary"], 18)

    months = r["months"][-12:]
    if len(months) > 1:
        cats = [month_name(m["month"]) for m in months]
        series = [("Genel", [m["value"] for m in months])]
        lead = r["focuses"][0] if r["focuses"] else None
        if lead and plan.kind != "toplam" and all(m["focus"] is not None for m in months):
            series.append((lead["label"], [m["focus"] for m in months]))
        s = _slide(prs, f"Zaman içinde: {cats[0]} {fmt(months[0]['value'], plan)}, {cats[-1]} {fmt(months[-1]['value'], plan)}")
        _chart(s, XL_CHART_TYPE.LINE_MARKERS, cats, series, pct)
        rows = [["Ay", "Değer", "Değişim", "Kayıt", "Gün", f"Değişime en çok katkı"]]
        for m in months:
            delta = "-" if m["delta"] is None else ("+" if m["delta"] >= 0 else "") + fmt(m["delta"], plan).replace("%", "") + (" puan" if pct else "")
            rows.append([month_name(m["month"]), fmt(m["value"], plan), delta, m["count"], m["days"], m["driver"] or "-"])
        s = _slide(prs, "Ay ay performans ve değişimin kaynağı")
        _table(s, rows, [2.3, 1.7, 1.8, 1.2, 0.9, 4.2], 1.7, min(0.55, 5.1 / len(rows)), 12)
        _text(s, 0.6, 6.9, 12, 0.4, "Katkı, değişimin hangi gruptan geldiğini gösterir; nedenini göstermez.", 11, GREY)

    points = r["control"]
    if points:
        out = sum(p["out"] for p in points)
        s = _slide(prs, f"Kontrol grafiği: {len(points)} günün {out} tanesi sınır dışında")
        data = CategoryChartData()
        data.categories = [p["x"] for p in points]
        for name, key in (("Değer", "y"), ("Merkez", "c"), ("Üst sınır", "u"), ("Alt sınır", "l")):
            data.add_series(name, [round(p[key], 2) for p in points])
        ch = s.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(0.6), Inches(1.7), Inches(12.1), Inches(5.3), data).chart
        ch.has_title, ch.has_legend, ch.font.size = False, True, Pt(10)
        for ser, color in zip(ch.plots[0].series, (NAVY, RGBColor(0x16, 0xA0, 0x85), RED, RED)):
            ser.smooth = False
            ser.format.line.color.rgb = color
            ser.format.line.width = Pt(1.25)

    if r["heat"]:
        h = r["heat"]
        s = _slide(prs, f"{h['a']} x {h['b']} karşılaştırması")
        rows = [[h["a"]] + h["cols"]] + [[n] + ["-" if v is None else fmt(v, plan) for v in row] for n, row in zip(h["rows"], h["cells"])]
        t = _table(s, rows, [2.5] + [min(2.4, 9.6 / len(h["cols"]))] * len(h["cols"]), 1.7, min(0.65, 5.3 / len(rows)), 13)
        values = [v for row in h["cells"] for v in row if v is not None]
        lo, hi = min(values), max(values)
        for i, row in enumerate(h["cells"], 1):
            for j, v in enumerate(row, 1):
                if v is None or hi == lo:
                    continue
                a = (v - lo) / (hi - lo)
                a = a if plan.lower_is_better else 1 - a
                t.cell(i, j).fill.fore_color.rgb = RGBColor(*(int(255 + (e - 255) * a) for e in (0xE8, 0x8A, 0x7A)))

    comp = r["composition"]
    if comp:
        items = comp["items"][:10]
        total = sum(v for _, v in comp["items"])
        s = _slide(prs, f"{comp['dim']} dağılımı: ilk sırada {items[0][0]} (%{items[0][1] / total * 100:.1f})")
        _chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, [k for k, _ in items], [(plan.value, [v for _, v in items])], False)
    for dim, items in [(d, i) for d, i in r["groups"].items() if d not in r["types"]][:5]:
        s = _slide(prs, f"{dim} kırılımı: en yüksek {items[0]['name']} ({fmt(items[0]['value'], plan)})")
        _chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, [i["name"] for i in items[:12]], [(plan.title, [i["value"] for i in items[:12]])], pct)

    if r["warnings"]:
        _bullets(prs, "Karar vermeden önce: veri uyarıları", r["warnings"])
    s = _slide(prs, "Çözüm önerileri ve aksiyon planı")
    _table(s, [["Öncelik", "Aksiyon", "Beklenen etki"]] + [list(a) for a in r["actions"]], [1.4, 6.4, 4.3], 1.8, 0.85)
    if ideas:
        _bullets(prs, "Olası nedenler ve çözüm fikirleri (yapay zekâ hipotezi, doğrulanmalı)", ideas)

    s = _slide(prs, "Gelecek dönem planı: 90 gün")
    lead = r["focuses"][0]["label"] if r["focuses"] else plan.title
    stages = [("0-30 gün: Teşhis", [f"{lead} için kayıt topla", "Olası nedenleri sahada doğrula", "Başlangıç değerini sabitle"]),
              ("31-60 gün: Uygulama", ["Doğrulanan nedenlere aksiyon al", "Sorumlu ve tarih belirle", "Haftalık sonucu izle"]),
              ("61-90 gün: Kalıcılaştırma", ["Önce / sonra karşılaştır", "İşe yarayanı standartlaştır", "Yeni hedef belirle"])]
    for i, (name, items) in enumerate(stages):
        x = 0.6 + i * 4.1
        _box(s, x, 1.9, 3.9, 0.9, RED if i == 1 else NAVY)
        _text(s, x + 0.15, 2.1, 3.6, 0.5, name, 18, WHITE, True)
        _box(s, x, 2.8, 3.9, 3.7, SOFT)
        for n, item in enumerate(items):
            _text(s, x + 0.15, 3.0 + n * 1.15, 3.6, 1.1, "• " + item, 14)

    if decisions:
        _bullets(prs, "Alınan kararlar", decisions)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def build_excel(df, r: dict, decisions: list[str]) -> bytes:
    plan = r["plan"]
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    def sheet(name, rows):
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(row)
        for cell in ws[1]:
            cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="142D4C")
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(max(len(str(c.value or "")) for c in col) + 3, 60)

    sheet("Ozet", [["Alan", "Değer"], ["Gösterge", plan.title], ["Genel değer", round(r["total"], 4)], ["Kayıt", r["records"]],
                   ["Özet", r["summary"]]] + [["Uyarı", w] for w in r["warnings"]])
    sheet("Kirilimlar", [["Sütun", "Grup", "Değer", "Kayıt", "Toplam"]] +
          [[d, i["name"], round(i["value"], 4), i["count"], i["sum"]] for d, items in r["groups"].items() for i in items])
    sheet("Aylik", [["Ay", "Değer", "Değişim", "Kayıt", "Gün"]] +
          [[m["month"], round(m["value"], 4), m["delta"], m["count"], m["days"]] for m in r["months"]])
    sheet("Aksiyonlar", [["Öncelik", "Aksiyon", "Beklenen etki"]] + [list(a) for a in r["actions"]] + [["Karar", d, ""] for d in decisions])
    clean = df.head(20000).astype(object).where(df.head(20000).notna(), None)
    sheet("Temiz_Veri", [list(df.columns)] + clean.values.tolist())
    # Formül gibi başlayan metinler metin olarak kalsın
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    cell.data_type = "s"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
