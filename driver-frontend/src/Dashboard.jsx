import React, { useEffect, useRef, useState } from "react";
import "./Dashboard.css";
import { fetchDocument, request } from "./api";
import { RyvoBrand, RyvoCard, RyvoIcon } from "../../shared/RyvoDesignSystem.jsx";

function initials(name = "Driver") {
  return name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
}

function formatDate(value) {
  if (!value) return "Time not available";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Time not available"
    : date.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

function formatMoney(value, currency = "INR") {
  const amount = Number(value);
  return Number.isFinite(amount)
    ? new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency,
      minimumFractionDigits: 2
    }).format(amount)
    : "—";
}

function formatDuration(seconds) {
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const remainingMinutes = minutes % 60;
  return remainingMinutes ? `${hours} hr ${remainingMinutes} min` : `${hours} hr`;
}

export default function Dashboard({ driver, application, onLogout }) {
  const [dashboard, setDashboard] = useState(null);
  const [requests, setRequests] = useState([]);
  const [isOnline, setIsOnline] = useState(Boolean(application.is_online));
  const [busy, setBusy] = useState(false);
  const [activeTab, setActiveTab] = useState("Overview");
  const [error, setError] = useState("");
  const [passwords, setPasswords] = useState({
    current_password: "",
    new_password: "",
    confirm_password: ""
  });
  const [passwordMessage, setPasswordMessage] = useState("");
  const [passwordBusy, setPasswordBusy] = useState(false);
  const [rideBusy, setRideBusy] = useState(null);
  const [profilePhoto, setProfilePhoto] = useState("");
  const [wallet, setWallet] = useState(null);
  const [walletLoading, setWalletLoading] = useState(false);
  const [walletError, setWalletError] = useState("");
  const [walletMessage, setWalletMessage] = useState("");
  const [payoutAmount, setPayoutAmount] = useState("");
  const [payoutBusy, setPayoutBusy] = useState(false);
  const [walletReloadKey, setWalletReloadKey] = useState(0);
  const [sharingState, setSharingState] = useState("idle");
  const [sharingError, setSharingError] = useState("");
  const [sharingUpdatedAt, setSharingUpdatedAt] = useState(null);
  const [lastPosition, setLastPosition] = useState(null);
  const [driverRoute, setDriverRoute] = useState(null);
  const [driverRouteError, setDriverRouteError] = useState("");
  const locationWatchRef = useRef(null);
  const locationHeartbeatRef = useRef(null);
  const locationRequestPending = useRef(false);
  const lastLocationSentAt = useRef(0);
  const currentCoordsRef = useRef(null);

  async function loadDashboard() {
    setError("");
    try {
      const [dashboardData, requestData] = await Promise.all([
        request("/driver/dashboard"),
        request("/driver/available-bookings")
      ]);
      setDashboard(dashboardData);
      setRequests(requestData.bookings || []);
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  useEffect(() => {
    loadDashboard();
  }, []);

  const activeBooking = dashboard?.active_booking;

  useEffect(() => {
    stopLocationWatcher();
    locationRequestPending.current = false;
    lastLocationSentAt.current = 0;
    currentCoordsRef.current = null;
    setSharingState("idle");
    setSharingError("");
    setSharingUpdatedAt(null);
    setLastPosition(null);
    setDriverRoute(null);
    setDriverRouteError("");
    return () => {
      stopLocationWatcher();
    };
  }, [activeBooking?.id]);

  useEffect(() => {
    if (!activeBooking || sharingState !== "active") return undefined;
    let active = true;
    const updateRoute = async () => {
      try {
        const route = await request(`/driver/bookings/${activeBooking.id}/route`);
        if (active) {
          setDriverRoute(route);
          setDriverRouteError("");
        }
      } catch (requestError) {
        if (active && requestError.message !== "Waiting for the driver's first location update.") {
          setDriverRouteError(requestError.message);
        }
      }
    };
    updateRoute();
    const intervalId = window.setInterval(updateRoute, 30000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [activeBooking?.id, activeBooking?.status, sharingState]);

  useEffect(() => {
    if (activeTab !== "Wallet") return undefined;
    let active = true;
    setWalletLoading(true);
    setWalletError("");
    request("/driver/wallet")
      .then((data) => {
        if (active) setWallet(data);
      })
      .catch((requestError) => {
        if (active) setWalletError(requestError.message);
      })
      .finally(() => {
        if (active) setWalletLoading(false);
      });
    return () => { active = false; };
  }, [activeTab, walletReloadKey]);

  useEffect(() => {
    let objectUrl;
    const photoPath = application.documents?.profile_photo;
    if (!photoPath) return undefined;

    fetchDocument(photoPath)
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        setProfilePhoto(objectUrl);
      })
      .catch((requestError) => setError(requestError.message));
    return () => {
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [application.documents?.profile_photo]);

  async function toggleAvailability() {
    setBusy(true);
    setError("");
    try {
      const result = await request("/driver/availability", {
        method: "PUT",
        body: JSON.stringify({ is_online: !isOnline })
      });
      setIsOnline(result.is_online);
      if (result.is_online) {
        const requestData = await request("/driver/available-bookings");
        setRequests(requestData.bookings || []);
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRide(rideId, action) {
    setRideBusy(rideId);
    setError("");
    try {
      await request(`/driver/bookings/${rideId}/${action}`, {
        method: "PUT",
        body: JSON.stringify({})
      });
      await loadDashboard();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setRideBusy(null);
    }
  }

  function startLocationSharing() {
    if (!activeBooking) return;
    if (!navigator.geolocation) {
      setSharingError("This browser does not support location sharing.");
      setSharingState("error");
      return;
    }

    stopLocationWatcher();
    lastLocationSentAt.current = 0;
    setSharingError("");
    setSharingState("starting");

    const sendLocation = async (coords) => {
      if (
        locationRequestPending.current
        || Date.now() - lastLocationSentAt.current < 5000
      ) return;
      locationRequestPending.current = true;
      try {
        await request(`/driver/bookings/${activeBooking.id}/location`, {
          method: "POST",
          body: JSON.stringify({
            latitude: coords.latitude,
            longitude: coords.longitude
          })
        });
        setSharingState("active");
        setSharingUpdatedAt(new Date());
        setLastPosition({
          latitude: coords.latitude,
          longitude: coords.longitude
        });
        lastLocationSentAt.current = Date.now();
      } catch (requestError) {
        stopLocationWatcher();
        setSharingError(requestError.message);
        setSharingState("error");
      } finally {
        locationRequestPending.current = false;
      }
    };

    locationWatchRef.current = navigator.geolocation.watchPosition(
      ({ coords }) => {
        currentCoordsRef.current = coords;
        sendLocation(coords);
      },
      (geolocationError) => {
        stopLocationWatcher();
        setSharingError(geolocationError.message || "Location permission is required.");
        setSharingState("error");
      },
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 }
    );
    locationHeartbeatRef.current = window.setInterval(() => {
      if (currentCoordsRef.current) sendLocation(currentCoordsRef.current);
    }, 15000);
  }

  function stopLocationWatcher() {
    if (locationWatchRef.current !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(locationWatchRef.current);
    }
    locationWatchRef.current = null;
    currentCoordsRef.current = null;
    if (locationHeartbeatRef.current !== null) {
      window.clearInterval(locationHeartbeatRef.current);
      locationHeartbeatRef.current = null;
    }
  }

  function stopLocationSharing() {
    stopLocationWatcher();
    setSharingState("idle");
    setSharingError("");
  }

  async function updateActiveRideStatus(status) {
    if (!activeBooking) return;
    setRideBusy(activeBooking.id);
    setError("");
    try {
      await request(`/driver/bookings/${activeBooking.id}/status`, {
        method: "PUT",
        body: JSON.stringify({ status })
      });
      await loadDashboard();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setRideBusy(null);
    }
  }

  async function changePassword(event) {
    event.preventDefault();
    setPasswordMessage("");
    setPasswordBusy(true);
    try {
      const result = await request("/driver/change-password", {
        method: "PUT",
        body: JSON.stringify(passwords)
      });
      setPasswordMessage(result.message || "Password updated.");
      setPasswords({ current_password: "", new_password: "", confirm_password: "" });
    } catch (requestError) {
      setPasswordMessage(requestError.message);
    } finally {
      setPasswordBusy(false);
    }
  }

  async function submitPayoutRequest(event) {
    event.preventDefault();
    setWalletMessage("");
    setWalletError("");
    setPayoutBusy(true);
    try {
      const result = await request("/driver/wallet/payout-requests", {
        method: "POST",
        body: JSON.stringify({ amount: payoutAmount })
      });
      setWalletMessage(result.message);
      setPayoutAmount("");
      const updatedWallet = await request("/driver/wallet");
      setWallet(updatedWallet);
    } catch (requestError) {
      setWalletError(requestError.message);
    } finally {
      setPayoutBusy(false);
    }
  }

  const driverName = dashboard?.driver?.name || driver?.name || "Driver";
  const completed = dashboard?.booking_statistics?.completed_bookings ?? 0;
  const rides = dashboard?.recent_bookings || [];

  return (
    <div className="driver-app ryvo-portal ryvo-driver">
      <aside className="driver-sidebar">
        <div className="sidebar-brand"><RyvoBrand portalLabel="DRIVER PORTAL" /></div>
        <div className="sidebar-label">WORKSPACE</div>
        <nav className="sidebar-nav" aria-label="Driver portal">
          {["Overview", "Rides", "Wallet", "Account"].map((item) => (
            <button key={item} className={activeTab === item ? "active" : ""} onClick={() => setActiveTab(item)}>
              <span className={`nav-icon ${item.toLowerCase()}`}><RyvoIcon name={{ Overview: "dashboard", Rides: "ride", Wallet: "wallet", Account: "profile" }[item]} /></span>{item}
              {item === "Rides" && requests.length > 0 && <span className="nav-count">{requests.length}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-support"><span>?</span><p><b>Need a hand?</b><small>Our support team is here to help.</small></p></div>
          <button className="sidebar-logout" onClick={onLogout}><span>↪</span> Sign out</button>
        </div>
      </aside>

      <main className="driver-main">
        <header className="driver-header">
          <div><p className="breadcrumb">DRIVER PORTAL <span>/</span> {activeTab.toUpperCase()}</p><h1>{activeTab === "Overview" ? "Your dashboard" : activeTab === "Rides" ? "Your rides" : activeTab === "Wallet" ? "Earnings & wallet" : "Your account"}</h1></div>
          <div className="header-account">
            <div className="header-avatar">{profilePhoto ? <img src={profilePhoto} alt={`${driverName} profile`} /> : initials(driverName)}</div>
            <div><b>{driverName}</b><span><i /> Verified driver</span></div>
            <span className="verified-mark">✓</span>
          </div>
        </header>

        {error && <div className="dashboard-error" role="alert"><span>{error}</span><button onClick={loadDashboard}>Retry</button></div>}

        {activeTab === "Overview" && (
          <>
            {activeBooking && (
              <section className="active-ride-card" aria-live="polite">
                <div>
                  <span className="eyebrow">ACTIVE RIDE · #{activeBooking.id}</span>
                  <h2>{activeBooking.status === "accepted" ? "Head to the pickup" : "Trip in progress"}</h2>
                  <p>{activeBooking.status === "accepted" ? activeBooking.pickup_location : activeBooking.drop_location}</p>
                  <span className={`location-sharing-status ${sharingState}`}>
                    {sharingState === "active"
                      ? "Location sharing active"
                      : sharingState === "starting"
                        ? "Waiting for GPS location…"
                        : sharingState === "error"
                          ? "Location sharing needs attention"
                          : "Location sharing is off"}
                    {sharingUpdatedAt && ` · Updated ${sharingUpdatedAt.toLocaleTimeString()}`}
                  </span>
                  {lastPosition && (
                    <span className="location-sharing-status">
                      Current location: {lastPosition.latitude.toFixed(5)}, {lastPosition.longitude.toFixed(5)}
                    </span>
                  )}
                  {driverRoute && (
                    <span className="location-sharing-status">
                      {activeBooking.status === "accepted" ? "To pickup" : "Remaining"}: {(driverRoute.distance_meters / 1000).toFixed(1)} km · ETA {formatDuration(driverRoute.duration_seconds)}
                    </span>
                  )}
                  {driverRouteError && <p className="tracking-error" role="alert">{driverRouteError}</p>}
                  {driverRoute?.target?.latitude != null && driverRoute?.target?.longitude != null && (
                    <a
                      className="driver-navigation-link"
                      href={`https://www.google.com/maps/dir/?api=1&destination=${driverRoute.target.latitude},${driverRoute.target.longitude}&travelmode=driving`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Navigate in Google Maps
                    </a>
                  )}
                  {sharingError && <p className="tracking-error" role="alert">{sharingError}</p>}
                </div>
                <div className="active-ride-actions">
                  {sharingState === "active" || sharingState === "starting"
                    ? <button className="small-primary" onClick={stopLocationSharing}>Stop sharing</button>
                    : <button className="small-primary" onClick={startLocationSharing}>Start location sharing</button>}
                  <button
                    className="ride-status-action"
                    onClick={() => updateActiveRideStatus(activeBooking.status === "accepted" ? "ongoing" : "completed")}
                    disabled={rideBusy === activeBooking.id}
                  >
                    {rideBusy === activeBooking.id
                      ? "Updating…"
                      : activeBooking.status === "accepted"
                        ? "Passenger picked up"
                        : "Complete trip"}
                  </button>
                </div>
              </section>
            )}
            <section className={`availability-card ${isOnline ? "online" : ""}`}>
              <div className="availability-copy"><span className="eyebrow">{isOnline ? "YOU'RE AVAILABLE" : "YOUR STATUS"}</span><h2>{isOnline ? "Ready when you are." : "Take a moment. Go online when ready."}</h2><p>{isOnline ? "You can receive ride requests while you're online." : "Switch online to see real ride requests from RYVO."}</p></div>
              <button className={`availability-toggle ${isOnline ? "on" : ""}`} onClick={toggleAvailability} disabled={busy} aria-pressed={isOnline} aria-label={`Go ${isOnline ? "offline" : "online"}`}><span />{busy ? "Updating…" : isOnline ? "ONLINE" : "GO ONLINE"}</button>
              <div className="availability-decoration">R</div>
            </section>

            <section className="metric-grid">
              <RyvoCard as="article" className="metric-card"><span className="metric-icon earnings"><RyvoIcon name="wallet" /></span><div><small>TODAY'S EARNINGS</small><b>—</b><span className="metric-footnote">Earnings data isn't connected yet</span></div></RyvoCard>
              <RyvoCard as="article" className="metric-card"><span className="metric-icon trips"><RyvoIcon name="ride" /></span><div><small>COMPLETED RIDES</small><b>{dashboard ? completed : "—"}</b><span className="metric-footnote">From your recorded ride history</span></div></RyvoCard>
              <RyvoCard as="article" className="metric-card"><span className="metric-icon requests"><RyvoIcon name="history" /></span><div><small>AVAILABLE REQUESTS</small><b>{dashboard ? requests.length : "—"}</b><span className="metric-footnote">Live requests from RYVO</span></div></RyvoCard>
            </section>

            <div className="section-heading"><div><span className="eyebrow">YOUR NEXT OPPORTUNITY</span><h2>Ride requests</h2></div><button className="inline-link" onClick={() => setActiveTab("Rides")}>View all <span>→</span></button></div>
            <section className="ride-list">
              {!isOnline && <div className="empty-rides"><span className="empty-icon">⌁</span><b>Go online to see ride requests</b><p>Requests will appear here when you're available.</p><button className="small-primary" onClick={toggleAvailability} disabled={busy}>{busy ? "Updating…" : "Go online"}</button></div>}
              {isOnline && requests.length === 0 && <div className="empty-rides"><span className="empty-icon">⌁</span><b>No ride requests right now</b><p>New requests will appear here when they become available.</p></div>}
              {isOnline && requests.slice(0, 3).map((ride) => (
                <article className="ride-row" key={ride.id}>
                  <div className="ride-route"><b>{ride.pickup_location}</b><span>{ride.drop_location}</span></div>
                  <div className="ride-meta"><span>{formatDate(ride.pickup_datetime)} · {ride.passenger_count} {ride.passenger_count === 1 ? "passenger" : "passengers"} · {ride.distance_km} km</span><b>{ride.vehicle_type}</b></div>
                  {ride.driver_share != null && <span className="ride-fare">₹{Number(ride.driver_share).toLocaleString("en-IN")}<small>DRIVER SHARE · AFTER 5% COMMISSION</small></span>}
                  <div className="ride-actions"><button onClick={() => handleRide(ride.id, "accept")} disabled={rideBusy === ride.id}>{rideBusy === ride.id ? "Working…" : "Accept"}</button><button onClick={() => handleRide(ride.id, "reject")} disabled={rideBusy === ride.id}>Skip</button></div>
                </article>
              ))}
            </section>
          </>
        )}

        {activeTab === "Rides" && (
          <section className="account-section">
            <div className="section-heading"><div><span className="eyebrow">YOUR ACTIVITY</span><h2>Recent ride history</h2></div></div>
            {!dashboard && !error && <p className="loading-inline">Loading your rides…</p>}
            {dashboard && rides.length === 0 && <div className="empty-rides"><span className="empty-icon">↗</span><b>No completed rides yet</b><p>Your recorded rides will show here when available.</p></div>}
            {rides.map((ride) => <article className="history-row" key={ride.id}><div className="history-mark">↗</div><div className="history-details"><b>{ride.pickup_location} <span>→</span> {ride.drop_location}</b><small>{formatDate(ride.pickup_datetime)}</small></div><span className={`ride-status ${ride.status}`}>{ride.status}</span></article>)}
          </section>
        )}

        {activeTab === "Wallet" && (
          <section className="account-section wallet-section">
            <div className="wallet-summary">
              <span className="eyebrow">AVAILABLE TO REQUEST</span>
              <b>{walletLoading ? "Loading…" : wallet ? formatMoney(wallet.wallet.available_balance, wallet.currency) : "—"}</b>
              <p>Your balance is based only on Admin-recorded earnings and completed manual payouts.</p>
            </div>
            {walletError && <div className="wallet-error" role="alert">{walletError}<button onClick={() => setWalletReloadKey((value) => value + 1)}>Retry</button></div>}
            {walletMessage && <div className="wallet-success" role="status">{walletMessage}</div>}
            <div className="wallet-metrics">
              <article><small>TOTAL EARNED</small><b>{walletLoading ? "…" : wallet ? formatMoney(wallet.wallet.total_earned, wallet.currency) : "—"}</b></article>
              <article><small>PAID OUT</small><b>{walletLoading ? "…" : wallet ? formatMoney(wallet.wallet.total_paid, wallet.currency) : "—"}</b></article>
              <article><small>RESERVED FOR REQUESTS</small><b>{walletLoading ? "…" : wallet ? formatMoney(wallet.wallet.reserved, wallet.currency) : "—"}</b></article>
            </div>
            <form className="payout-form" onSubmit={submitPayoutRequest}>
              <div><span className="eyebrow">MANUAL PAYOUT</span><h3>Request a withdrawal</h3><p>An Admin reviews each request and records the external transfer reference. Pending requests reduce your available balance.</p></div>
              <label>Amount ({wallet?.currency || "INR"})
                <input type="number" min="0.01" step="0.01" max={wallet?.wallet.available_balance || undefined} value={payoutAmount} onChange={(event) => setPayoutAmount(event.target.value)} required />
              </label>
              <button className="small-primary" disabled={payoutBusy || walletLoading || !wallet || Number(wallet.wallet.available_balance) <= 0}>{payoutBusy ? "Submitting…" : "Request payout"}</button>
            </form>
            <div className="section-heading"><div><span className="eyebrow">PAYOUT REQUESTS</span><h2>Withdrawal status</h2></div></div>
            {walletLoading ? <p className="loading-inline">Loading your wallet…</p> : !wallet?.payout_requests.length ? <div className="empty-rides"><span className="empty-icon">↗</span><b>No payout requests yet</b><p>Your submitted requests will appear here.</p></div> : <div className="wallet-rows">{wallet.payout_requests.map((payout) => <article className="wallet-row" key={payout.id}><span className="wallet-row-icon">↗</span><div><b>Payout request #{payout.id}</b><small>{formatDate(payout.created_at)}{payout.rejection_reason ? ` · ${payout.rejection_reason}` : ""}</small></div><b>{formatMoney(payout.amount, wallet.currency)}</b><span className={`wallet-status ${payout.status.toLowerCase()}`}>{payout.status.replaceAll("_", " ")}</span></article>)}</div>}
            <div className="section-heading"><div><span className="eyebrow">EARNINGS HISTORY</span><h2>Transactions</h2></div></div>
            {walletLoading ? <p className="loading-inline">Loading transactions…</p> : !wallet?.transactions.length ? <div className="empty-rides"><span className="empty-icon">◷</span><b>No wallet transactions yet</b><p>Verified earnings and completed payouts will appear here.</p></div> : <div className="wallet-rows">{wallet.transactions.map((transaction) => <article className="wallet-row" key={transaction.id}><span className={`wallet-row-icon ${transaction.entry_type.toLowerCase()}`}>{transaction.entry_type === "EARNING" ? "+" : "−"}</span><div><b>{transaction.description}</b><small>{transaction.booking_route ? `Ride #${transaction.booking_id} · ${transaction.booking_route} · ` : ""}{formatDate(transaction.created_at)}</small></div><b className={transaction.entry_type === "EARNING" ? "wallet-credit" : "wallet-debit"}>{transaction.entry_type === "EARNING" ? "+" : "−"}{formatMoney(transaction.amount, wallet.currency)}</b></article>)}</div>}
            <div className="wallet-policy"><b>Payment processing status</b><p>UPI gateway processing, tax, commission, and incentives are not configured. This wallet shows only amounts recorded by an Admin after manual verification; booking estimates are never counted as earnings.</p></div>
          </section>
        )}

        {activeTab === "Account" && (
          <section className="account-section">
            <div className="section-heading"><div><span className="eyebrow">DRIVER PROFILE</span><h2>Account details</h2></div></div>
            <div className="account-card">
              <div className="account-avatar">{profilePhoto ? <img src={profilePhoto} alt={`${driverName} profile`} /> : initials(driverName)}</div>
              <div className="account-info"><h3>{driverName}</h3><span><i /> Verification approved</span></div>
              <span className="account-type">{application.vehicle_category}</span>
              <div className="account-detail"><small>MOBILE NUMBER</small><b>{driver?.phone || "—"}</b></div>
              <div className="account-detail"><small>VEHICLE REGISTRATION</small><b>{application.vehicle_registration_number}</b></div>
            </div>
            <div className="support-card"><span>?</span><div><b>Help and support</b><p>For help with your account or a ride, contact RYVO Driver Support through your local support channel.</p></div></div>
            <form className="password-form" onSubmit={changePassword}>
              <div><span className="eyebrow">ACCOUNT SECURITY</span><h3>Change password</h3></div>
              <label>Current password<input type="password" autoComplete="current-password" value={passwords.current_password} onChange={(event) => setPasswords({ ...passwords, current_password: event.target.value })} required /></label>
              <label>New password<input type="password" autoComplete="new-password" value={passwords.new_password} onChange={(event) => setPasswords({ ...passwords, new_password: event.target.value })} minLength={8} required /></label>
              <label>Confirm new password<input type="password" autoComplete="new-password" value={passwords.confirm_password} onChange={(event) => setPasswords({ ...passwords, confirm_password: event.target.value })} minLength={8} required /></label>
              {passwordMessage && <p className="password-message">{passwordMessage}</p>}
              <button className="small-primary" disabled={passwordBusy}>{passwordBusy ? "Saving…" : "Update password"}</button>
            </form>
          </section>
        )}

        <footer className="dashboard-footer"><span>© RYVO DRIVER PORTAL</span><span>RIDE YOUR WAY.</span></footer>
      </main>
    </div>
  );
}
