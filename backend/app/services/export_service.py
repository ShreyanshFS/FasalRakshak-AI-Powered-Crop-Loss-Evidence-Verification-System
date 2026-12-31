"""
Phase 7.3 — Batch CSV/XLSX export of loss reports for PMFBY handoff.
"""
from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from app.services.report_dates import local_time
from app.services.scoring_service import report_checks, review_priority

if TYPE_CHECKING:
    from app.models.loss_report import LossReport

CERTIFICATE_ELIGIBLE_STATUSES = {"verified"}

_COLUMNS = [
    "Report ID", "Farmer Name", "Farmer Phone", "Village", "District", "State",
    "Crop", "Incident Type", "Incident Date", "Status", "Priority",
    "Assessment", "Manual check needed", "Checks completed", "Photo quality (0-100)",
    "Integrity", "Weather corroboration (0-100)", "RGB VARI (proxy)", "Certificate Eligible",
]


def _row_for(report: LossReport) -> list:
    checks = report_checks(report)
    row = [
        str(report.id),
        report.farmer.name if report.farmer else "",
        report.farmer.phone if report.farmer else "",
        report.farm.village if report.farm else "",
        report.farm.district if report.farm else "",
        report.farm.state if report.farm else "",
        report.crop.crop_type if report.crop else "",
        report.incident_type,
        local_time(report.incident_time).strftime("%Y-%m-%d") if report.incident_time else "",
        report.status,
        review_priority(report, checks),
        "Current" if checks else "Historical",
        ("Yes" if checks.manual_check_needed else "No") if checks else "Unavailable",
        *(checks.display_values() if checks else ("Unavailable",) * 5),
        "Yes" if report.status in CERTIFICATE_ELIGIBLE_STATUSES else "No",
    ]
    # Keep user-entered spreadsheet values literal in both Excel and CSV readers.
    return [
        "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
        else value for value in row
    ]


def generate_csv_export(reports: list[LossReport]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(_COLUMNS)
    for report in reports:
        writer.writerow(_row_for(report))
    return buffer.getvalue().encode("utf-8-sig")  # BOM so Excel opens UTF-8 cleanly


def generate_xlsx_export(reports: list[LossReport]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Loss Reports"

    header_font = Font(name="Arial", bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="2E7D32", end_color="2E7D32", fill_type="solid")
    body_font = Font(name="Arial")

    for col_idx, header in enumerate(_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill

    for row_idx, report in enumerate(reports, start=2):
        for col_idx, value in enumerate(_row_for(report), start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.font = body_font

    # Reasonable column widths per header length
    for col_idx, header in enumerate(_COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = max(len(header) + 2, 14)

    ws.freeze_panes = "A2"

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
