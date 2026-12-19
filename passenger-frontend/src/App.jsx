import { useEffect, useState } from "react";
import PassengerDashboard from "./components/PassengerDashboard";
import PassengerLogin from "./components/passengerlogin";
import PassengerRegister from "./components/passengerregister";
import { API_URL } from "./api";
import { clearPassengerToken, getPassengerToken } from "./authStorage";
import {
  clearRole,
  isActiveRole,
  subscribeToRoleChanges
} from "../../shared/roleSession.js";
import { RyvoBrand } from "../../shared/RyvoDesignSystem.jsx";
import "./App.css";

function App() {
  const [passenger, setPassenger] = useState(null);
  const [showRegister, setShowRegister] = useState(false);
  const [sessionChecking, setSessionChecking] = useState(true);
  const [sessionError, setSessionError] = useState("");
  const [sessionAttempt, setSessionAttempt] = useState(0);

  useEffect(() => {
    const handleAndroidBack = (event) => {
      if (showRegister) {
        setShowRegister(false);
        event.preventDefault();
      }
    };
    window.addEventListener("ryvo:android-back", handleAndroidBack);
    return () => window.removeEventListener("ryvo:android-back", handleAndroidBack);
  }, [showRegister]);

  useEffect(() => {
    let active = true;
    async function verifySavedSession() {
      let token;
      try {
        token = await getPassengerToken();
        if (!token || !isActiveRole("CUSTOMER")) {
          clearRole("CUSTOMER");
          return;
        }

        const response = await fetch(`${API_URL}/passenger/profile`, {
          headers: { Authorization: `Bearer ${token}` }
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          if ([401, 403, 404].includes(response.status)) {
            await clearPassengerToken();
            clearRole("CUSTOMER");
          }
          throw new Error(data.message || "Could not verify your customer session.");
        }
        const currentToken = await getPassengerToken();
        if (
          active
          && isActiveRole("CUSTOMER")
          && currentToken === token
        ) {
          setPassenger(data.passenger);
          localStorage.setItem("passenger_data", JSON.stringify(data.passenger));
          setSessionError("");
        }
      } catch (error) {
        if (active && isActiveRole("CUSTOMER")) {
          setSessionError(error.message || "Could not verify your customer session.");
        }
      } finally {
        if (active) setSessionChecking(false);
      }
    }

    verifySavedSession();
    return () => { active = false; };
  }, [sessionAttempt]);

  useEffect(() => subscribeToRoleChanges((role) => {
    if (role === "CUSTOMER") return;
    setPassenger(null);
    setShowRegister(false);
    setSessionError("");
    setSessionChecking(false);
  }), []);

  const handleLogin = (passengerData) => {
    setPassenger(passengerData);
    localStorage.setItem("passenger_data", JSON.stringify(passengerData));
    setSessionError("");
  };

  const handleLogout = async () => {
    try {
      await clearPassengerToken();
    } catch (error) {
      setSessionError(error.message || "Could not securely sign out.");
      return;
    }
    clearRole("CUSTOMER");
    setPassenger(null);
    setShowRegister(false);
    setSessionError("");
  };

  const retrySession = async () => {
    try {
      const token = await getPassengerToken();
      if (!token || !isActiveRole("CUSTOMER")) {
        setSessionError("");
        setSessionChecking(false);
        return;
      }
      setSessionError("");
      setSessionChecking(true);
      setSessionAttempt((attempt) => attempt + 1);
    } catch (error) {
      setSessionError(error.message || "Could not read your saved customer session.");
    }
  };

  if (sessionChecking) {
    return (
      <main className="customer-session-state ryvo-portal" role="status">
        <RyvoBrand portalLabel="CUSTOMER PORTAL" compact />
        <p>Verifying your customer session…</p>
      </main>
    );
  }

  if (sessionError) {
    return (
      <main className="customer-session-state ryvo-portal">
        <RyvoBrand portalLabel="CUSTOMER PORTAL" compact />
        <p role="alert">{sessionError}</p>
        <div className="customer-session-actions">
          <button onClick={retrySession}>Retry</button>
          <button onClick={handleLogout}>Sign out</button>
        </div>
      </main>
    );
  }

  return (
    <div className="app">
      {passenger ? (
        <PassengerDashboard passenger={passenger} onLogout={handleLogout} />
      ) : showRegister ? (
        <PassengerRegister onBackToLogin={() => setShowRegister(false)} />
      ) : (
        <PassengerLogin
          onLogin={handleLogin}
          onRegister={() => setShowRegister(true)}
        />
      )}
    </div>
  );
}

export default App;
