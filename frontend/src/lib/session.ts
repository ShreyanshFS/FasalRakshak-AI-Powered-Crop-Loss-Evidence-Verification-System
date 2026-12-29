export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api").replace(/\/$/, "");

export function currentFarmer(token: string | null): string | null {
  if (!token) return null;
  try {
    const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const payload = JSON.parse(atob(part));
    return payload.role === "farmer" && typeof payload.sub === "string" ? payload.sub : null;
  } catch {
    return null;
  }
}

export function ownerId() {
  return currentFarmer(localStorage.getItem("access_token"));
}

type Tokens = { access_token: string; refresh_token: string };

export function saveSession(tokens: Tokens) {
  localStorage.setItem("access_token", tokens.access_token);
  // Keep the long-lived credential scoped to the signed-in tab.
  sessionStorage.setItem("refresh_token", tokens.refresh_token);
  sessionStorage.setItem("session_access", tokens.access_token);
}

function clearSession() {
  localStorage.removeItem("access_token");
  sessionStorage.removeItem("refresh_token");
  sessionStorage.removeItem("session_access");
}

let refreshing: Promise<string> | undefined;
export function renewSession(expired: string): Promise<string> {
  if (refreshing) return refreshing;
  refreshing = (async () => {
    const refresh = sessionStorage.getItem("refresh_token");
    if (localStorage.getItem("access_token") !== expired) throw new Error("Session changed");
    if (!refresh || sessionStorage.getItem("session_access") !== expired) {
      clearSession();
      window.location.replace("/login");
      throw new Error("Sign in again");
    }
    const response = await fetch(API_BASE + "/auth/refresh", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    const body = await response.json();
    if (localStorage.getItem("access_token") !== expired) throw new Error("Session changed");
    if (response.status === 401) {
      clearSession();
      window.location.replace("/login");
    }
    if (!response.ok) throw new Error("Session renewal failed");
    saveSession(body.data);
    return body.data.access_token as string;
  })().finally(() => { refreshing = undefined; });
  return refreshing;
}

export async function uploadEvidence(form: FormData, owner: string) {
  const token = localStorage.getItem("access_token");
  if (!token || currentFarmer(token) !== owner) throw new Error("Sign in as the original farmer");
  const send = (access: string) => fetch(API_BASE + "/reports/submit", {
    method: "POST", body: form, headers: { Authorization: "Bearer " + access },
  });
  const result = await send(token);
  if (result.status !== 401) return result;
  const renewed = await renewSession(token);
  if (currentFarmer(renewed) !== owner) throw new Error("Session changed");
  return send(renewed);
}

export async function logout() {
  const refresh = sessionStorage.getItem("refresh_token");
  clearSession();
  try {
    if (refresh) {
      const response = await fetch(API_BASE + "/auth/logout", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }), signal: AbortSignal.timeout(5000),
      });
      if (!response.ok) throw new Error("Revocation failed");
    }
  } catch {
    window.alert("Signed out locally. The server could not confirm revocation.");
  } finally {
    window.location.replace("/login");
  }
}
