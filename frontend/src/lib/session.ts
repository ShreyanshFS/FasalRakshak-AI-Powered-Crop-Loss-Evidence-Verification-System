export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api";
export type Tokens = { access_token: string; refresh_token: string };
type Identity = { sub: string; role: "farmer" | "official" | "admin"; exp: number };

export function identity(token = sessionStorage.getItem("access_token")): Identity | null {
  if (!token) return null;
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return payload.sub && ["farmer", "official", "admin"].includes(payload.role) ? payload : null;
  } catch {
    return null;
  }
}

export function farmerId() {
  const user = identity();
  return user?.role === "farmer" ? user.sub : null;
}

export function saveSession(tokens: Tokens) {
  localStorage.removeItem("access_token"); // discard old demo login
  sessionStorage.setItem("access_token", tokens.access_token);
  sessionStorage.setItem("refresh_token", tokens.refresh_token);
}

function clearSession() {
  sessionStorage.removeItem("access_token");
  sessionStorage.removeItem("refresh_token");
  localStorage.removeItem("access_token");
}

export async function signOut() {
  const refresh_token = sessionStorage.getItem("refresh_token");
  clearSession();
  if (refresh_token) {
    void fetch(API_BASE + "/auth/logout", {
      method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token }),
    }).catch(() => console.warn("Offline sign-out cleared the local session only."));
  }
  window.location.replace("/login");
}

let refreshing: Promise<void> | null = null;
async function renew(refresh_token: string) {
  const result = await fetch(API_BASE + "/auth/refresh", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token }),
  });
  const body = await result.json();
  if (sessionStorage.getItem("refresh_token") !== refresh_token) return;
  if (result.status === 401) {
    clearSession();
    window.location.replace("/login");
  }
  if (!result.ok) throw new Error("Session refresh failed");
  saveSession(body.data);
}

// Never attach a replacement account's credential to a queued photo.
export async function accessToken(owner?: string) {
  const before = identity();
  if (!before || (owner && farmerId() !== owner)) throw new Error("Sign in to the original account");
  if (before.exp <= Date.now() / 1000 + 10) {
    const refresh = sessionStorage.getItem("refresh_token");
    if (!refresh) throw new Error("Sign in again");
    refreshing ??= renew(refresh).finally(() => { refreshing = null; });
    await refreshing;
  }
  const token = sessionStorage.getItem("access_token");
  if (!token || identity(token)?.sub !== before.sub) throw new Error("Session changed");
  return token;
}
