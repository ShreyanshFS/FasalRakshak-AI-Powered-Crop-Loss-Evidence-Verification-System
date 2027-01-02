#!/usr/bin/env python3
"""
SIH Demo Data Seed Script — Phase 4.

Creates farms across Punjab, Maharashtra, and Karnataka with 14 loss reports
covering all 8 incident types. Evidence photos are generated patterns unless you
pass a folder of your own with --photos.

Prerequisites:
  cd backend && docker compose up -d
  uvicorn app.main:app --reload --port 8000   # in a separate terminal

Usage:
  cd backend
  python scripts/seed_demo_data.py
  python scripts/seed_demo_data.py --photos path/to/crop_photos
"""
from __future__ import annotations

import argparse
import asyncio
from dotenv import dotenv_values
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

# Allow imports from backend root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.session import AsyncSessionLocal
# Register all ORM mappers before any DB use (mirrors init_db.py)
from app.models import ai_assessment, anomaly_flag, case_history, crop as _crop  # noqa: F401
from app.models import evidence, farm as _farm, loss_report, user as _user, weather_event  # noqa: F401
from app.services.auth_service import create_user, get_user_by_phone
from tests.helpers.photos import make_photo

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
    is_duplicate: bool = False  # reuse the first report's photo on purpose
    target_status: str | None = None  # official PATCH after AI (verified/rejected)


