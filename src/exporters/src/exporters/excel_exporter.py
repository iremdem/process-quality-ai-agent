from __future__ import annotations

import io
from typing import Any
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd


def export_analysis_excel(df: pd.DataFrame, payload: dict[str, Any]) -> bytes:
    wb = openpyxl.Workbook()
    navy = "1B365D"
    slate = "4A607A"
    zebra = "F8FAFC"

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color=navy, end_color=navy, fill_type="solid")
    border = Border(
        left=Side(style="thin", color="D1D5DB"),
        right=Side(style="thin", color="D1D5DB"),
        top=Side(style="thin", color="D1D5DB"),
        bottom=Side(style="thin", color="D1D5DB"),
    )

    def _style_headers(ws, n_cols: int) -> None:
        for c in range(1, n_cols + 1):
            cell = ws.cell(row=1, column=c)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border
        ws.row_dimensions[1].height = 24

    def _autofit(ws, n_cols: int) -> None:
        for c in range(1, n_cols + 1):
            col_l = get_column_letter(c)
            width = max(len(str(cell.value or "")) + 3 for cell in ws[col_l])
            ws.column_dimensions[col_l].width = min(max(width, 12), 34)

    # 1. KPI ve Uyarılar
    ws_kpi = wb.active
    ws_kpi.title = "KPI_ve_Uyarilar"
    ws_kpi.append(["KPI ID", "Etiket", "Değer", "Birim", "Durum"])
    _style_headers(ws_kpi, 5)
    for r_i, item in enumerate(payload.get("kpis", []), start=2):
        ws_kpi.append([item.get("id"), item.get("label"), item.get("value"), item.get("unit"), item.get("status")])
        for c in range(1, 6):
            ws_kpi.cell(r_i, c).border = border
            if r_i % 2 == 1:
                ws_kpi.cell(r_i, c).fill = PatternFill(start_color=zebra, end_color=zebra, fill_type="solid")
    _autofit(ws_kpi, 5)

    start_alert = len(payload.get("kpis", [])) + 4
    ws_kpi.cell(start_alert, 1, "Uyarı Kodu").font = Font(bold=True, color=navy)
    ws_kpi.cell(start_alert, 2, "Önem").font = Font(bold=True, color=navy)
    ws_kpi.cell(start_alert, 3, "Başlık").font = Font(bold=True, color=navy)
    ws_kpi.cell(start_alert, 4, "Önerilen Aksiyon").font = Font(bold=True, color=navy)
    for idx, alt in enumerate(payload.get("alerts", []), start=start_alert + 1):
        ws_kpi.cell(idx, 1, alt.get("alert_id")).border = border
        ws_kpi.cell(idx, 2, alt.get("severity")).border = border
        ws_kpi.cell(idx, 3, alt.get("title")).border = border
        ws_kpi.cell(idx, 4, alt.get("recommended_action")).border = border

    # 2. Kırılımlar
    ws_br = wb.create_sheet("Kirilimlar")
    ws_br.append(["Yöntem", "Boyut", "Anahtar", "Kayıt", "Değer", "Pay (%)", "Kümülatif (%)"])
    _style_headers(ws_br, 7)
    row_cursor = 2
    for bd in payload.get("breakdowns", []):
        method = bd.get("method", "")
        dim = bd.get("dimension", bd.get("metric", ""))
        for row in bd.get("rows", []):
            ws_br.append([
                method,
                dim,
                row.get("key"),
                row.get("record_count"),
                row.get("value"),
                row.get("share_pct"),
                row.get("cumulative_pct"),
            ])
            for c in range(1, 8):
                ws_br.cell(row_cursor, c).border = border
            row_cursor += 1
    _autofit(ws_br, 7)

    # 3. Temiz Veri (ilk 5.000 satır)
    ws_raw = wb.create_sheet("Temiz_Veri")
    sample_df = df.head(5000).copy()
    ws_raw.append(list(sample_df.columns))
    _style_headers(ws_raw, len(sample_df.columns))
    for i, (_, r) in enumerate(sample_df.iterrows(), start=2):
        vals = [v.isoformat() if hasattr(v, "isoformat") else v for v in r.tolist()]
        ws_raw.append(vals)
    _autofit(ws_raw, len(sample_df.columns))

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()
