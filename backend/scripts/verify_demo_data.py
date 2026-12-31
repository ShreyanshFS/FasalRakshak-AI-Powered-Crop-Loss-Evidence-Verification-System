"""Quick verification of seeded demo data."""
import asyncio
import httpx


async def main():
    async with httpx.AsyncClient(base_url="http://localhost:8000", timeout=30) as c:
        r = await c.post("/api/auth/login", json={"phone": "sih_official_demo", "password": "demo123"})
        r.raise_for_status()
        token = r.json()["data"]["access_token"]
        h = {"Authorization": f"Bearer {token}"}
        reports = (await c.get("/api/reports", headers=h)).json()["data"]
        geo = (await c.get("/api/reports/geo-summary", headers=h)).json()["data"]
        statuses: dict[str, int] = {}
        for rep in reports:
            statuses[rep["status"]] = statuses.get(rep["status"], 0) + 1
        print("Total reports:", len(reports))
        print("Status breakdown:", statuses)
        print("GIS clusters:", len(geo))
        for g in sorted(geo, key=lambda x: -x["report_count"]):
            print(
                f"  {g['village']}, {g['district']}: {g['report_count']} reports, "
                f"dominant={g['dominant_incident_type']}, historical={g['historical_count']}"
            )
        dup = next((x for x in reports if x["id"].startswith("6b218f8b")), None)
        if dup:
            flags = dup["anomaly_flags"]
            print("Duplicate report flags:", [f["flag_type"] for f in flags])
            print("Duplicate status:", dup["status"], "checks:", dup["evidence_checks"])


if __name__ == "__main__":
    asyncio.run(main())
