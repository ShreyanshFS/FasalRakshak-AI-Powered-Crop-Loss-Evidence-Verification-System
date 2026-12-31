#!/usr/bin/env python3
"""
SIH Demo Data Seed Script — Phase 4.

Creates 9 farms across Punjab, Maharashtra, and Karnataka with ~15 loss reports
covering all 8 incident types. Reuses 2–3 real images already in MinIO (no new AI images).

Prerequisites:
  cd backend && docker compose up -d
  uvicorn app.main:app --reload --port 8000   # in a separate terminal

Usage:
  cd backend
  python scripts/seed_demo_data.py
  python scripts/seed_demo_data.py --base-url http://localhost:8000
"""
from __future__ import annotations

import argparse
import asyncio
from dotenv import dotenv_values
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import select

# Allow imports from backend root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.db.session import AsyncSessionLocal
# Register all ORM mappers before any DB use (mirrors init_db.py)
from app.models import ai_assessment, anomaly_flag, case_history, crop as _crop  # noqa: F401
from app.models import evidence, farm as _farm, loss_report, user as _user, weather_event  # noqa: F401
from app.models.crop import Crop
from app.models.farm import Farm
from app.models.loss_report import LossReport
from app.models.user import User
from app.services.auth_service import create_user, get_user_by_phone
from app.services.storage_service import upload_bytes
from tests.helpers.demo_images import load_demo_images

# ── CV model coverage (MobileNetV3-Small, 9 classes) ─────────────────────────
# Covered: Flood, Pest Outbreak (partial)
# NOT covered: Drought, Hail, Fire, Frost, Cyclone, Landslide
CV_COVERED = {"Flood", "Pest Outbreak"}

BASE_URL = "http://localhost:8000"
DEMO_PASSWORD = dotenv_values(".env").get("DEMO_PASSWORD")

# Monsoon date with verified rainfall correlation (CHANGELOG run: 12.8 mm Ludhiana)
WEATHER_FLOOD_DATE = "2025-07-15T08:00:00+00:00"


@dataclass
class ReportSpec:
    farmer_phone: str
    farmer_name: str
    village: str
    district: str
    state: str
    lat: float
    lng: float
    crop: str
    incident: str
    incident_time: str
    description: str
    image_index: int  # 0–2 into demo image list
    is_duplicate: bool = False  # reuse image 0 bytes intentionally
    skip_ai: bool = False       # leave as submitted (pending pipeline)
    target_status: str | None = None  # official PATCH after AI (verified/rejected)


