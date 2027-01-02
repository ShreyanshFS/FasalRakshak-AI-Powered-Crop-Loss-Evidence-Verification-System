import axios from "axios";
import { API_BASE, accessToken } from "./session";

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
  // null while the server has no trained damage model
  crop_detected: string | null;
  damage_type: string | null;
  damage_percentage: number | null;
  quality_score: number;
  blur_score: number;
  weather_correlation: number;
  anomaly_flags: AnomalyFlagOut[];
}

export interface LossReportOut {
  id: string;
  farmer_name: string;
  farmer_phone: string;
  village: string;
  district: string;
  state: string;
  crop_type: string;
  incident_type: string;
  incident_time: string;
  description: string | null;
  status: string;
  priority: string;
  confidence_score: number;
  confidence_score_label: string;
  location: LocationOut;
  evidence_image_url: string | null;
  anomaly_flags: AnomalyFlagOut[];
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
  avg_confidence_score: number;
  confidence_score_label: string;
  weather: WeatherSummary;
}

export interface ExportedClaim {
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
  confidence_score: number;
  confidence_score_label: string;
  damage_percentage: number | null;
  weather_correlation: number | null;
  evidence_reference: string | null;
  pradhan_contact: { name: string | null; phone: string | null } | null;
}

export interface ExportBatch {
  batch_id: string;
  claim_count: number;
  claims: ExportedClaim[];
}

// A certificate exists only for approved claims ("auto_approved" is from older versions).
export const hasCertificate = (status: string) => ["verified", "auto_approved"].includes(status);

export function saveFile(content: Blob, name: string) {
  const url = URL.createObjectURL(content);
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export interface StandardResponse<T> {
  status: "success" | "error";
  message?: string;
  data: T;
}

export const api = axios.create({ baseURL: API_BASE });

api.interceptors.request.use(async config => {
  if (!config.url?.startsWith("/auth/") && !config.headers.has("Authorization")) {
    config.headers.set("Authorization", `Bearer ${await accessToken()}`);
  }
  return config;
});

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
    
    const res = await api.patch<StandardResponse<{ id: string; status: string; remarks: string | null }>>(`/reports/${reportId}/status`, formData);
    return res.data.data;
  },

  // Farmer Portal
  getMyReports: async () => {
    const res = await api.get<StandardResponse<LossReportOut[]>>("/reports/me");
    return res.data.data;
  },

  downloadCertificate: async (reportId: string) => {
    const res = await api.get<Blob>(`/reports/${reportId}/certificate`, { responseType: "blob" });
    saveFile(res.data, `fasalrakshak-certificate-${reportId.slice(0, 8)}.pdf`);
  },

  // Admin
  exportBatch: async (state: string, district: string, start: string, end: string) => {
    const res = await api.post<StandardResponse<ExportBatch>>("/reports/batch-export", {
      state, district, date_range: { start, end },
    });
    return res.data.data;
  },

  createOfficial: async (user: { name: string; phone: string; password: string }) => {
    // This route's path starts with /auth/, which the interceptor leaves without a token.
    await api.post("/auth/admin/users", { ...user, role: "official", language: "en" }, {
      headers: { Authorization: `Bearer ${await accessToken()}` },
    });
  },
};
