"""Üretim kalitesi sunumu: düzenlenebilir PowerPoint grafikleri ve tabloları."""
from __future__ import annotations

import io
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

NAVY, RED = RGBColor(0x14, 0x2D, 0x4C), RGBColor(0xC2, 0x41, 0x2D)
GREY, INK = RGBColor(0x6B, 0x72, 0x80), RGBColor(0x1F, 0x29, 0x37)
SOFT, WHITE = RGBColor(0xF3, 0xF5, 0xF8), RGBColor(0xFF, 0xFF, 0xFF)


def _text(slide, x, y, w, h, text, size=14, color=INK, bold=False):
    tf = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size, p.font.bold, p.font.color.rgb = Pt(size), bold, color


def _box(slide, x, y, w, h, color):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = color
    s.line.fill.background()


def _slide(prs, title):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    _box(s, 0.6, 0.45, 0.9, 0.07, RED)
    _text(s, 0.5, 0.6, 12.3, 0.9, title, 24, NAVY, True)
    return s


def _bar(slide, x, y, w, h, cats, vals, fmt, hot=0):
    data = CategoryChartData()
    data.categories = cats
    data.add_series("Değer", vals)
    ch = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), data).chart
    ch.has_legend = False
    ch.has_title = False
    ch.font.size = Pt(12)
    ch.value_axis.visible = False
    ch.value_axis.has_major_gridlines = False
    ch.value_axis.minimum_scale = 0
    plot = ch.plots[0]
    plot.gap_width = 60
    plot.has_data_labels = True
    plot.data_labels.number_format, plot.data_labels.number_format_is_linked = fmt, False
    plot.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    ser = plot.series[0]
    ser.format.fill.solid()
    ser.format.fill.fore_color.rgb = NAVY
    if hot is not None:
        pt = ser.points[hot].format.fill
        pt.solid()
        pt.fore_color.rgb = RED


def _table(slide, x, y, widths, rows, row_h=0.6, size=12):
    t = slide.shapes.add_table(len(rows), len(widths), Inches(x), Inches(y), Inches(sum(widths)), Inches(row_h * len(rows))).table
    for i, wd in enumerate(widths):
        t.columns[i].width = Inches(wd)
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = t.cell(r, c)
            cell.text = str(val)
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY if r == 0 else (SOFT if r % 2 == 0 else WHITE)
            p = cell.text_frame.paragraphs[0]
            p.font.size, p.font.color.rgb, p.font.bold = Pt(size), WHITE if r == 0 else INK, r == 0
    return t


MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def _month(key: str) -> str:
    return f"{MONTHS[int(key[5:7]) - 1]} {key[:4]}"


def _line(slide, x, y, w, h, cats, series):
    data = CategoryChartData()
    data.categories = cats
    for name, vals in series:
        data.add_series(name, vals)
    ch = slide.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(x), Inches(y), Inches(w), Inches(h), data).chart
    ch.has_title = False
    ch.has_legend = True
    ch.legend.include_in_layout = False
    ch.font.size = Pt(12)
    ch.value_axis.minimum_scale = 0
    ch.value_axis.has_major_gridlines = True
    for ser, color in zip(ch.plots[0].series, (NAVY, RED, GREY)):
        ser.smooth = False
        ser.format.line.color.rgb = color
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = color


def _period_slides(prs, f: dict) -> None:
    periods = f["periods"]
    if len(periods) < 2:
        return
    shown = periods[-12:]
    cats = [_month(x["month"]) for x in shown]
    first, last = shown[0], shown[-1]
    diff = last["rate"] - first["rate"]
    trend = "yatay seyrediyor" if abs(diff) < 0.25 else ("yükseldi" if diff > 0 else "düştü")

    s = _slide(prs, f"Hata oranı {trend}: {cats[0]} %{first['rate']:.2f}, {cats[-1]} %{last['rate']:.2f}")
    series = [("Genel hata oranı (%)", [round(x["rate"], 2) for x in shown])]
    if all(x["combo_rate"] is not None for x in shown):
        series.append((f"{f['combo_name']} (%)", [round(x["combo_rate"], 2) for x in shown]))
    _line(s, 0.6, 1.7, 12.1, 5.3, cats, series)

    rows = [["Ay", "Üretim", "Hatalı", "Oran", "Değişim", "Lider hata", "Kayıtlı gün"]]
    for x in shown:
        rows.append([_month(x["month"]), f"{x['prod']:,.0f}".replace(",", "."), f"{x['def']:,.0f}".replace(",", "."),
                     f"%{x['rate']:.2f}", "-" if x["delta"] is None else f"{x['delta']:+.2f} puan",
                     x["top_error"] or "-", x["days"]])
    s = _slide(prs, "Ay ay performans")
    _table(s, 0.6, 1.7, [2.2, 1.7, 1.5, 1.3, 1.7, 2.4, 1.3], rows, min(0.55, 5.3 / len(rows)), 12)

    rows = [["Dönem", "Değişim", "En çok katkı yapan", "Yorum"]]
    for x in shown[1:]:
        note = "Belirgin değişim: o aya ait kayıtları incele" if x["clear"] else "Küçük değişim, normal dalgalanma olabilir"
        rows.append([_month(x["month"]), f"{x['delta']:+.2f} puan", f"{x['driver']} ({x['driver_delta']:+.2f})", note])
    s = _slide(prs, "Aylık değişimler nereden geliyor?")
    _table(s, 0.6, 1.7, [2.2, 1.7, 2.9, 5.3], rows, min(0.55, 5.0 / len(rows)), 12)
    _text(s, 0.6, 6.85, 12.1, 0.4, "Katkı, değişimin hangi makine / vardiyadan geldiğini gösterir; nedenini göstermez.", 11, GREY)


