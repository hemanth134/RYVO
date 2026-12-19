import {
  activateRole,
  clearRole
} from "../../shared/roleSession.js";

const API_URL = window.LHB_API_URL
  || import.meta.env.VITE_API_URL
  || "/api";

export function getToken() {
  return localStorage.getItem("lhb_admin_token")
    || sessionStorage.getItem("lhb_admin_token");
}

export function getAdmin() {
  const raw = localStorage.getItem("lhb_admin")
    || sessionStorage.getItem("lhb_admin");
  try {
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function saveAdminSession(data, remember) {
  const storage = remember ? localStorage : sessionStorage;
  const other = remember ? sessionStorage : localStorage;
  storage.setItem("lhb_admin_token", data.access_token);
  storage.setItem("lhb_admin", JSON.stringify(data.admin));
  other.removeItem("lhb_admin_token");
  other.removeItem("lhb_admin");
  activateRole("ADMIN");
}

export function clearAdminSession() {
  clearRole("ADMIN");
}

function handleExpiredAdminSession(response, token, path) {
  if (!token || ![401, 403].includes(response.status)) return;
  if (path.includes("/admin/login") || path.includes("/admin/logout")) return;
  clearAdminSession();
  window.dispatchEvent(new CustomEvent("lhb-admin-session-expired"));
}

export async function request(path, options = {}) {
  const token = getToken();
  const headers = {
    ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
    ...(options.headers || {})
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`${API_URL}${path}`, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  handleExpiredAdminSession(response, token, path);
  if (!response.ok) {
    const error = new Error(data.message || "The request could not be completed.");
    error.status = response.status;
    throw error;
  }
  return data;
}

export async function fetchPrivateDocument(path) {
  const token = getToken();
  const origin = API_URL.replace(/\/api\/?$/, "");
  const url = path.startsWith("http") ? path : `${origin}${path}`;
  const response = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : {}
  });
  handleExpiredAdminSession(response, token, path);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.message || "Could not load this protected document.");
  }
  return response.blob();
}
