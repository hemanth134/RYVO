import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Capacitor } from "@capacitor/core";
import { App as CapacitorApp } from "@capacitor/app";
import { StatusBar, Style } from "@capacitor/status-bar";
import CustomerApp from "../../passenger-frontend/src/App.jsx";
import { API_URL } from "../../passenger-frontend/src/api.js";
import "../../passenger-frontend/src/index.css";
import "../../shared/ryvo.css";
import "./mobile.css";

function isConfiguredApiUrl(value) {
  try {
    const url = new URL(value);
    return url.hostname !== "api.example.com"
      && (url.protocol === "https:"
        || ["localhost", "127.0.0.1", "10.0.2.2"].includes(url.hostname));
  } catch {
    return false;
  }
}

function isConfiguredMapsKey(value) {
  return Boolean(value?.trim());
}

function ConfigurationNotice() {
  return (
    <main className="ryvo-app-configuration" role="alert">
      <h1>RYVO setup required</h1>
      <p>Set VITE_API_URL and VITE_GOOGLE_MAPS_BROWSER_API_KEY in .env, then rebuild the app.</p>
    </main>
  );
}

const mapsBrowserApiKey = import.meta.env.VITE_GOOGLE_MAPS_BROWSER_API_KEY;
window.RYVO_NATIVE_APP = Capacitor.isNativePlatform();

const rootElement = document.getElementById("root");
if (!rootElement) throw new Error("The RYVO app root element is missing.");

createRoot(rootElement).render(
  <StrictMode>
    {isConfiguredApiUrl(API_URL) && isConfiguredMapsKey(mapsBrowserApiKey)
      ? <CustomerApp />
      : <ConfigurationNotice />}
  </StrictMode>
);

if (Capacitor.isNativePlatform()) {
  StatusBar.setStyle({ style: Style.Light }).catch((error) => {
    console.error("Could not configure the Android status bar.", error);
  });
  CapacitorApp.addListener("backButton", () => {
    const backEvent = new CustomEvent("ryvo:android-back", { cancelable: true });
    window.dispatchEvent(backEvent);
    if (!backEvent.defaultPrevented) CapacitorApp.exitApp();
  });
}