# 9 farm locations clustered by village for GIS map
REPORT_SPECS: list[ReportSpec] = [
    # ── Punjab / Ludhiana — Doraha cluster (4 reports) ───────────────────────
    ReportSpec("sih_farmer_p01", "Rajinder Singh", "Doraha", "Ludhiana", "Punjab",
               30.8010, 76.0230, "Wheat", "Flood", WEATHER_FLOOD_DATE,
               "Wheat fields submerged after overnight rain", 0),
    ReportSpec("sih_farmer_p01", "Rajinder Singh", "Doraha", "Ludhiana", "Punjab",
               30.8050, 76.0280, "Rice", "Flood", WEATHER_FLOOD_DATE,
               "Paddy inundation along Sutlej canal belt", 1),
    ReportSpec("sih_farmer_p01", "Rajinder Singh", "Doraha", "Ludhiana", "Punjab",
               30.8030, 76.0250, "Wheat", "Drought", "2025-05-20T10:00:00+00:00",
               "Cracked soil, no rain for 3 weeks — CV has no Drought class", 2),
    ReportSpec("sih_farmer_p02", "Gurpreet Kaur", "Doraha", "Ludhiana", "Punjab",
               30.8070, 76.0300, "Cotton", "Flood", WEATHER_FLOOD_DATE,
               "DUPLICATE PHOTO — same image resubmitted (pHash fraud demo)", 0,
               is_duplicate=True),
    # ── Punjab / Ludhiana — Khanna cluster (3 reports) ───────────────────────
    ReportSpec("sih_farmer_p02", "Gurpreet Kaur", "Khanna", "Ludhiana", "Punjab",
               30.7040, 76.2210, "Rice", "Pest Outbreak", "2025-08-01T06:00:00+00:00",
               "Brown spot on rice leaves — CV partially covers Pest", 1),
    ReportSpec("sih_farmer_p02", "Gurpreet Kaur", "Khanna", "Ludhiana", "Punjab",
               30.7080, 76.2250, "Wheat", "Hail", "2025-04-10T14:00:00+00:00",
               "Hail damage to standing wheat — CV has no Hail class", 2),
    ReportSpec("sih_farmer_p02", "Gurpreet Kaur", "Khanna", "Ludhiana", "Punjab",
               30.7060, 76.2230, "Cotton", "Fire", "2025-03-05T16:00:00+00:00",
               "Stubble burn spread to cotton edge — CV has no Fire class", 0,
               target_status="rejected"),
    # ── Maharashtra / Nashik — Sinnar cluster (3 reports) ────────────────────
    ReportSpec("sih_farmer_m01", "Suresh Patil", "Sinnar", "Nashik", "Maharashtra",
               19.8450, 73.7490, "Rice", "Flood",
               "2025-07-20T09:00:00+00:00",
               "Monsoon flood in rice paddies near Godavari tributary", 1),
    ReportSpec("sih_farmer_m01", "Suresh Patil", "Sinnar", "Nashik", "Maharashtra",
               19.8480, 73.7520, "Cotton", "Cyclone", "2025-06-15T12:00:00+00:00",
               "Cyclone wind damage — CV has no Cyclone class", 2),
    ReportSpec("sih_farmer_m01", "Suresh Patil", "Ozar", "Nashik", "Maharashtra",
               20.0950, 73.9280, "Wheat", "Frost", "2025-01-10T05:00:00+00:00",
               "Unexpected frost on wheat — CV has no Frost class", 0,
               target_status="verified"),
    # ── Karnataka / Belgaum — Khanapur + Bailhongal clusters (4 reports) ─────
    ReportSpec("sih_farmer_k01", "Laxmi Gowda", "Khanapur", "Belgaum", "Karnataka",
               15.5120, 74.5080, "Cotton", "Pest Outbreak", "2025-07-25T07:00:00+00:00",
               "Boll rot symptoms on cotton — CV partially covers Pest", 1,
               target_status="verified"),
    ReportSpec("sih_farmer_k01", "Laxmi Gowda", "Khanapur", "Belgaum", "Karnataka",
               15.5150, 74.5110, "Wheat", "Landslide", "2025-08-05T11:00:00+00:00",
               "Soil slide after heavy rain — CV has no Landslide class", 2),
    ReportSpec("sih_farmer_k02", "Basavaraj Naik", "Bailhongal", "Belgaum", "Karnataka",
               15.8130, 74.8580, "Rice", "Drought", "2025-04-25T10:00:00+00:00",
               "Water stress in rabi rice — CV has no Drought class", 0),
    ReportSpec("sih_farmer_k02", "Basavaraj Naik", "Bailhongal", "Belgaum", "Karnataka",
               15.8160, 74.8610, "Cotton", "Hail", "2025-03-18T15:00:00+00:00",
               "Hail scarring on cotton bolls — CV has no Hail class", 1,
               target_status="rejected"),
    # ── Pending AI (submitted, no pipeline trigger) ──────────────────────────
    ReportSpec("sih_farmer_k02", "Basavaraj Naik", "Athani", "Belgaum", "Karnataka",
               16.7260, 74.9560, "Wheat", "Flood", datetime.now(UTC).isoformat(),
               "Fresh submission — AI processing pending (submitted status demo)", 2,
               skip_ai=True),
]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _ensure_user(
    client: httpx.AsyncClient,
    db,
    *,
    name: str,
    phone: str,
    role: str,
) -> str:
    """Register user via API if not exists; return JWT."""
    resp = await client.post(
        f"{client.base_url}/api/auth/login",
        json={"phone": phone, "password": DEMO_PASSWORD},
    )
    if resp.status_code == 200:
        return resp.json()["data"]["access_token"]

    # Create via DB (avoids 409 noise) then login
    existing = await get_user_by_phone(db, phone)
    if existing is None:
        await create_user(db, name=name, phone=phone, password=DEMO_PASSWORD, role=role, language="hi")
    resp = await client.post(
        f"{client.base_url}/api/auth/login",
        json={"phone": phone, "password": DEMO_PASSWORD},
    )
    resp.raise_for_status()
    return resp.json()["data"]["access_token"]


