import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  clearAdminSession,
  fetchPrivateDocument,
  getAdmin,
  getToken,
  request,
  saveAdminSession
} from "./api";
import {
  isActiveRole,
  subscribeToRoleChanges
} from "../../shared/roleSession.js";

const PRIVATE_ADMIN_PATH = "/admin/login";
const LEGACY_PRIVATE_ADMIN_PATH = "/secure-admin-login";
const ADMIN_DASHBOARD_PATH = "/admin";

const NAV_ITEMS = [
  { id: "overview", label: "Overview", icon: "⌂" },
  { id: "verification", label: "Driver verification", icon: "✓" },
  { id: "customers", label: "Customers", icon: "♙" },
  { id: "complaints", label: "Customer complaints", icon: "!" },
  { id: "rides", label: "Ride management", icon: "↗" },
  { id: "pricing", label: "Fare & pricing", icon: "₹" },
  { id: "payments", label: "Payments", icon: "₹" },
  { id: "controls", label: "Platform controls", icon: "⚙" }
];

const PAGE_TITLES = {
  overview: "Overview",
  verification: "Driver verification",
  customers: "Customer management",
  complaints: "Customer complaints",
  rides: "Ride management",
  pricing: "Fare & pricing",
  payments: "Payments & revenue",
  controls: "Platform controls"
};

function Logo({ small = false }) {
  return (
    <div className={`admin-logo ${small ? "small" : ""}`}>
      <img className="admin-logo-mark" src="/ryvo-logo.jpeg" alt="" aria-hidden="true" />
      <span>RYVO<small>ADMIN CONSOLE</small></span>
    </div>
  );
}

function Login({ onLogin, notice }) {
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const loginId = identifier.trim();
      const credentials = loginId.includes("@")
        ? { email: loginId }
        : { phone: loginId };
      const data = await request("/admin/login", {
        method: "POST",
        body: JSON.stringify({ ...credentials, password })
      });
      if (data.admin?.role !== "admin") {
        throw new Error("This account does not have Admin access.");
      }
      saveAdminSession(data, remember);
      onLogin(data.admin);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="admin-login">
      <section className="login-brand-panel">
        <Logo />
        <div className="login-brand-copy">
          <span className="overline"><i /> LHB OPERATIONS</span>
          <h1>One clear view<br />of every journey.</h1>
          <p>Manage driver verification, customers, and rides from one secure workspace.</p>
        </div>
        <div className="login-brand-foot">LHB ADMINISTRATION <span>·</span> SECURE ACCESS</div>
      </section>
      <section className="login-form-panel">
        <div className="login-form-box">
          <div className="mobile-logo"><Logo small /></div>
          <span className="overline">ADMINISTRATOR SIGN IN</span>
          <h2>Welcome back</h2>
          <p className="muted">Use your authorized LHB administrator account.</p>
          {notice && <div className="notice warning" role="status">{notice}</div>}
          <form onSubmit={submit}>
            <label>Email or mobile number
              <input value={identifier} onChange={(event) => setIdentifier(event.target.value)} autoComplete="username" required placeholder="admin@lhb.com or mobile number" />
            </label>
            <label>Password
              <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required placeholder="Enter your password" />
            </label>
            <label className="remember-check"><input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)} /> Keep me signed in on this device</label>
            {error && <div className="notice error" role="alert">{error}</div>}
            <button className="button primary wide" disabled={busy}>{busy ? "Signing in…" : "Sign in securely"} <span>→</span></button>
          </form>
          <div className="login-security"><span>◇</span><p>Restricted to authorized administrators.<br />Admin accounts are provisioned by your LHB system administrator.</p></div>
        </div>
      </section>
    </main>
  );
}

function MetricCard({ label, value, note, icon, tone = "" }) {
  return (
    <article className="metric-card">
      <span className={`metric-icon ${tone}`}>{icon}</span>
      <div><small>{label}</small><b>{value ?? "—"}</b>{note && <span className="metric-note">{note}</span>}</div>
    </article>
  );
}

