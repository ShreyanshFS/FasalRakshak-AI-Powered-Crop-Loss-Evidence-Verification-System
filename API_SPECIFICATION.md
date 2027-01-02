# API SPECIFICATION: FasalRakshak

## Base URL
`http://localhost:8000/api`

---

## Endpoints

### 1. `GET /api/reports`
* **Description**: Retrieves all submitted loss reports for official inbox.
* **Authentication**: Bearer Token (Role: `official` or `admin`).
* **Response `200 OK`**:
```json
{
  "status": "success",
  "data": [
    {
      "id": "rep-101",
      "farmer_name": "Ramesh Kumar",
      "farmer_phone": "+91 9876543210",
      "village": "Kheri",
      "district": "Karnal",
      "state": "Haryana",
      "crop_type": "Wheat",
      "incident_type": "Inundation / Flood",
      "status": "under_review", // Possible values: 'submitted', 'under_review', 'auto_approved', 'auto_rejected', 'verified', 'rejected', 'more_info_required'
      "priority": "high",
      "confidence_score": 88.5,
      "location": { "lat": 29.6857, "lng": 76.9905 },
      "evidence_image_url": "https://...",
      "ai_assessment": {
        "crop_detected": "Wheat",
        "damage_type": "Waterlogging",
        "damage_percentage": 75.0,
        "quality_score": 92.0,
        "blur_score": 184.2,
        "weather_correlation": 85.0,
        "anomaly_flags": []
      },
      "anomaly_flags": []
    }
  ]
}
```
* `crop_detected`, `damage_type` and `damage_percentage` are `null` while no trained damage model is configured.
* `ai_assessment` is `null` if the automatic checks failed. The claim is then `under_review` with a `processing_failed` entry in the top-level `anomaly_flags`.

---

### 2. `POST /api/reports/submit`
* **Description**: Submits a new crop loss report with evidence image.
* **Content-Type**: `multipart/form-data`
* **Form Fields**:
  - `crop_type` (string)
  - `incident_type` (string)
  - `village`, `district`, `state` (string)
  - `lat`, `lng` (float)
  - `incident_time` (ISO-8601 date and time, not in the future)
  - `description` (string, optional)
  - `draft_id` (UUID, optional): confirms a weather-triggered draft
  - `report_id` (UUID, optional): an id chosen by the client. Sending the same claim again with the same id returns the saved claim instead of creating another.
  - `file` (binary image)
* **Response `201 Created`**:
```json
{
  "status": "success",
  "message": "Loss report verified & submitted",
  "data": {
    "id": "rep-9a2f1b",
    "confidence_score": 84.5
  }
}
```

---

### 3. `PATCH /api/reports/{report_id}/status`
* **Description**: Official action to approve, reject, or request details. (Officials can override prior AI `auto_approved` or `auto_rejected` decisions).
* **Form Fields**:
  - `status` (string: `verified` | `rejected` | `more_info_required`)
  - `remarks` (string)
* **Response `200 OK`**:
```json
{
  "status": "success",
  "data": {
    "id": "rep-101",
    "status": "verified",
    "remarks": "Approved after inspecting EXIF geotag and weather rainfall match."
  }
}
```

---

### 4. `POST /api/auth/register-official` (Planned — Phase 5)
* **Description**: Creates a new Official (HQ) account. Admin-only endpoint.
* **Authentication**: Bearer Token (Role: `admin`).
* **Request Body**:
```json
{
  "name": "Suresh Gupta",
  "phone": "+91 9988776655",
  "role": "official"
}
```
* **Response `201 Created`**:
```json
{
  "status": "success",
  "message": "Official account created successfully."
}
```

---

### 5. `GET /api/reports/{report_id}/certificate` (Implemented — Phase 7)
- **Role:** Farmer (own), Official, Admin
- **Description:** Generates and returns a PMFBY-compliant verification certificate (PDF).
- **Responses:**
  - `200 OK`: PDF file bytes (`application/pdf`)
  - `400 Bad Request`: Claim not in an eligible status (`verified` or `auto_approved`).

### 6. `POST /api/reports/batch-export` (Implemented — Phase 7)
- **Role:** Admin
- **Description:** Compiles all newly-verified claims for a given district into a PMFBY handoff dataset, and generates Pradhan notifications for affected villages.
- **Request Body**:
```json
{
  "state": "Haryana",
  "district": "Karnal",
  "date_range": { "start": "2026-08-01", "end": "2026-08-15" }
}
```
* **Response `200 OK`**: Returns compiled dataset URL and logs Pradhan notification trigger.

*(Note: Endpoints for farmer claim status conversion from `pending_farmer_confirmation` to `submitted` will mirror the existing `POST /api/reports/submit` flow but operate as an update, planned for Phase 6.)*
