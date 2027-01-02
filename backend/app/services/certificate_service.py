"""
Phase 7.2 — PMFBY Certificate Generation.

Generates a printable PDF certificate for an approved/verified loss claim,
suitable for PMFBY (Pradhan Mantri Fasal Bima Yojana) handoff. Includes the
Village Pradhan's contact info from VillageContact for local verification.
"""
from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from app.services.scoring_service import SCORE_LABEL
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

if TYPE_CHECKING:
    # Deferred — only needed for type hints, not at runtime (annotations are
    # strings under `from __future__ import annotations`). Keeps this module
    # importable without pulling in the full model/DB stack.
    from app.models.crop import Crop
    from app.models.farm import Farm
    from app.models.loss_report import LossReport
    from app.models.user import User
    from app.models.village_contact import VillageContact


def generate_certificate_pdf(
    report: LossReport,
    farmer: User,
    farm: Farm,
    crop: Crop,
    village_contact: VillageContact | None,
) -> bytes:
    """Builds and returns the certificate PDF as raw bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        topMargin=20 * mm, bottomMargin=20 * mm, leftMargin=20 * mm, rightMargin=20 * mm,
    )
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CertTitle", parent=styles["Title"], fontSize=16, spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "CertSubtitle", parent=styles["Normal"], fontSize=10, textColor=colors.grey, spaceAfter=16,
    )
    section_style = ParagraphStyle(
        "SectionHeader", parent=styles["Heading2"], fontSize=12, spaceBefore=14, spaceAfter=6,
    )

    cert_id = f"FR-CERT-{report.id.hex[:12].upper()}"
    issued_at = datetime.now(UTC)

    story = []
    story.append(Paragraph("FasalRakshak — Crop Loss Verification Certificate", title_style))
    story.append(Paragraph(
        "Issued for PMFBY (Pradhan Mantri Fasal Bima Yojana) claim handoff", subtitle_style
    ))

    header_table = Table(
        [
            ["Certificate ID:", cert_id, "Issued:", issued_at.strftime("%d %b %Y, %H:%M UTC")],
            ["Claim Status:", report.status.replace("_", " ").title(),
             "Confidence Score:", f"{float(report.confidence_score):.1f} / 100"],
        ],
        colWidths=[35 * mm, 55 * mm, 35 * mm, 45 * mm],
    )
    header_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(header_table)
    story.append(Paragraph(SCORE_LABEL, styles["Normal"]))

    story.append(Paragraph("Farmer Details", section_style))
    farmer_table = Table(
        [
            ["Name:", farmer.name, "Phone:", farmer.phone],
            ["Village:", farm.village, "District:", farm.district],
            ["State:", farm.state, "Farm Area:", f"{float(farm.area_acres):.2f} acres"],
        ],
        colWidths=[30 * mm, 55 * mm, 30 * mm, 55 * mm],
    )
    farmer_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(farmer_table)

    story.append(Paragraph("Claim Details", section_style))
    claim_table = Table(
        [
            ["Crop:", crop.crop_type, "Incident Type:", report.incident_type],
            ["Incident Date:", report.incident_time.strftime("%d %b %Y"),
             "Priority:", report.priority.title()],
        ],
        colWidths=[30 * mm, 55 * mm, 30 * mm, 55 * mm],
    )
    claim_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(claim_table)

    if report.ai_assessments and report.ai_assessments[-1].damage_assessed:
        latest_ai = report.ai_assessments[-1]
        story.append(Paragraph("AI Assessment Summary", section_style))
        ai_table = Table(
            [
                ["Predicted Damage:", latest_ai.damage_type],
                ["Damage Estimate:", f"{float(latest_ai.damage_percentage):.1f}%"],
                ["Model Confidence:", f"{float(latest_ai.confidence):.1f}%"],
                ["Model Version:", latest_ai.model_version],
                ["", SCORE_LABEL],
            ],
            colWidths=[40 * mm, 130 * mm],
        )
        ai_table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(ai_table)

    story.append(Paragraph("Village Pradhan Verification Contact", section_style))
    if village_contact:
        pradhan_table = Table(
            [
                ["Pradhan Name:", village_contact.pradhan_name],
                ["Pradhan Phone:", village_contact.pradhan_phone],
            ],
            colWidths=[40 * mm, 130 * mm],
        )
        pradhan_table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(pradhan_table)
    else:
        story.append(Paragraph(
            "No Pradhan contact on file for this village. Manual local verification recommended.",
            styles["Normal"],
        ))

    story.append(Spacer(1, 20 * mm))
    story.append(Paragraph(
        "This certificate is system-generated by FasalRakshak's AI verification pipeline and "
        "serves as supporting evidence for PMFBY claim processing. It does not itself constitute "
        "final claim approval, which remains subject to the insurer's review process.",
        ParagraphStyle("Disclaimer", parent=styles["Normal"], fontSize=8, textColor=colors.grey),
    ))

    doc.build(story)
    return buffer.getvalue()
