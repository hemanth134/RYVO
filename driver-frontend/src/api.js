import {
  activateRole,
  clearRole
} from "../../shared/roleSession.js";

const API_URL = window.LHB_API_URL
  || import.meta.env.VITE_API_URL
  || "/api";

export function getToken() {
  return localStorage.getItem("driver_token")
    || sessionStorage.getItem("driver_token");
}

export function saveSession(data, remember = true) {
  const storage = remember ? localStorage : sessionStorage;
  const otherStorage = remember ? sessionStorage : localStorage;
  storage.setItem("driver_token", data.access_token);
  storage.setItem("driver_details", JSON.stringify(data.driver));
  otherStorage.removeItem("driver_token");
  otherStorage.removeItem("driver_details");
  activateRole("DRIVER");
}

export function getDriver() {
  const raw = localStorage.getItem("driver_details")
    || sessionStorage.getItem("driver_details");
  try {
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function clearSession() {
  clearRole("DRIVER");
}

export async function request(path, options = {}) {
  const token = getToken();
  const isForm = options.body instanceof FormData;
  const headers = {
    ...(isForm ? {} : { "Content-Type": "application/json" }),
    ...(options.headers || {})
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.message || "Request could not be completed.");
  }
  return data;
}

export async function fetchDocument(path) {
  const token = getToken();
  const apiPath = path.startsWith("/api/") ? path.slice(4) : path;
  const response = await fetch(`${API_URL}${apiPath}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {}
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.message || "Could not load the document.");
  }
  return response.blob();
}