async def _submit_via_api(
    client: httpx.AsyncClient,
    farmer_token: str,
    spec: ReportSpec,
    image_bytes: bytes,
) -> str:
    resp = await client.post(
        f"{client.base_url}/api/reports/submit",
        headers=_auth(farmer_token),
        data={
            "crop_type": spec.crop,
            "incident_type": spec.incident,
            "village": spec.village,
            "district": spec.district,
            "state": spec.state,
            "lat": str(spec.lat),
            "lng": str(spec.lng),
            "incident_time": spec.incident_time,
            "description": spec.description,
        },
        files={"file": ("evidence.jpg", image_bytes, "image/jpeg")},
        timeout=60.0,
    )
    resp.raise_for_status()
    return resp.json()["data"]["id"]


async def _create_pending_report(db, spec: ReportSpec, image_bytes: bytes) -> str:
    """Insert a submitted report without triggering the AI pipeline."""
    result = await db.execute(select(User).where(User.phone == spec.farmer_phone))
    farmer = result.scalar_one()
    farm_result = await db.execute(
        select(Farm).where(
            Farm.farmer_id == farmer.id,
            Farm.village == spec.village,
            Farm.district == spec.district,
        )
    )
    farm = farm_result.scalar_one_or_none()
    if farm is None:
        farm = Farm(
            farmer_id=farmer.id,
            farm_name=f"{spec.village} Farm",
            area_acres=2.5,
            village=spec.village,
            district=spec.district,
            state=spec.state,
            location=from_shape(Point(spec.lng, spec.lat), srid=4326),
        )
        db.add(farm)
        await db.flush()

    crop_result = await db.execute(
        select(Crop).where(Crop.farm_id == farm.id, Crop.crop_type == spec.crop)
    )
    crop = crop_result.scalar_one_or_none()
    if crop is None:
        crop = Crop(farm_id=farm.id, crop_type=spec.crop)
        db.add(crop)
        await db.flush()

    report = LossReport(
        farmer_id=farmer.id,
        farm_id=farm.id,
        crop_id=crop.id,
        incident_type=spec.incident,
        incident_time=datetime.fromisoformat(spec.incident_time),
        description=spec.description,
        location=from_shape(Point(spec.lng, spec.lat), srid=4326),
        status="submitted",
        priority="medium",
        confidence_score=0.0,
    )
    db.add(report)
    await db.flush()

    object_name = f"evidence/{report.id}/{uuid.uuid4().hex}.jpg"
    upload_bytes(object_name, image_bytes, content_type="image/jpeg")
    await db.commit()
    return str(report.id)


async def _wait_for_processing(
    client: httpx.AsyncClient,
    official_token: str,
    report_ids: list[str],
    timeout_sec: float = 300.0,
) -> None:
    pending = set(report_ids)
    deadline = time.monotonic() + timeout_sec
    print(f"\nWaiting for AI pipeline on {len(pending)} reports (max {timeout_sec}s)...")

    while pending and time.monotonic() < deadline:
        resp = await client.get(
            f"{client.base_url}/api/reports",
            headers=_auth(official_token),
        )
        resp.raise_for_status()
        reports = {r["id"]: r for r in resp.json()["data"]}
        done = {rid for rid in pending if rid in reports and reports[rid]["confidence_score"] > 0}
        pending -= done
        if pending:
            await asyncio.sleep(4)
        else:
            break

    if pending:
        print(f"WARNING: Timed out waiting for: {pending}")
    else:
        print("OK: All reports processed by AI pipeline.")


async def _patch_status(
    client: httpx.AsyncClient,
    official_token: str,
    report_id: str,
    status: str,
    remarks: str,
) -> None:
    resp = await client.patch(
        f"{client.base_url}/api/reports/{report_id}/status",
        headers=_auth(official_token),
        data={"status": status, "remarks": remarks},
    )
    resp.raise_for_status()


