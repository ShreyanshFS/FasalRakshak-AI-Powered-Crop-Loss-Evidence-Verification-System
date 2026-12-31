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
  crop_detected: string;
  damage_type: string;
  damage_percentage: number;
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
  status: string;
  priority: string;
  confidence_score: number;
  confidence_score_label: string;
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
  avg_confidence_score: number;
  confidence_score_label: string;
  weather: WeatherSummary;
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

  submitReport: async (data: FormData, owner: string) => {
    const res = await api.post<StandardResponse<{ id: string; confidence_score: number; confidence_score_label: string }>>(
      "/reports/submit",
      data,
      { headers: { Authorization: `Bearer ${await accessToken(owner)}` } }
    );
    return res.data.data;
  },

};