def _plan_slides(prs, f: dict) -> None:
    s = _slide(prs, "Sorundan çözüme: olası neden, çözüm, başarı ölçütü")
    rows = [["Sorun (veri)", "Olası neden (doğrulanacak)", "Çözüm", "Başarı ölçütü"],
            [f"{f['combo_name']}: %{f['combo_rate']:.2f}", "Ayar kayması, bakım aralığı, devir-teslim eksikliği",
             "Vardiya başı ayar kontrol listesi, planlı bakım", f"Oranın genel orana (%{f['rate']:.2f}) yaklaşması"]]
    prod = next((c for c in f["checks"] if c["label"] == "Ürün"), None)
    if prod:
        rows.append([f"Ürün {prod['name']}: %{prod['rate']:.2f}", "Tasarım toleransı, kalıp/aparat, proses parametresi",
                     "Parametre denemesi ve ilk parça onayı", "Ürün hata oranında aydan aya düşüş"])
    if f["pareto"]:
        rows.append([f"{f['pareto'][0][0]}: hataların %{f['pareto'][0][1] / f['total_def'] * 100:.1f}'i",
                     "Ölçüm, yöntem veya ekipman değişkenliği", "5 Neden; gerekirse Gauge R&R ve Poka-Yoke",
                     "Bu hata türünde adet ve pay düşüşü"])
    _table(s, 0.6, 1.8, [3.0, 3.4, 3.2, 2.5], rows, 1.0, 13)

    s = _slide(prs, "Gelecek dönem planı: 90 gün")
    stages = [("0-30 gün: Teşhis", [f"{f['combo_name']} kayıtlarını topla", "Ayar, bakım ve lot bilgisini günlük yaz", "Ölçüm sistemini kontrol et"]),
              ("31-60 gün: Uygulama", ["Doğrulanan nedenler için aksiyon al", "Kontrol listesi ve operatör eğitimi", "Haftalık p-grafiği takibi"]),
              ("61-90 gün: Kalıcılaştırma", ["Önce / sonra karşılaştır", "İşe yarayanı standart talimata ekle", "Sıradaki önceliği seç"])]
    for i, (name, items) in enumerate(stages):
        x = 0.6 + i * 4.1
        _box(s, x, 1.9, 3.9, 0.9, NAVY if i != 1 else RED)
        _text(s, x + 0.15, 2.1, 3.6, 0.5, name, 18, WHITE, True)
        _box(s, x, 2.8, 3.9, 3.6, SOFT)
        for n, item in enumerate(items):
            _text(s, x + 0.15, 3.05 + n * 1.05, 3.6, 0.95, "• " + item, 15)

    s = _slide(prs, "Gelecek dönem hedefleri ve takip")
    rows = [["Gösterge", "Mevcut", "Önerilen hedef", "Takip"],
            ["Genel hata oranı", f"%{f['rate']:.2f}", f"%{f['target_rate']:.2f}", "Aylık"],
            [f"{f['combo_name']} hata oranı", f"%{f['combo_rate']:.2f}", f"%{(f['combo_rate'] + f['rate']) / 2:.2f}", "Haftalık"],
            ["Üst sınırı aşan kayıt", f"{f['ooc_high']} / {f['records']}", "Payın yarıya inmesi", "Haftalık"]]
    _table(s, 0.6, 1.8, [4.2, 2.6, 3.2, 2.1], rows, 0.8, 15)
    _text(s, 0.6, 5.4, 12.1, 0.8, f"Genel hedef, {f['combo_name']} fazla hatasının yarıya inmesi varsayımıyla hesaplandı. Ekip onayı gerekir.", 13, GREY)