def _print_summary(processed: list[tuple[ReportSpec, str]]) -> None:
    print("\n" + "=" * 72)
    print("SIH DEMO SEED SUMMARY")
    print("=" * 72)
    print(f"{'Location':<28} {'Crop':<8} {'Incident':<14} {'CV?':<5} {'Report ID'}")
    print("-" * 72)
    for spec, rid in processed:
        loc = f"{spec.village}, {spec.district}"
        cv = "Yes" if spec.incident in CV_COVERED else "No*"
        flag = " DUP" if spec.is_duplicate else (" PND" if spec.skip_ai else "")
        print(f"{loc:<28} {spec.crop:<8} {spec.incident:<14} {cv:<5} {rid[:8]}...{flag}")
    print("-" * 72)
    print("* Incidents marked No rely on weather/quality scores; CV prediction is")
    print("  nearest-pixel match only — officials see cv_mismatch_warning flag.")
    print("  Official : sih_official_demo")
    print("  Farmers  : sih_farmer_p01, sih_farmer_p02, sih_farmer_m01, sih_farmer_k01, sih_farmer_k02")
    print("\nGIS clusters: Doraha + Khanna (Punjab), Sinnar + Ozar (Maharashtra),")
    print("              Khanapur + Bailhongal + Athani (Karnataka)")


async def main(base_url: str) -> None:
    if not DEMO_PASSWORD:
        raise SystemExit("Set DEMO_PASSWORD in backend/.env before running the demo script.")
    images = load_demo_images(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket=settings.minio_bucket_name,
        max_count=3,
    )
    if not images:
        print("ERROR: No usable images in MinIO. Run manual testing first.")
        sys.exit(1)
    print(f"Loaded {len(images)} reused evidence image(s) from MinIO.")

    duplicate_bytes = images[0][1]
    farmer_tokens: dict[str, str] = {}
    processed: list[tuple[ReportSpec, str]] = []
    ai_report_ids: list[str] = []
    status_patches: list[tuple[str, str, str]] = []

    async with httpx.AsyncClient(base_url=base_url, timeout=60.0) as client:
        # Health check
        try:
            health = await client.get("/")
            health.raise_for_status()
        except httpx.ConnectError:
            print(f"ERROR: API not reachable at {base_url}. Start uvicorn first.")
            sys.exit(1)

        async with AsyncSessionLocal() as db:
            official_token = await _ensure_user(
                client, db, name="SIH Demo Official", phone="sih_official_demo", role="official"
            )
            for phone in {s.farmer_phone for s in REPORT_SPECS}:
                name = next(s.farmer_name for s in REPORT_SPECS if s.farmer_phone == phone)
                farmer_tokens[phone] = await _ensure_user(
                    client, db, name=name, phone=phone, role="farmer"
                )

            for spec in REPORT_SPECS:
                if spec.is_duplicate:
                    img = duplicate_bytes
                else:
                    img = images[spec.image_index % len(images)][1]

                if spec.skip_ai:
                    rid = await _create_pending_report(db, spec, img)
                    print(f"  [PENDING] {spec.incident} @ {spec.village} -> {rid[:8]}...")
                else:
                    rid = await _submit_via_api(client, farmer_tokens[spec.farmer_phone], spec, img)
                    ai_report_ids.append(rid)
                    cv_note = "CV-Y" if spec.incident in CV_COVERED else "CV-N"
                    print(f"  [SUBMIT]  {spec.incident} @ {spec.village} ({cv_note}) -> {rid[:8]}...")
                    if spec.target_status:
                        status_patches.append((
                            rid,
                            spec.target_status,
                            f"SIH demo seed — marked {spec.target_status} for dashboard variety.",
                        ))

                processed.append((spec, rid))

        if ai_report_ids:
            await _wait_for_processing(client, official_token, ai_report_ids)

        for rid, status, remarks in status_patches:
            await _patch_status(client, official_token, rid, status, remarks)
            print(f"  [PATCH]   {rid[:8]}... -> {status}")

    _print_summary(processed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed SIH demo data for FasalRakshak")
    parser.add_argument("--base-url", default=BASE_URL, help="FastAPI base URL")
    args = parser.parse_args()
    asyncio.run(main(args.base_url))