function Overview({ onNavigate }) {
  const [data, setData] = useState(null);
  const [pendingDrivers, setPendingDrivers] = useState([]);
  const [revenue, setRevenue] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.allSettled([
      request("/admin/dashboard"),
      request("/admin/driver-applications?status=PENDING"),
      request("/admin/reports/revenue")
    ]).then(([dashboardResult, driversResult, revenueResult]) => {
      if (!active) return;
      const failures = [];
      if (dashboardResult.status === "fulfilled") {
        setData(dashboardResult.value);
      } else {
        failures.push(dashboardResult.reason.message);
      }
      if (driversResult.status === "fulfilled") {
        setPendingDrivers(driversResult.value.applications || []);
      } else {
        failures.push(driversResult.reason.message);
      }
      if (revenueResult.status === "fulfilled") {
        setRevenue(revenueResult.value);
      } else {
        failures.push(revenueResult.reason.message);
      }
      if (failures.length) setError(failures.join(" "));
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, []);

  const platform = data?.platform_statistics || {};
  const bookings = data?.booking_statistics || {};
  const applications = data?.driver_application_statistics || {};
  const complaints = data?.complaint_statistics || {};

  return (
    <div className="page-stack">
      <div className="welcome-strip">
        <div><span className="overline light">OPERATIONS SNAPSHOT</span><h2>Good day. Here’s the latest.</h2><p>Live totals from the LHB booking and verification systems.</p></div>
        <span className="welcome-mark">L</span>
      </div>
      {error && <div className="notice error" role="alert">{error} <button className="inline-button" onClick={() => window.location.reload()}>Retry</button></div>}
      <section className="metric-grid">
        <MetricCard label="TOTAL CUSTOMERS" value={loading ? "…" : platform.total_passengers} note="Customer accounts" icon="♙" tone="blue" />
        <MetricCard label="TOTAL DRIVERS" value={loading ? "…" : platform.total_drivers} note="Driver accounts" icon="♧" tone="lime" />
        <MetricCard label="PENDING APPLICATIONS" value={loading ? "…" : applications.pending_applications} note="Awaiting review" icon="◷" tone="amber" />
        <MetricCard label="APPROVED DRIVERS" value={loading ? "…" : applications.approved_applications} note="Applications approved" icon="✓" tone="lime" />
        <MetricCard label="REJECTED DRIVERS" value={loading ? "…" : applications.rejected_applications} note="Applications rejected" icon="×" tone="violet" />
        <MetricCard label="TOTAL BOOKINGS" value={loading ? "…" : platform.total_bookings} note="All booking records" icon="↗" tone="blue" />
        <MetricCard label="ACTIVE RIDES" value={loading ? "…" : bookings.active_bookings} note="Accepted and ongoing" icon="●" tone="amber" />
        <MetricCard label="COMPLETED RIDES" value={loading ? "…" : bookings.completed_bookings} note="Completed bookings" icon="✓" tone="lime" />
        <MetricCard label="CANCELLED RIDES" value={loading ? "…" : bookings.cancelled_bookings} note="Cancelled bookings" icon="×" tone="violet" />
        <MetricCard label="OPEN COMPLAINTS" value={loading ? "…" : complaints.open_complaints} note={`${complaints.total_complaints ?? 0} total support requests`} icon="!" tone="amber" />
      </section>
      <div className="overview-columns">
        <section className="content-card">
          <div className="section-title"><div><span className="overline">ACTION REQUIRED</span><h3>Driver applications</h3></div><button className="text-action" onClick={() => onNavigate("verification")}>View queue <span>→</span></button></div>
          {pendingDrivers.length === 0 ? <EmptyState title="No pending driver applications" detail="New applications will appear here when submitted." /> : pendingDrivers.slice(0, 5).map((item) => <div className="compact-row" key={item.driver_id}><div className="row-avatar">{(item.full_name || "D").charAt(0).toUpperCase()}</div><div className="row-main"><b>{item.full_name}</b><span>{item.vehicle_category || "Vehicle not selected"} · {item.phone}</span></div><StatusPill value={item.status} /><button className="row-arrow" onClick={() => onNavigate("verification")}>→</button></div>)}
        </section>
        <section className="content-card">
          <div className="section-title"><div><span className="overline">TODAY’S OPERATIONS</span><h3>Ride activity</h3></div><button className="text-action" onClick={() => onNavigate("rides")}>Manage rides <span>→</span></button></div>
          <div className="activity-stats"><div><span>Pending requests</span><b>{loading ? "…" : bookings.pending_bookings}</b></div><div><span>Accepted / ongoing</span><b>{bookings.active_bookings ?? ((bookings.accepted_bookings ?? 0) + (bookings.ongoing_bookings ?? 0))}</b></div></div>
          <div className="revenue-preview"><div><span className="overline">COMPLETED ESTIMATED FARES</span><b>{revenue ? `₹${Number(revenue.total_revenue).toLocaleString("en-IN")}` : "—"}</b><small>{revenue ? `${revenue.completed_bookings} completed rides · estimate only` : "Revenue summary unavailable"}</small></div><span className="revenue-symbol">₹</span></div>
        </section>
      </div>
      <section className="financial-integrations">
        <article className="content-card"><span className="overline">PAYMENT TRANSACTIONS</span><b>Not configured</b><p>No payment provider or transaction ledger is connected to this backend.</p></article>
        <article className="content-card"><span className="overline">COMMISSION REPORTS</span><b>Not configured</b><p>Commission records cannot be calculated from estimated booking fares.</p></article>
        <article className="content-card"><span className="overline">CUSTOMER SUPPORT</span><b>{loading ? "…" : complaints.total_complaints ?? 0} requests</b><p>{loading ? "Loading" : `${complaints.open_complaints ?? 0} open · ${complaints.in_review_complaints ?? 0} in review`}</p><button className="text-action" onClick={() => onNavigate("complaints")}>Review complaints →</button></article>
      </section>
      <p className="disclaimer">Financial totals shown here are estimated ride fares from completed bookings, not verified payments or driver payouts.</p>
    </div>
  );
}

function StatusPill({ value }) {
  const text = (value || "unknown").replaceAll("_", " ").toLowerCase();
  return <span className={`status-pill ${text.replaceAll(" ", "-")}`}>{text}</span>;
}

function EmptyState({ title, detail }) {
  return <div className="empty-state"><span>⌁</span><b>{title}</b><p>{detail}</p></div>;
}

function UnavailableRoute() {
  return <main className="private-route-unavailable"><h1>Page unavailable</h1></main>;
}

const DOCUMENT_TITLES = {
  profile_photo: "Profile photograph",
  license_front: "Driving licence · front",
  license_back: "Driving licence · back",
  identity_document: "Identity proof"
};

function DriverVerification() {
  const [filter, setFilter] = useState("PENDING");
  const [rows, setRows] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [documents, setDocuments] = useState({});
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  async function loadRows() {
    setLoading(true);
    setError("");
    try {
      const result = await request(`/admin/driver-applications?status=${encodeURIComponent(filter)}`);
      setRows(result.applications || []);
      setSelectedId((current) => result.applications?.some((item) => item.driver_id === current)
        ? current : result.applications?.[0]?.driver_id || null);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { loadRows(); }, [filter]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let active = true;
    request(`/admin/driver-applications/${selectedId}`)
      .then((result) => { if (active) setDetail(result); })
      .catch((requestError) => { if (active) setError(requestError.message); });
    return () => { active = false; };
  }, [selectedId, rows]);

  useEffect(() => {
    let active = true;
    const createdUrls = [];
    const files = detail?.application?.documents || {};
    const entries = Object.entries(files);
    if (!entries.length) {
      setDocuments({});
      return undefined;
    }
    Promise.all(entries.map(async ([name, path]) => {
      const blob = await fetchPrivateDocument(path);
      const url = URL.createObjectURL(blob);
      createdUrls.push(url);
      return [name, { url, type: blob.type }];
    })).then((items) => {
      if (active) setDocuments(Object.fromEntries(items));
    }).catch((requestError) => {
      if (active) setError(requestError.message);
    });
    return () => {
      active = false;
      createdUrls.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [detail?.application?.documents]);

  async function review(status) {
    setBusy(true);
    setError("");
    try {
      await request(`/admin/driver-applications/${selectedId}/review`, {
        method: "PUT",
        body: JSON.stringify({ status, reason: reason.trim() })
      });
      setReason("");
      await loadRows();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  const application = detail?.application;
  const canReview = application && ["PENDING", "UNDER_REVIEW"].includes(application.status);

  return (
    <div className="page-stack">
      <div className="page-intro"><div><span className="overline">DRIVER OPERATIONS</span><h2>Verification queue</h2><p>Review submitted information and documents before enabling a driver account.</p></div><button className="button outline" onClick={loadRows}>↻ Refresh</button></div>
      <div className="filter-tabs">
        {["PENDING", "UNDER_REVIEW", "APPROVED", "REJECTED", "RESUBMISSION_REQUIRED", "NOT_SUBMITTED"].map((item) => <button key={item} className={filter === item ? "selected" : ""} onClick={() => setFilter(item)}>{item.replaceAll("_", " ")}</button>)}
      </div>
      {error && <div className="notice error" role="alert">{error}</div>}
      <div className="verification-layout">
        <section className="content-card application-list">
          <div className="list-heading"><b>{rows.length} driver{rows.length === 1 ? "" : "s"}</b><span>{filter.replaceAll("_", " ").toLowerCase()}</span></div>
          {loading ? <p className="loading-copy">Loading applications…</p> : rows.length === 0 ? <EmptyState title="No drivers in this view" detail="Choose another status filter or refresh the queue." /> : rows.map((row) => <button key={row.driver_id} className={`application-list-item ${selectedId === row.driver_id ? "active" : ""}`} onClick={() => setSelectedId(row.driver_id)}><span className="row-avatar">{(row.full_name || "D").charAt(0).toUpperCase()}</span><span className="row-main"><b>{row.full_name}</b><small>{row.vehicle_category || "Application not submitted"}</small><small>{row.phone}</small></span><StatusPill value={row.status} /></button>)}
        </section>
        <section className="content-card application-detail">
          {!application ? <EmptyState title="Select a driver" detail="Choose a name from the queue to view their details." /> : <>
            <div className="detail-heading"><div><span className="overline">DRIVER APPLICATION · #{application.driver_id}</span><h3>{application.full_name}</h3><span className="detail-contact">{application.phone} <i>·</i> {application.email}</span></div><StatusPill value={application.status} /></div>
            <div className="detail-facts"><div><small>VEHICLE</small><b>{application.vehicle_category || "—"}</b></div><div><small>REGISTRATION</small><b>{application.vehicle_registration_number || "—"}</b></div><div><small>LICENCE</small><b>{application.license_number_masked || "—"}</b></div><div><small>IDENTITY PROOF</small><b>{application.identity_proof_type || "—"}</b></div></div>
            {application.rejection_reason && <div className="reviewer-note"><b>Previous reviewer note</b><p>{application.rejection_reason}</p></div>}
            <div className="document-heading"><div><span className="overline">PRIVATE DOCUMENTS</span><h4>Submitted files</h4></div><span>Protected access</span></div>
            <div className="admin-document-grid">{Object.entries(DOCUMENT_TITLES).map(([name, title]) => {
              const file = documents[name];
              return <article className="admin-document" key={name}><div className="admin-document-title"><b>{title}</b><span>{file?.type === "application/pdf" ? "PDF" : file ? "IMAGE" : "—"}</span></div>{file?.type?.startsWith("image/") ? <img src={file.url} alt={title} /> : file?.type === "application/pdf" ? <iframe title={title} src={file.url} /> : <div className="document-placeholder">Document not submitted</div>}{file?.type === "application/pdf" && <a href={file.url} target="_blank" rel="noreferrer">Open PDF ↗</a>}</article>;
            })}</div>
            {application.status === "NOT_SUBMITTED" ? <p className="muted small-copy">This driver has an account but has not started an application.</p> : canReview && <div className="review-actions"><label>Rejection / resubmission reason<textarea value={reason} onChange={(event) => setReason(event.target.value)} rows="2" maxLength="2000" placeholder="Required before rejecting; give the driver clear correction steps." /></label><div className="action-buttons"><button className="button outline" onClick={() => review("UNDER_REVIEW")} disabled={busy}>Mark under review</button><button className="button danger" onClick={() => review("REJECTED")} disabled={busy || !reason.trim()}>Reject with reason</button><button className="button primary" onClick={() => review("APPROVED")} disabled={busy}>Approve driver</button></div></div>}
            {detail.review_history?.length > 0 && <div className="review-history"><b>Review history</b>{detail.review_history.map((item, index) => <div key={`${item.created_at}-${index}`}><StatusPill value={item.action} /><span>Admin #{item.admin_id} · {item.created_at ? new Date(item.created_at).toLocaleString() : "Date unavailable"}</span>{item.reason && <small>{item.reason}</small>}</div>)}</div>}
          </>}
        </section>
      </div>
    </div>
  );
}

function Customers() {
  const [customers, setCustomers] = useState([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const result = await request("/admin/passengers");
      setCustomers(result.passengers || []);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => { load(); }, []);

  async function toggle(customer) {
    setBusyId(customer.id);
    setError("");
    try {
      await request(`/admin/passengers/${customer.id}/${customer.is_active ? "deactivate" : "activate"}`, { method: "PUT", body: JSON.stringify({}) });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }

  const filtered = useMemo(() => customers.filter((customer) => `${customer.name} ${customer.email} ${customer.phone}`.toLowerCase().includes(query.toLowerCase())), [customers, query]);
  return (
    <div className="page-stack">
      <div className="page-intro"><div><span className="overline">CUSTOMER OPERATIONS</span><h2>Customer accounts</h2><p>Review customer records and manage account access.</p></div><button className="button outline" onClick={load}>↻ Refresh</button></div>
      <div className="content-card table-card">
        <div className="table-toolbar"><b>{filtered.length} customer{filtered.length === 1 ? "" : "s"}</b><input className="search-input" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search name, email or phone" /></div>
        {error && <div className="notice error">{error}</div>}
        {loading ? <p className="loading-copy">Loading customer accounts…</p> : filtered.length === 0 ? <EmptyState title="No customers found" detail={query ? "Try a different search." : "Customer accounts will appear here."} /> : <div className="table-scroll"><table><thead><tr><th>CUSTOMER</th><th>EMAIL</th><th>PHONE</th><th>JOINED</th><th>ACCESS</th><th></th></tr></thead><tbody>{filtered.map((customer) => <tr key={customer.id}><td><b>{customer.name}</b><small>Customer #{customer.id}</small></td><td>{customer.email}</td><td>{customer.phone}</td><td>{customer.created_at ? new Date(customer.created_at).toLocaleDateString() : "—"}</td><td><StatusPill value={customer.is_active ? "ACTIVE" : "INACTIVE"} /></td><td><button className={`table-action ${customer.is_active ? "danger-text" : ""}`} onClick={() => toggle(customer)} disabled={busyId === customer.id}>{busyId === customer.id ? "Saving…" : customer.is_active ? "Deactivate" : "Activate"}</button></td></tr>)}</tbody></table></div>}
      </div>
    </div>
  );
}

function Complaints() {
  const [complaints, setComplaints] = useState([]);
  const [total, setTotal] = useState(0);
  const [filter, setFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const [resolutionNotes, setResolutionNotes] = useState({});
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);
  const [loading, setLoading] = useState(true);
  const pageSize = 50;

  async function load() {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({
        limit: String(pageSize),
        offset: String(offset)
      });
      if (filter) params.set("status", filter);
      const suffix = `?${params.toString()}`;
      const result = await request(`/admin/complaints${suffix}`);
      setComplaints(result.complaints || []);
      setTotal(result.total || 0);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, [filter, offset]);

  async function updateStatus(complaint, status) {
    setBusyId(complaint.id);
    setError("");
    try {
      await request(`/admin/complaints/${complaint.id}/status`, {
        method: "PUT",
        body: JSON.stringify({
          status,
          resolution: resolutionNotes[complaint.id] ?? complaint.resolution ?? ""
        })
      });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="page-stack">
      <div className="page-intro"><div><span className="overline">CUSTOMER SUPPORT</span><h2>Customer complaints</h2><p>Review and update support requests submitted by customers.</p></div><button className="button outline" onClick={load}>↻ Refresh</button></div>
      <div className="table-toolbar complaint-toolbar"><b>{total} request{total === 1 ? "" : "s"}</b><select className="filter-select" value={filter} onChange={(event) => { setOffset(0); setFilter(event.target.value); }}><option value="">All statuses</option>{["OPEN", "IN_REVIEW", "RESOLVED", "CLOSED"].map((status) => <option key={status} value={status}>{status.replaceAll("_", " ")}</option>)}</select></div>
      {error && <div className="notice error" role="alert">{error}</div>}
      {loading ? <p className="loading-copy">Loading customer requests…</p> : complaints.length === 0
        ? <EmptyState title="No customer complaints" detail="Submitted customer support requests will appear here." />
        : <div className="complaint-list">{complaints.map((complaint) => (
          <article className="content-card complaint-card" key={complaint.id}>
            <div className="complaint-card-header"><div><span className="overline">REQUEST #{complaint.id}{complaint.booking_id ? ` · BOOKING #${complaint.booking_id}` : ""}</span><h3>{complaint.subject}</h3></div><StatusPill value={complaint.status} /></div>
            <p className="complaint-message">{complaint.message}</p>
            <div className="complaint-customer"><b>{complaint.customer?.name || "Customer"}</b><span>{complaint.customer?.email || "—"} · {complaint.customer?.phone || "—"}</span><small>Received {complaint.created_at ? new Date(complaint.created_at).toLocaleString() : "date unavailable"}</small></div>
            <label className="resolution-label">Resolution note (optional)<textarea value={resolutionNotes[complaint.id] ?? complaint.resolution ?? ""} onChange={(event) => setResolutionNotes((current) => ({ ...current, [complaint.id]: event.target.value }))} maxLength="4000" rows="2" /></label>
            <div className="complaint-actions"><select className="status-select" value={complaint.status} onChange={(event) => updateStatus(complaint, event.target.value)} disabled={busyId === complaint.id}>{["OPEN", "IN_REVIEW", "RESOLVED", "CLOSED"].map((status) => <option key={status} value={status}>{status.replaceAll("_", " ")}</option>)}</select>{busyId === complaint.id && <span className="loading-copy">Saving…</span>}</div>
            {complaint.reviewed_by_admin_id && <small className="reviewed-note">Last updated by Admin #{complaint.reviewed_by_admin_id}</small>}
          </article>
        ))}</div>}
      {total > pageSize && <div className="complaint-pagination"><span>Showing {offset + 1}–{Math.min(offset + complaints.length, total)} of {total}</span><div><button className="button outline" disabled={loading || offset === 0} onClick={() => setOffset((value) => Math.max(0, value - pageSize))}>Previous</button><button className="button outline" disabled={loading || offset + pageSize >= total} onClick={() => setOffset((value) => value + pageSize)}>Next</button></div></div>}
    </div>
  );
}

function Rides() {
  const [rides, setRides] = useState([]);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const result = await request(`/admin/bookings${filter ? `?status=${filter}` : ""}`);
      setRides(result.bookings || []);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => { load(); }, [filter]);

  async function updateStatus(rideId, status) {
    setBusyId(rideId);
    setError("");
    try {
      await request(`/admin/bookings/${rideId}/status`, { method: "PUT", body: JSON.stringify({ status }) });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="page-stack">
      <div className="page-intro"><div><span className="overline">RIDE OPERATIONS</span><h2>All rides</h2><p>Monitor ride requests and update operational ride status.</p></div><button className="button outline" onClick={load}>↻ Refresh</button></div>
      <div className="content-card table-card">
        <div className="table-toolbar"><b>{rides.length} ride{rides.length === 1 ? "" : "s"}</b><select className="filter-select" value={filter} onChange={(event) => setFilter(event.target.value)}><option value="">All statuses</option>{["pending", "accepted", "ongoing", "completed", "cancelled"].map((status) => <option key={status} value={status}>{status}</option>)}</select></div>
        {error && <div className="notice error">{error}</div>}
        {loading ? <p className="loading-copy">Loading rides…</p> : rides.length === 0 ? <EmptyState title="No rides in this view" detail="Rides will appear once customers create bookings." /> : <div className="table-scroll"><table><thead><tr><th>RIDE</th><th>ROUTE</th><th>CUSTOMER</th><th>DRIVER</th><th>EST. FARE</th><th>STATUS</th></tr></thead><tbody>{rides.map((ride) => <tr key={ride.id}><td><b>#{ride.id}</b><small>{ride.pickup_datetime ? new Date(ride.pickup_datetime).toLocaleString() : "Date unavailable"}</small></td><td><b>{ride.pickup_location}</b><small>to {ride.drop_location}</small></td><td>{ride.passenger_name}<small>{ride.passenger_phone}</small></td><td>{ride.driver_id ? `Driver #${ride.driver_id}` : "Unassigned"}</td><td>{ride.estimated_fare == null ? "—" : `₹${Number(ride.estimated_fare).toLocaleString("en-IN")}`}</td><td><select className="status-select" value={ride.status} disabled={busyId === ride.id} onChange={(event) => updateStatus(ride.id, event.target.value)}>{["pending", "accepted", "ongoing", "completed", "cancelled"].map((status) => <option key={status} value={status}>{status}</option>)}</select></td></tr>)}</tbody></table></div>}
      </div>
      <p className="disclaimer">Fare values are booking estimates, not confirmed charges or settlement records.</p>
    </div>
  );
}

function Payments() {
  const [revenue, setRevenue] = useState(null);
  const [wallet, setWallet] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [earningForm, setEarningForm] = useState({
    booking_id: "",
    amount: "",
    description: ""
  });
  const [transferReferences, setTransferReferences] = useState({});
  const [rejectionReasons, setRejectionReasons] = useState({});
  const [busyAction, setBusyAction] = useState("");
  const [success, setSuccess] = useState("");

  async function load() {
    setError("");
    setLoading(true);
    const [revenueResult, walletResult] = await Promise.allSettled([
      request("/admin/reports/revenue"),
      request("/admin/wallet")
    ]);
    const failures = [];
    if (revenueResult.status === "fulfilled") {
      setRevenue(revenueResult.value);
    } else {
      failures.push(revenueResult.reason.message);
    }
    if (walletResult.status === "fulfilled") {
      setWallet(walletResult.value);
    } else {
      failures.push(walletResult.reason.message);
    }
    setError(failures.join(" "));
    setLoading(false);
  }
  useEffect(() => { load(); }, []);

  async function recordEarning(event) {
    event.preventDefault();
    setError("");
    setSuccess("");
    setBusyAction("earning");
    try {
      const result = await request("/admin/wallet/earnings", {
        method: "POST",
        body: JSON.stringify(earningForm)
      });
      setSuccess(result.message);
      setEarningForm({ booking_id: "", amount: "", description: "" });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyAction("");
    }
  }

  async function reviewPayout(payout, status) {
    setError("");
    setSuccess("");
    setBusyAction(`payout-${payout.id}`);
    try {
      const result = await request(
        `/admin/wallet/payout-requests/${payout.id}`,
        {
          method: "PUT",
          body: JSON.stringify({
            status,
            transfer_reference: transferReferences[payout.id] || "",
            rejection_reason: rejectionReasons[payout.id] || ""
          })
        }
      );
      setSuccess(result.message);
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyAction("");
    }
  }

  const currency = wallet?.currency || "INR";
  const money = (value) => `₹${Number(value || 0).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  })}`;
  const pendingRequests = wallet?.payout_requests?.filter(
    (item) => item.status === "PENDING"
  ) || [];

  return (
    <div className="page-stack">
      <div className="page-intro"><div><span className="overline">FINANCIAL OPERATIONS</span><h2>Payments & revenue</h2><p>Review manually verified driver earnings and approve recorded payouts.</p></div><button className="button outline" onClick={load} disabled={loading}>↻ Refresh</button></div>
      {error && <div className="notice error">{error}</div>}
      {success && <div className="notice success" role="status">{success}</div>}
      <div className="content-card finance-card"><span className="finance-icon">₹</span><div><span className="overline">COMPLETED ESTIMATED FARES</span><h3>{loading ? "Loading…" : revenue ? `₹${Number(revenue.total_revenue).toLocaleString("en-IN")}` : "—"}</h3><p>{revenue ? `${revenue.completed_bookings} completed booking${revenue.completed_bookings === 1 ? "" : "s"} · ${revenue.currency || "INR"}` : "Revenue data is currently unavailable."}</p></div></div>
      <p className="disclaimer">Completed booking fares are estimates and are not represented as received payments or driver earnings.</p>
      <section className="metric-grid wallet-admin-metrics">
        <MetricCard label="DRIVER EARNINGS RECORDED" value={loading ? "…" : wallet ? money(wallet.summary.total_earnings_recorded) : "—"} note="Admin-verified actuals" icon="₹" tone="lime" />
        <MetricCard label="PAYOUTS RECORDED" value={loading ? "…" : wallet ? money(wallet.summary.total_payouts_recorded) : "—"} note="Manual transfer references" icon="↗" tone="blue" />
        <MetricCard label="PENDING PAYOUT REQUESTS" value={loading ? "…" : wallet ? wallet.summary.pending_payout_count : "—"} note={wallet ? money(wallet.summary.pending_payout_amount) + " reserved" : "Awaiting review"} icon="◷" tone="amber" />
      </section>
      <div className="financial-integrations">
        <article className="notice warning"><b>UPI and customer payment gateway are not connected.</b><span>Record earnings only after verifying an actual off-platform settlement. Estimated fares are not payments.</span></article>
        <article className="notice warning"><b>Tax, commission, and incentives are not calculated.</b><span>These remain disabled until a provider and verified business rules are configured.</span></article>
      </div>
      <section className="content-card integration-card">
        <span className="overline">MANUAL SETTLEMENT ENTRY</span>
        <h3>Record verified driver earnings</h3>
        <p>Enter the actual driver earning confirmed by your external settlement process. No booking estimate, tax, or commission is applied. Each completed ride can be recorded once.</p>
        <form className="wallet-admin-form" onSubmit={recordEarning}>
          <label>Completed ride
            <select value={earningForm.booking_id} onChange={(event) => setEarningForm({ ...earningForm, booking_id: event.target.value })} required>
              <option value="">Select a completed ride</option>
              {(wallet?.eligible_bookings || []).map((booking) => <option key={booking.id} value={booking.id}>Ride #{booking.id} · {booking.driver.name} · {booking.pickup_location} → {booking.drop_location}</option>)}
            </select>
          </label>
          <label>Confirmed driver earning ({currency})
            <input type="number" min="0.01" step="0.01" value={earningForm.amount} onChange={(event) => setEarningForm({ ...earningForm, amount: event.target.value })} required />
          </label>
          <label>Settlement note
            <input maxLength="240" value={earningForm.description} onChange={(event) => setEarningForm({ ...earningForm, description: event.target.value })} placeholder="How was the amount verified?" required />
          </label>
          <button className="button primary" disabled={busyAction === "earning" || !earningForm.booking_id}>{busyAction === "earning" ? "Saving…" : "Record verified earning"}</button>
        </form>
        {wallet && wallet.eligible_bookings.length === 0 && <p className="disclaimer">No unrecorded completed rides with approved drivers are available for settlement entry.</p>}
      </section>
      <section className="content-card integration-card">
        <span className="overline">DRIVER WITHDRAWALS</span>
        <h3>Review payout requests</h3>
        <p>Mark a request paid only after transferring the funds through your existing secure process. A transfer reference is required; bank or UPI details are not collected here.</p>
        {loading ? <p className="loading-copy">Loading payout requests…</p> : pendingRequests.length === 0 ? <EmptyState title="No pending payout requests" detail="New driver requests will appear here." /> : <div className="payout-review-list">{pendingRequests.map((payout) => <article className="payout-review-card" key={payout.id}>
          <div className="payout-review-heading"><div><b>{payout.driver.name}</b><small>Driver #{payout.driver.id} · {payout.driver.phone} · Request #{payout.id}</small></div><strong>{money(payout.amount)}</strong></div>
          <div className="payout-review-fields">
            <label>Manual transfer reference<input value={transferReferences[payout.id] || ""} onChange={(event) => setTransferReferences({ ...transferReferences, [payout.id]: event.target.value })} maxLength="120" placeholder="Required to mark paid" /></label>
            <label>Reason if rejecting<input value={rejectionReasons[payout.id] || ""} onChange={(event) => setRejectionReasons({ ...rejectionReasons, [payout.id]: event.target.value })} maxLength="500" placeholder="Required to reject" /></label>
          </div>
          <div className="payout-review-actions"><button className="button outline" onClick={() => reviewPayout(payout, "REJECTED")} disabled={busyAction === `payout-${payout.id}`}>Reject</button><button className="button primary" onClick={() => reviewPayout(payout, "PAID")} disabled={busyAction === `payout-${payout.id}`}>Confirm transferred</button></div>
        </article>)}</div>}
      </section>
      <section className="content-card integration-card">
        <span className="overline">LEDGER</span><h3>Recent actual transactions</h3>
        {loading ? <p className="loading-copy">Loading ledger…</p> : !wallet?.transactions.length ? <EmptyState title="No actual transactions recorded" detail="Verified earnings and completed manual payouts will appear here." /> : <div className="table-scroll"><table><thead><tr><th>DATE</th><th>DRIVER</th><th>TYPE</th><th>RIDE</th><th>AMOUNT</th><th>NOTE</th></tr></thead><tbody>{wallet.transactions.map((transaction) => <tr key={transaction.id}><td>{transaction.created_at ? new Date(transaction.created_at).toLocaleString() : "—"}</td><td><b>{transaction.driver.name}</b><small>#{transaction.driver.id}</small></td><td>{transaction.entry_type}</td><td>{transaction.booking_id ? `#${transaction.booking_id}` : "—"}</td><td>{transaction.entry_type === "PAYOUT" ? "−" : "+"}{money(transaction.amount)}</td><td>{transaction.description}</td></tr>)}</tbody></table></div>}
      </section>
      <p className="disclaimer">Ledger entries are append-only and Admin-attributed. Payment-provider charges, refunds, taxes, platform commission, and incentive calculations are not yet integrated.</p>
    </div>
  );
}

function Pricing() {
  const [pricing, setPricing] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [success, setSuccess] = useState("");

  async function load() {
    setError("");
    setLoading(true);
    try {
      setPricing(await request("/admin/pricing"));
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  function updateRate(vehicleGroup, tierKey, value) {
    setPricing((current) => current && ({
      ...current,
      rates: current.rates.map((rate) => (
        rate.vehicle_group === vehicleGroup && rate.tier_key === tierKey
          ? { ...rate, rate_per_km_person: value }
          : rate
      ))
    }));
    setSuccess("");
  }

  async function save(event) {
    event.preventDefault();
    setError("");
    setSuccess("");
    setSaving(true);
    try {
      const result = await request("/admin/pricing", {
        method: "PUT",
        body: JSON.stringify({ rates: pricing.rates })
      });
      setPricing(result);
      setSuccess(result.message);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  const rateFor = (vehicleGroup, tierKey) => pricing?.rates.find(
    (rate) => rate.vehicle_group === vehicleGroup && rate.tier_key === tierKey
  )?.rate_per_km_person ?? "";

  return (
    <div className="page-stack">
      <div className="page-intro">
        <div><span className="overline">PLATFORM CONFIGURATION</span><h2>Fare & pricing</h2><p>Set the per-kilometre, per-passenger rates used for new ride quotes.</p></div>
        <button className="button outline" onClick={load} disabled={loading || saving}>↻ Refresh</button>
      </div>
      {error && <div className="notice error" role="alert">{error}</div>}
      {success && <div className="notice success" role="status">{success}</div>}
      <section className="content-card integration-card">
        <div className="pricing-table-heading">
          <div><span className="overline">INR · PER KM · PER PASSENGER</span><h3>Ride rate bands</h3></div>
          <span className="pricing-commission">Platform commission <b>{pricing?.commission_rate_percent ?? "5.00"}%</b></span>
        </div>
        {loading ? <p className="loading-copy">Loading current rates…</p> : pricing && (
          <form onSubmit={save}>
            <div className="table-scroll">
              <table className="pricing-table">
                <thead><tr><th>DISTANCE BAND</th><th>BIKE</th><th>AUTO RICKSHAW</th><th>CAR · ALL CLASSES</th></tr></thead>
                <tbody>{pricing.tiers.map((tier) => (
                  <tr key={tier.key}>
                    <th scope="row">{tier.label}</th>
                    {["bike", "auto", "car"].map((group) => (
                      <td key={group}>
                        <label className="pricing-rate-input">
                          <span aria-hidden="true">₹</span>
                          <input
                            type="number"
                            min="0.01"
                            max="10000"
                            step="0.01"
                            value={rateFor(group, tier.key)}
                            onChange={(event) => updateRate(group, tier.key, event.target.value)}
                            aria-label={`${group} rate for ${tier.label} per kilometre per passenger`}
                            required
                          />
                        </label>
                      </td>
                    ))}
                  </tr>
                ))}</tbody>
              </table>
            </div>
            <p className="pricing-description">The Car column applies to Sedan, Economy, and Premium. Rates are selected by total road distance; the billable distance rounds up to a whole kilometre with a 1 km minimum. Fare = billable km × band rate × passenger count. Newly calculated quotes and bookings use the saved rates; existing bookings keep their original fare. The 5% commission is calculated from the fare.</p>
            <div className="pricing-actions"><button className="button primary" disabled={saving}>{saving ? "Saving rates…" : "Save pricing table"}</button></div>
          </form>
        )}
      </section>
      <div className="pricing-service-notes">
        <article className="notice warning"><b>Parcel prices are not configured.</b><span>Parcel booking remains unavailable until weight bands, rates, and a maximum weight are approved.</span></article>
        <article className="notice info"><b>House shifting is not enabled.</b><span>It can be added after a separate capacity and pricing policy is defined.</span></article>
      </div>
    </div>
  );
}

function Controls() {
  const [health, setHealth] = useState(null);
  const [dbStatus, setDbStatus] = useState(null);
  const [drivers, setDrivers] = useState([]);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);

  async function load() {
    setError("");
    try {
      const [api, database, driverResult] = await Promise.all([
        request("/health"),
        request("/db-check"),
        request("/admin/drivers")
      ]);
      setHealth(api);
      setDbStatus(database);
      setDrivers(driverResult.drivers || []);
    } catch (requestError) {
      setError(requestError.message);
    }
  }
  useEffect(() => { load(); }, []);

  async function toggle(driver) {
    setBusyId(driver.id);
    setError("");
    try {
      await request(`/admin/drivers/${driver.id}/${driver.is_active ? "deactivate" : "activate"}`, { method: "PUT", body: JSON.stringify({}) });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="page-stack">
      <div className="page-intro"><div><span className="overline">SYSTEM ADMINISTRATION</span><h2>Platform controls</h2><p>Review service health and manage driver account access.</p></div><button className="button outline" onClick={load}>↻ Refresh</button></div>
      {error && <div className="notice error">{error}</div>}
      <div className="health-grid"><div className="content-card health-card"><span className="health-indicator" /><div><small>API SERVICE</small><b>{health?.status === "ok" ? "Operational" : "Unavailable"}</b><span>{health?.service || "Waiting for API response"}</span></div></div><div className="content-card health-card"><span className={`health-indicator ${dbStatus?.status === "ok" ? "" : "off"}`} /><div><small>DATABASE CONNECTION</small><b>{dbStatus?.status === "ok" ? "Connected" : "Unavailable"}</b><span>{dbStatus?.database || "Waiting for API response"}</span></div></div></div>
      <section className="content-card table-card">
        <div className="section-title"><div><span className="overline">ACCOUNT ACCESS</span><h3>Driver accounts</h3></div></div>
        {drivers.length === 0 ? <EmptyState title="No driver accounts" detail="Registered drivers will appear here." /> : <div className="table-scroll"><table><thead><tr><th>DRIVER</th><th>CONTACT</th><th>ACCOUNT</th><th></th></tr></thead><tbody>{drivers.map((driver) => <tr key={driver.id}><td><b>{driver.name}</b><small>Driver #{driver.id}</small></td><td>{driver.email}<small>{driver.phone}</small></td><td><StatusPill value={driver.is_active === false ? "INACTIVE" : "ACTIVE"} /></td><td><button className={`table-action ${driver.is_active === false ? "" : "danger-text"}`} onClick={() => toggle(driver)} disabled={busyId === driver.id}>{busyId === driver.id ? "Saving…" : driver.is_active === false ? "Activate" : "Deactivate"}</button></td></tr>)}</tbody></table></div>}
      </section>
      <div className="notice warning"><b>Global controls not available.</b><span>The current API has no platform-wide pause/resume, fare configuration, or feature-flag endpoint. This page only exposes existing service health and driver account controls.</span></div>
    </div>
  );
}

function App() {
  const [path, setPath] = useState(window.location.pathname);
  const [admin, setAdmin] = useState(getAdmin);
  const [authenticated, setAuthenticated] = useState(
    () => Boolean(getToken()) && isActiveRole("ADMIN")
  );
  const [sessionVerified, setSessionVerified] = useState(false);
  const [page, setPage] = useState("overview");
  const [mobileNav, setMobileNav] = useState(false);
  const [authError, setAuthError] = useState("");
  const [sessionCheck, setSessionCheck] = useState(0);
  const [logoutBusy, setLogoutBusy] = useState(false);

  const navigate = useCallback((nextPath, replace = false) => {
    if (window.location.pathname === nextPath) return;
    if (replace) {
      window.history.replaceState(null, "", nextPath);
    } else {
      window.history.pushState(null, "", nextPath);
    }
    setPath(nextPath);
  }, []);

  useEffect(() => {
    const handlePopState = () => setPath(window.location.pathname);
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  useEffect(() => {
    if (getToken() && !isActiveRole("ADMIN")) clearAdminSession();
  }, []);

  useEffect(() => {
    if (!authenticated) {
      if (path !== PRIVATE_ADMIN_PATH) navigate(PRIVATE_ADMIN_PATH, true);
      return;
    }
    if (path !== ADMIN_DASHBOARD_PATH) {
      navigate(ADMIN_DASHBOARD_PATH, true);
    }
  }, [authenticated, navigate, path]);

  useEffect(() => {
    function handleSessionExpired() {
      setAuthenticated(false);
      setSessionVerified(false);
      setAdmin(null);
      setAuthError("Your Admin session expired or is no longer authorized. Sign in again.");
      navigate(PRIVATE_ADMIN_PATH, true);
    }
    window.addEventListener("lhb-admin-session-expired", handleSessionExpired);
    return () => window.removeEventListener("lhb-admin-session-expired", handleSessionExpired);
  }, [navigate]);

  useEffect(() => subscribeToRoleChanges((role) => {
    if (role === "ADMIN" || !authenticated) return;
    setAuthenticated(false);
    setSessionVerified(false);
    setAdmin(null);
    setAuthError("Your Admin session ended because another portal was signed in.");
    navigate(PRIVATE_ADMIN_PATH, true);
  }), [authenticated, navigate]);

  useEffect(() => {
    if (!authenticated || path !== ADMIN_DASHBOARD_PATH) return undefined;
    let active = true;
    request("/admin/dashboard").catch((requestError) => {
      if (!active) return;
      if (requestError.status !== 401 && requestError.status !== 403) {
        setAuthError(requestError.message);
      }
    }).then((data) => {
      if (active && data) {
        setAdmin(data.admin);
        setSessionVerified(true);
        setAuthError("");
      }
    });
    return () => { active = false; };
  }, [authenticated, path, sessionCheck]);

  async function signOut() {
    setLogoutBusy(true);
    let warning = "";
    try {
      if (getToken()) await request("/admin/logout", { method: "POST" });
    } catch (requestError) {
      warning = `Signed out on this device, but server logout could not be confirmed: ${requestError.message}`;
    } finally {
      clearAdminSession();
      setAuthenticated(false);
      setSessionVerified(false);
      setAdmin(null);
      setPage("overview");
      setAuthError(warning);
      navigate(PRIVATE_ADMIN_PATH, true);
      setLogoutBusy(false);
    }
  }

  if (!authenticated) {
    if (
      path !== PRIVATE_ADMIN_PATH
      && path !== LEGACY_PRIVATE_ADMIN_PATH
    ) return <UnavailableRoute />;
    return <Login
      notice={authError}
      onLogin={(account) => {
        setAdmin(account);
        setAuthenticated(true);
        setSessionVerified(false);
        setAuthError("");
        navigate(ADMIN_DASHBOARD_PATH);
      }}
    />;
  }
  if (!sessionVerified) {
    return (
      <main className="private-route-unavailable" aria-live="polite">
        {authError
          ? <div><p role="alert">{authError}</p><button className="button outline" onClick={() => setSessionCheck((value) => value + 1)}>Retry verification</button></div>
          : <p>Verifying Admin session…</p>}
      </main>
    );
  }

  const pageContent = {
    overview: <Overview onNavigate={setPage} />,
    verification: <DriverVerification />,
    customers: <Customers />,
    complaints: <Complaints />,
    rides: <Rides />,
    pricing: <Pricing />,
    payments: <Payments />,
    controls: <Controls />
  }[page];

  return (
    <div className="admin-shell">
      <aside className={`admin-sidebar ${mobileNav ? "open" : ""}`}>
        <Logo />
        <div className="sidebar-caption">WORKSPACE</div>
        <nav aria-label="Admin sections">{NAV_ITEMS.map((item) => <button key={item.id} className={page === item.id ? "active" : ""} onClick={() => { setPage(item.id); setMobileNav(false); }}><span className="nav-glyph">{item.icon}</span><span>{item.label}</span>{item.id === "verification" && <i className="nav-dot" />}</button>)}</nav>
        <div className="sidebar-bottom"><span className="secure-dot" /> SECURE ADMIN SESSION<button onClick={signOut} disabled={logoutBusy}>↪ <span>{logoutBusy ? "Signing out…" : "Sign out"}</span></button></div>
      </aside>
      {mobileNav && <button className="nav-backdrop" aria-label="Close navigation" onClick={() => setMobileNav(false)} />}
      <main className="admin-main">
        <header className="top-header">
          <button className="mobile-menu" onClick={() => setMobileNav(!mobileNav)} aria-label="Toggle navigation">☰</button>
          <div><p className="breadcrumb">LHB ADMIN <span>/</span> {PAGE_TITLES[page]}</p><h1>{PAGE_TITLES[page]}</h1></div>
          <div className="admin-user"><span className="admin-avatar">{(admin?.name || "A").charAt(0).toUpperCase()}</span><div><b>{admin?.name || "Administrator"}</b><small>Authorized admin</small></div><button className="user-signout" onClick={signOut} disabled={logoutBusy}>{logoutBusy ? "Signing out…" : "Sign out"}</button></div>
        </header>
        {authError && <div className="notice error">{authError}</div>}
        {pageContent}
        <footer className="admin-footer"><span>LHB ADMIN CONSOLE</span><span>Shared API · Responsive web portal</span></footer>
      </main>
    </div>
  );
}

export default App;
