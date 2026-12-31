import { API_BASE, renewSession, saveSession } from "./session";
import axios from "axios";

// Match exact shapes from API_SPECIFICATION.md and backend Pydantic models
export interface LocationOut {
  lat: number;
  lng: number;
}

export interface AnomalyFlagOut {
  flag_type: string;
  severity: "info" | "warning" | "critical";
  reason: string;
  score: number | null;
}

export interface AIAssessmentOut {
  quality_score: number;
  weather_correlation: number | null;
  rgb_vari: number | null;
  anomaly_flags: AnomalyFlagOut[];
}

export interface EvidenceChecks {
  photo_quality: number | null;
  integrity: "duplicate" | "no_duplicate_detected" | null;
  weather: number | null;
  vegetation: number | null;
  completed: number;
  total: number;
  errors: string[];
}

export interface Assessment {
  evidence_checks: EvidenceChecks | null;
  historical: boolean;
  manual_check_needed: boolean;
}

export interface LossReportOut extends Assessment {
  anomaly_flags: AnomalyFlagOut[];
  review_remarks?: string | null;
  id: string;
  farmer_name: string;
  farmer_phone: string;
  village: string;
  district: string;
  state: string;
  crop_type: string;
  incident_type: string;
  incident_time: string;
  status: string;
  priority: string;
  confidence_score: number | null;
  location: LocationOut;
  evidence_image_url: string | null;
  ai_assessment: AIAssessmentOut | null;
}

export interface WeatherSummary {
  rainfall_mm: number | null;
  max_temperature: number | null;
  wind_speed_kmh: number | null;
  anomaly_score: number | null;
  event_type: string | null;
  correlation_narrative: string;
}

export interface GeoCluster {
  cluster_id: string;
  district: string;
  village: string;
  lat: number;
  lng: number;
  report_count: number;
  dominant_incident_type: string;
  historical_count: number;
  photo_checks: number;
  integrity_checks: number;
  weather_checks: number;
  vegetation_checks: number;
  manual_checks: number;
  weather: WeatherSummary;
}

export interface StandardResponse<T> {
  status: "success" | "error";
  message?: string;
  data: T;
}

// Phase 7.3 — POST /reports/batch-export request/response shapes.
// Matches backend/app/schemas/report.py exactly.
export interface BatchExportDateRange {
  start: string; // ISO-8601 date, e.g. "2026-01-01"
  end: string;
}

export interface BatchExportRequest {
  state: string;
  district: string; // required by backend (min_length=1) — not optional
  date_range: BatchExportDateRange;
}

export interface BatchExportPradhanContact {
  name: string | null;
  phone: string | null;
}

export interface BatchExportClaim extends Assessment {
  claim_id: string;
  farmer_name: string;
  farmer_phone: string;
  village: string;
  district: string;
  state: string;
  crop_type: string;
  incident_type: string;
  incident_time: string;
  status: string;
  confidence_score: number | null;
  damage_percentage: number | null;
  weather_correlation: number | null;
  rgb_vari: number | null;
  evidence_reference: string | null;
  pradhan_contact: BatchExportPradhanContact | null;
}

export interface BatchExportResponse {
  batch_id: string;
  state: string;
  district: string;
  date_range: BatchExportDateRange;
  claim_count: number;
  dataset_url: string | null;
  claims: BatchExportClaim[];
}

// Create an Axios instance
export const api = axios.create({
  baseURL: API_BASE,
});

// Interceptor to attach JWT token
api.interceptors.request.use((config) => {
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("access_token");
    if (token) {
      config.headers.set("Authorization", `Bearer ${token}`);
    }
  }
  return config;
});

// Interceptor to surface API errors consistently
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const request = error.config;
    if (error.response?.status !== 401 || !request || request.retried ||
        request.url?.startsWith("/auth/")) throw error;
    const token = request.headers.Authorization?.replace(/^Bearer /, "");
    if (!token) throw error;
    request.retried = true;
    await renewSession(token);
    return api.request(request);
  }
);

export const apiService = {
  // Official Dashboard
  getReports: async () => {
    const res = await api.get<StandardResponse<LossReportOut[]>>("/reports");
    return res.data.data;
  },

  getGeoSummary: async () => {
    const res = await api.get<StandardResponse<GeoCluster[]>>("/reports/geo-summary");
    return res.data.data;
  },

  updateReportStatus: async (reportId: string, status: string, remarks?: string) => {
    const formData = new FormData();
    formData.append("status", status);
    if (remarks) formData.append("remarks", remarks);

    const res = await api.patch<StandardResponse<{ status: string; remarks?: string }>>(`/reports/${reportId}/status`, formData);
    return res.data.data;
  },

  // Farmer Portal
  getMyReports: async () => {
    const res = await api.get<StandardResponse<LossReportOut[]>>("/reports/me");
    return res.data.data;
  },

  submitReport: async (data: FormData) => {
    const res = await api.post<StandardResponse<{ id: string; confidence_score: number | null }>>(
      "/reports/submit",
      data,
      { headers: { "Content-Type": "multipart/form-data" } }
    );
    return res.data.data;
  },

  // Phase 7.3 — Admin: compile a PMFBY handoff batch (data export only, no
  // payment/disbursement action). Backend route is admin-role-gated.
  compilePmfbyBatch: async (payload: BatchExportRequest) => {
    const res = await api.post<StandardResponse<BatchExportResponse>>("/reports/batch-export", payload);
    return res.data.data;
  },

  // Phase 7.2 — Fetch the PMFBY certificate PDF for a verified/auto_approved
  // claim. Response is a raw PDF binary (not the StandardResponse envelope),
  // so it's requested as a blob and paired with the filename the backend
  // set via Content-Disposition.
  getReportCertificate: async (reportId: string) => {
    const res = await api.get(`/reports/${reportId}/certificate`, { responseType: "blob" });
    const disposition = res.headers["content-disposition"] as string | undefined;
    const match = disposition?.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || `fasalrakshak-certificate-${reportId.slice(0, 12)}.pdf`;
    return { blob: res.data as Blob, filename };
  },

  // Auth
  login: async (phone: string, password: string) => {
    const res = await api.post<StandardResponse<{ access_token: string; refresh_token: string; role: string }>>("/auth/login", {
      phone,
      password,
    });

    saveSession(res.data.data);
    return res.data.data;
  },
};

export function apiError(error: unknown, fallback: string) {
  const detail = axios.isAxiosError(error) ? error.response?.data?.detail : undefined;
  return typeof detail === "string" ? detail : fallback;
}