def build_quality_pptx(f: dict, filename: str, decisions: list[str], summary: str) -> bytes:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    s = prs.slides.add_slide(prs.slide_layouts[6])
    _box(s, 0, 0, 13.333, 7.5, NAVY)
    _box(s, 0.9, 2.3, 1.2, 0.09, RED)
    _text(s, 0.8, 2.6, 11.5, 1.0, "Üretim Kalite Analizi", 44, WHITE, True)
    _text(s, 0.8, 3.7, 11.5, 0.6, "Bulgular, kök neden adayları ve çözüm önerileri", 20, WHITE)
    _text(s, 0.8, 5.8, 11.5, 0.5, f"{filename}  |  {f['records']} kayıt", 13, WHITE)

    s = _slide(prs, f"Öncelik {f['combo_name']}: hata oranı %{f['combo_rate']:.2f}, genel oran %{f['rate']:.2f}")
    kpis = [("Üretim (adet)", f"{f['total_prod']:,.0f}".replace(",", ".")),
            ("Hatalı (adet)", f"{f['total_def']:,.0f}".replace(",", ".")),
            ("Hata oranı", f"%{f['rate']:.2f}"),
            ("Üst sınırı aşan kayıt", f"{f['ooc_high']} / {f['records']}")]
    for i, (label, value) in enumerate(kpis):
        x = 0.6 + i * 3.07
        _box(s, x, 1.9, 2.9, 1.7, SOFT)
        _text(s, x + 0.15, 2.05, 2.6, 0.4, label, 13, GREY)
        _text(s, x + 0.15, 2.5, 2.6, 0.9, value, 32, NAVY, True)
    _text(s, 0.6, 4.3, 12.1, 2.5, summary, 18)

    s = _slide(prs, f"{f['combo_name']} diğer makine ve vardiyalardan ayrışıyor")
    rows = [["Makine / Vardiya"] + f["heat_cols"]]
    for m in f["heat_rows"]:
        rows.append([m] + [f"%{f['heat'][f'{m}|{c}']:.2f}" if f"{m}|{c}" in f["heat"] else "-" for c in f["heat_cols"]])
    wd = min(2.6, 9.5 / len(f["heat_cols"]))
    t = _table(s, 0.6, 1.8, [2.4] + [wd] * len(f["heat_cols"]), rows, min(0.8, 4.6 / len(rows)), 16)
    hi = max(f["heat"].values())
    for r, m in enumerate(f["heat_rows"], 1):
        for c, col in enumerate(f["heat_cols"], 1):
            v = f["heat"].get(f"{m}|{col}")
            if v is None:
                continue
            a = max(0.0, (v - f["rate"]) / max(hi - f["rate"], 0.01))
            cell = t.cell(r, c)
            cell.fill.fore_color.rgb = RGBColor(*(int(255 + (e - 255) * a) for e in (0xE8, 0x8A, 0x7A)))

    if f["pareto"]:
        top = f["pareto"][:6]
        s = _slide(prs, f"Hata türleri birbirine yakın: ilk üçü toplamın yalnızca %{top[min(2, len(top) - 1)][2]:.0f}'lik kısmı")
        _bar(s, 0.6, 1.7, 8.6, 5.2, [r[0] for r in top], [r[1] for r in top], "#,##0")
        _table(s, 9.5, 1.9, [2.1, 1.2], [["Hata türü", "Küm. %"]] + [[r[0], f"%{r[2]:.1f}"] for r in top], 0.5)

    _period_slides(prs, f)

    s = _slide(prs, "Çözüm önerileri ve aksiyon planı")
    _table(s, 0.6, 1.7, [1.4, 5.3, 3.6, 1.8],
           [["Öncelik", "Aksiyon ve yöntem", "Beklenen etki", "Sorumlu"]] + [list(a) for a in f["actions"]], 0.85)
    _text(s, 0.6, 6.7, 12.1, 0.6, "Etkiler veriden hesaplanan üst tahminlerdir; kalemler örtüşebilir, toplanmamalıdır.", 11, GREY)

    prod = next((c for c in f["checks"] if c["label"] == "Ürün"), None)
    lot = next((c for c in f["checks"] if c["label"] == "Lot"), None)
    cards = [("Makine", f"{f['combo_name']}: oran %{f['combo_rate']:.2f}. Veride görülüyor."),
             ("Malzeme", f"Lot {lot['name']}: %{lot['rate']:.2f}; {f['combo_name']} hariç %{lot['rate_without_top']:.2f}." if lot else "Veride lot bilgisi yok."),
             ("Metot", f"Ürün {prod['name']}: %{prod['rate']:.2f}. Prosesi sahada incele." if prod else "Sahada iş talimatlarını kontrol et."),
             ("İnsan", "Vardiya devir-teslimi ve eğitim durumu sahada doğrulanmalı."),
             ("Ölçüm", "Ölçüm cihazı doğruluğu veride yok; Gauge R&R ile doğrula."),
             ("Çevre", "Sıcaklık, nem, aydınlatma verisi yok; kayıt altına al.")]
    s = _slide(prs, "Kök neden adayları (6M): sahada doğrulanacak")
    for i, (name, body) in enumerate(cards):
        x, y = 0.6 + (i % 3) * 4.1, 1.8 + (i // 3) * 2.6
        _box(s, x, y, 3.9, 2.35, SOFT)
        _text(s, x + 0.2, y + 0.2, 3.5, 0.5, name, 18, NAVY, True)
        _text(s, x + 0.2, y + 0.85, 3.5, 1.4, body, 14)

    _plan_slides(prs, f)

    for start in range(0, len(decisions), 4):
        s = _slide(prs, "Alınan kararlar")
        for n, note in enumerate(decisions[start:start + 4]):
            note = note.replace("**", "")
            note = note if len(note) <= 280 else note[:277] + "..."
            _text(s, 0.6, 1.8 + n * 1.3, 12.1, 1.2, f"{start + n + 1}. {note}", 15)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