# 9 farm locations clustered by village for GIS map
REPORT_SPECS: list[ReportSpec] = [
    # ── Punjab / Ludhiana — Doraha cluster (4 reports) ───────────────────────
    ReportSpec("sih_farmer_p01", "Rajinder Singh", "Doraha", "Ludhiana", "Punjab",
               30.8010, 76.0230, "Wheat", "Flood", WEATHER_FLOOD_DATE,
               "Wheat fields submerged after overnight rain"),
    ReportSpec("sih_farmer_p01", "Rajinder Singh", "Doraha", "Ludhiana", "Punjab",
               30.8050, 76.0280, "Rice", "Flood", WEATHER_FLOOD_DATE,
               "Paddy inundation along Sutlej canal belt"),
    ReportSpec("sih_farmer_p01", "Rajinder Singh", "Doraha", "Ludhiana", "Punjab",
               30.8030, 76.0250, "Wheat", "Drought", "2025-05-20T10:00:00+00:00",
               "Cracked soil, no rain for 3 weeks"),
    ReportSpec("sih_farmer_p02", "Gurpreet Kaur", "Doraha", "Ludhiana", "Punjab",
               30.8070, 76.0300, "Cotton", "Flood", WEATHER_FLOOD_DATE,
               "DUPLICATE PHOTO — same image resubmitted (pHash fraud demo)",
               is_duplicate=True),
    # ── Punjab / Ludhiana — Khanna cluster (3 reports) ───────────────────────
    ReportSpec("sih_farmer_p02", "Gurpreet Kaur", "Khanna", "Ludhiana", "Punjab",
               30.7040, 76.2210, "Rice", "Pest Outbreak", "2025-08-01T06:00:00+00:00",
               "Brown spot on rice leaves"),
    ReportSpec("sih_farmer_p02", "Gurpreet Kaur", "Khanna", "Ludhiana", "Punjab",
               30.7080, 76.2250, "Wheat", "Hail", "2025-04-10T14:00:00+00:00",
               "Hail damage to standing wheat"),
    ReportSpec("sih_farmer_p02", "Gurpreet Kaur", "Khanna", "Ludhiana", "Punjab",
               30.7060, 76.2230, "Cotton", "Fire", "2025-03-05T16:00:00+00:00",
               "Stubble burn spread to cotton edge",
               target_status="rejected"),
    # ── Maharashtra / Nashik — Sinnar cluster (3 reports) ────────────────────
    ReportSpec("sih_farmer_m01", "Suresh Patil", "Sinnar", "Nashik", "Maharashtra",
               19.8450, 73.7490, "Rice", "Flood",
               "2025-07-20T09:00:00+00:00",
               "Monsoon flood in rice paddies near Godavari tributary"),
    ReportSpec("sih_farmer_m01", "Suresh Patil", "Sinnar", "Nashik", "Maharashtra",
               19.8480, 73.7520, "Cotton", "Cyclone", "2025-06-15T12:00:00+00:00",
               "Cyclone wind damage"),
    ReportSpec("sih_farmer_m01", "Suresh Patil", "Ozar", "Nashik", "Maharashtra",
               20.0950, 73.9280, "Wheat", "Frost", "2025-01-10T05:00:00+00:00",
               "Unexpected frost on wheat",
               target_status="verified"),
    # ── Karnataka / Belgaum — Khanapur + Bailhongal clusters (4 reports) ─────
    ReportSpec("sih_farmer_k01", "Laxmi Gowda", "Khanapur", "Belgaum", "Karnataka",
               15.5120, 74.5080, "Cotton", "Pest Outbreak", "2025-07-25T07:00:00+00:00",
               "Boll rot symptoms on cotton",
               target_status="verified"),
    ReportSpec("sih_farmer_k01", "Laxmi Gowda", "Khanapur", "Belgaum", "Karnataka",
               15.5150, 74.5110, "Wheat", "Landslide", "2025-08-05T11:00:00+00:00",
               "Soil slide after heavy rain"),
    ReportSpec("sih_farmer_k02", "Basavaraj Naik", "Bailhongal", "Belgaum", "Karnataka",
               15.8130, 74.8580, "Rice", "Drought", "2025-04-25T10:00:00+00:00",
               "Water stress in rabi rice"),
    ReportSpec("sih_farmer_k02", "Basavaraj Naik", "Bailhongal", "Belgaum", "Karnataka",
               15.8160, 74.8610, "Cotton", "Hail", "2025-03-18T15:00:00+00:00",
               "Hail scarring on cotton bolls",
               target_status="rejected"),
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
    print(f"{'Location':<28} {'Crop':<8} {'Incident':<14} {'Report ID'}")
    print("-" * 72)
    for spec, rid in processed:
        loc = f"{spec.village}, {spec.district}"
        flag = " DUP" if spec.is_duplicate else ""
        print(f"{loc:<28} {spec.crop:<8} {spec.incident:<14} {rid[:8]}...{flag}")
    print("-" * 72)
    print("  Official : sih_official_demo")
    print("  Farmers  : sih_farmer_p01, sih_farmer_p02, sih_farmer_m01, sih_farmer_k01, sih_farmer_k02")
    print("\nGIS clusters: Doraha + Khanna (Punjab), Sinnar + Ozar (Maharashtra),")
    print("              Khanapur + Bailhongal (Karnataka)")


async def main(base_url: str, photos: Path | None) -> None:
    if not DEMO_PASSWORD:
        raise SystemExit("Set DEMO_PASSWORD in backend/.env before running the demo script.")
    found = sorted(
        path for path in (photos.iterdir() if photos else [])
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )
    if photos and not found:
        raise SystemExit(f"No JPEG, PNG or WebP photos in {photos}.")
    # A photo used twice is flagged as a duplicate, so use one per report if you can.
    images = [path.read_bytes() for path in found] or [make_photo() for _ in REPORT_SPECS]
    farmer_tokens: dict[str, str] = {}
    processed: list[tuple[ReportSpec, str]] = []
    report_ids: list[str] = []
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

            for index, spec in enumerate(REPORT_SPECS):
                img = images[0 if spec.is_duplicate else index % len(images)]

                rid = await _submit_via_api(client, farmer_tokens[spec.farmer_phone], spec, img)
                report_ids.append(rid)
                print(f"  [SUBMIT]  {spec.incident} @ {spec.village} -> {rid[:8]}...")
                if spec.target_status:
                    status_patches.append((
                        rid,
                        spec.target_status,
                        f"SIH demo seed — marked {spec.target_status} for dashboard variety.",
                    ))

                processed.append((spec, rid))

        if report_ids:
            await _wait_for_processing(client, official_token, report_ids)

        for rid, status, remarks in status_patches:
            await _patch_status(client, official_token, rid, status, remarks)
            print(f"  [PATCH]   {rid[:8]}... -> {status}")

    _print_summary(processed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed SIH demo data for FasalRakshak")
    parser.add_argument("--base-url", default=BASE_URL, help="FastAPI base URL")
    parser.add_argument("--photos", type=Path, help="Folder of crop photos to use as evidence")
    args = parser.parse_args()
    asyncio.run(main(args.base_url, args.photos))
