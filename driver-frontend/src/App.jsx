import React, { useEffect, useState } from "react";
import "./App.css";
import Dashboard from "./Dashboard";
import {
  clearSession,
  getDriver,
  getToken,
  request,
  saveSession
} from "./api";
import {
  isActiveRole,
  subscribeToRoleChanges
} from "../../shared/roleSession.js";
import {
  RyvoAuthLayout,
  RyvoBrand,
  RyvoButton,
  RyvoIcon
} from "../../shared/RyvoDesignSystem.jsx";

const STEPS = ["Vehicle", "Your details", "Documents", "Review"];
const VEHICLES = [
  { name: "Bike", icon: "bike", detail: "1 passenger seat" },
  { name: "Auto Rickshaw", icon: "auto", detail: "Up to 4 passenger seats" },
  { name: "Sedan", icon: "car", detail: "Up to 4 passenger seats" },
  { name: "Economy", icon: "car", detail: "Up to 6 passenger seats" },
  { name: "Premium", icon: "car", detail: "Up to 6 passenger seats · premium safety" }
];

function Brand({ compact = false }) {
  return <RyvoBrand portalLabel="DRIVER PORTAL" compact={compact} />;
}

function AuthScreen({ onAuthenticated }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({
    name: "",
    phone: "",
    email: "",
    password: ""
  });
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function update(event) {
    setForm({ ...form, [event.target.name]: event.target.value });
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const path = mode === "login" ? "/driver/login" : "/driver/register";
      const payload = mode === "login"
        ? { phone: form.phone.trim(), password: form.password }
        : {
          name: form.name.trim(),
          phone: form.phone.trim(),
          email: form.email.trim(),
          password: form.password
        };
      const data = await request(path, {
        method: "POST",
        body: JSON.stringify(payload)
      });
      saveSession(data, remember);
      onAuthenticated(data.driver);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <RyvoAuthLayout
      className="ryvo-driver"
      portalLabel="DRIVER PORTAL"
      headline="Your city."
      emphasis="Your drive."
      description="Set up your driver profile, get verified, and take the wheel on your terms."
      points={[
        "One straightforward application",
        "Documents reviewed by our team",
        "Start driving after approval"
      ]}
    >
        <div className="auth-panel ryvo-auth-card">
          <div className="mobile-brand"><Brand compact /></div>
          <div className="panel-kicker">{mode === "login" ? "DRIVER ACCESS" : "GET STARTED"}</div>
          <h2>{mode === "login" ? "Welcome back" : "Create your account"}</h2>
          <p className="muted">{mode === "login"
            ? "Sign in to continue to your driver portal."
            : "First, tell us how to reach you. You can complete verification next."}</p>

          <form onSubmit={submit} className="auth-form">
            {mode === "register" && (
              <>
                <label>Full name
                  <input name="name" autoComplete="name" value={form.name} onChange={update} placeholder="As shown on your licence" required maxLength={100} />
                </label>
                <label>Email address
                  <input name="email" type="email" autoComplete="email" value={form.email} onChange={update} placeholder="you@example.com" required />
                </label>
              </>
            )}
            <label>Mobile number
              <input name="phone" type="tel" inputMode="tel" autoComplete="tel" value={form.phone} onChange={update} placeholder="Enter your mobile number" required />
            </label>
            <label>Password
              <input name="password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={form.password} onChange={update} placeholder={mode === "login" ? "Enter your password" : "At least 8 characters"} minLength={8} required />
            </label>

            {mode === "login" && (
              <label className="remember-row">
                <input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)} />
                Keep me signed in on this device
              </label>
            )}

            {error && <div className="form-error" role="alert">{error}</div>}
            <RyvoButton type="submit" className="primary-button wide-button" disabled={busy}>
              {busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create driver account"}
              {!busy && <span aria-hidden="true">→</span>}
            </RyvoButton>
          </form>

          <div className="auth-switch">
            {mode === "login" ? "New to RYVO?" : "Already have an account?"}
            <button type="button" onClick={() => { setError(""); setMode(mode === "login" ? "register" : "login"); }}>
              {mode === "login" ? "Create an account" : "Sign in"}
            </button>
          </div>
          <p className="auth-footnote">Your account is protected with secure sign-in. Mobile OTP is not enabled on this service yet.</p>
        </div>
    </RyvoAuthLayout>
  );
}

function FileField({ label, file, onChange, accept = "image/*,.pdf", photo = false }) {
  const [preview, setPreview] = useState("");

  useEffect(() => {
    if (!file || !file.type.startsWith("image/")) {
      setPreview("");
      return undefined;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  return (
    <label className={`upload-field ${photo ? "photo-upload" : ""}`}>
      <input type="file" accept={accept} onChange={(event) => onChange(event.target.files[0] || null)} />
      {preview
        ? <img className="upload-preview" src={preview} alt={`${label} preview`} />
        : <span className="upload-icon">{photo ? "＋" : "↑"}</span>}
      <span className="upload-label">{file ? "Replace file" : "Choose file"}</span>
      <span className="upload-name">{file ? file.name : label}</span>
      <span className="upload-hint">JPG, PNG, WEBP or PDF · max 5 MB</span>
    </label>
  );
}

function DocumentSummary({ label, file }) {
  const [preview, setPreview] = useState("");

  useEffect(() => {
    if (!file || !file.type.startsWith("image/")) return undefined;
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  return (
    <div className="document-row">
      {preview ? <img className="document-thumb" src={preview} alt={`${label} preview`} /> : file?.type === "application/pdf" ? <span className="document-pdf">PDF</span> : <span className="document-check">✓</span>}
      <span>{label}</span>
      <b>{file?.name}</b>
    </div>
  );
}

function ApplicationWizard({ onSubmitted, onLogout }) {
  const [step, setStep] = useState(0);
  const [form, setForm] = useState({
    vehicle_category: "",
    full_name: getDriver()?.name || "",
    vehicle_registration_number: "",
    license_number: "",
    identity_proof_type: "AADHAAR",
    identity_consent: false
  });
  const [files, setFiles] = useState({
    profile_photo: null,
    license_front: null,
    license_back: null,
    identity_document: null
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function update(event) {
    setForm({ ...form, [event.target.name]: event.target.value });
  }

  function setFile(name, file) {
    if (file && file.size > 5 * 1024 * 1024) {
      setError("Each document must be smaller than 5 MB.");
      return;
    }
    setError("");
    setFiles({ ...files, [name]: file });
  }

  function next() {
    setError("");
    if (step === 0 && !form.vehicle_category) {
      setError("Choose a vehicle category to continue.");
      return;
    }
    if (step === 1 && (!form.full_name.trim() || !form.vehicle_registration_number.trim() || !form.license_number.trim())) {
      setError("Complete each required detail before continuing.");
      return;
    }
    if (step === 2) {
      const uploads = Object.values(files);
      if (uploads.some((file) => !file)) {
        setError("Upload your profile photo and all three required documents.");
        return;
      }
      if (uploads.reduce((sum, file) => sum + file.size, 0) > 9 * 1024 * 1024) {
        setError("Your combined documents must be smaller than 9 MB.");
        return;
      }
      if (!form.identity_consent) {
        setError("Consent is required before submitting identity documents.");
        return;
      }
    }
    setStep(Math.min(step + 1, STEPS.length - 1));
  }

  async function submit() {
    setError("");
    setBusy(true);
    const body = new FormData();
    Object.entries(form).forEach(([key, value]) => body.append(key, String(value)));
    Object.entries(files).forEach(([key, value]) => body.append(key, value));
    try {
      const data = await request("/driver/application", { method: "POST", body });
      onSubmitted(data.application);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="portal-page ryvo-portal ryvo-driver">
      <header className="portal-topbar">
        <Brand compact />
        <div className="topbar-actions"><span className="secure-label"><span>◇</span> SECURE APPLICATION</span><button className="text-button" onClick={onLogout}>Sign out</button></div>
      </header>
      <div className="application-layout">
        <aside className="application-aside">
          <p className="eyebrow">DRIVER ONBOARDING</p>
          <h1>Everything you need to get on the road.</h1>
          <p>Complete each step. Our team will review your details before you can go online.</p>
          <div className="step-list">
            {STEPS.map((item, index) => (
              <div key={item} className={`step-item ${index === step ? "active" : ""} ${index < step ? "done" : ""}`}>
                <span className="step-number">{index < step ? "✓" : `0${index + 1}`}</span>
                <span><b>{item}</b><small>{index === step ? "CURRENT STEP" : index < step ? "COMPLETED" : "UP NEXT"}</small></span>
              </div>
            ))}
          </div>
          <div className="privacy-card"><span>◈</span><p><b>Your documents stay private.</b><br />Files and licence details are encrypted and only shared with authorized reviewers.</p></div>
        </aside>

        <section className="application-card">
          <div className="card-heading">
            <div><span className="step-caption">STEP 0{step + 1} OF 04</span><h2>{["Choose your vehicle", "About you & your vehicle", "Upload your documents", "Check your application"][step]}</h2></div>
            <span className="progress-count">{step + 1}<i>/ 4</i></span>
          </div>
          <div className="progress-track"><span style={{ width: `${((step + 1) / STEPS.length) * 100}%` }} /></div>

          {step === 0 && (
            <div className="wizard-section">
              <p className="section-lead">Choose the vehicle type you’ll use for RYVO trips.</p>
              <div className="vehicle-options">
                {VEHICLES.map((vehicle) => (
                  <button type="button" key={vehicle.name} className={`vehicle-option ${form.vehicle_category === vehicle.name ? "selected" : ""}`} onClick={() => setForm({ ...form, vehicle_category: vehicle.name })}>
                    <span className="vehicle-icon"><RyvoIcon name={vehicle.icon} /></span>
                    <span className="vehicle-description"><b>{vehicle.name}</b><small>{vehicle.detail}</small></span>
                    <span className="selection-mark">{form.vehicle_category === vehicle.name ? "✓" : ""}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {step === 1 && (
            <div className="wizard-section">
              <p className="section-lead">Use the details shown on your official documents.</p>
              <div className="field-grid">
                <label className="form-field">Full legal name<input name="full_name" value={form.full_name} onChange={update} maxLength={100} placeholder="Enter your full name" required /></label>
                <label className="form-field">Mobile number<input value={getDriver()?.phone || ""} readOnly /></label>
                <label className="form-field">Vehicle registration number<input name="vehicle_registration_number" value={form.vehicle_registration_number} onChange={update} maxLength={25} placeholder="e.g. TS 09 AB 1234" required /></label>
                <label className="form-field">Driving licence number<input name="license_number" value={form.license_number} onChange={update} maxLength={25} placeholder="Enter licence number" required /></label>
              </div>
              <p className="field-note"><span>◈</span> Your licence number is encrypted before it is saved.</p>
            </div>
          )}

          {step === 2 && (
            <div className="wizard-section">
              <p className="section-lead">Upload clear, readable files. You can replace any file before submitting.</p>
              <div className="upload-group">
                <h3>Driver profile photograph</h3>
                <FileField label="Clear face photo" photo accept="image/*" file={files.profile_photo} onChange={(file) => setFile("profile_photo", file)} />
              </div>
              <div className="upload-group">
                <h3>Driving licence</h3>
                <div className="upload-grid">
                  <FileField label="Front side" file={files.license_front} onChange={(file) => setFile("license_front", file)} />
                  <FileField label="Back side" file={files.license_back} onChange={(file) => setFile("license_back", file)} />
                </div>
              </div>
              <div className="upload-group">
                <h3>Identity proof</h3>
                <div className="identity-choice">
                  {["AADHAAR", "PAN"].map((kind) => (
                    <label key={kind} className={form.identity_proof_type === kind ? "chosen" : ""}>
                      <input type="radio" name="identity_proof_type" value={kind} checked={form.identity_proof_type === kind} onChange={update} />
                      {kind === "AADHAAR" ? "Aadhaar card" : "PAN card"}
                    </label>
                  ))}
                </div>
                <FileField label={`${form.identity_proof_type} image or PDF`} file={files.identity_document} onChange={(file) => setFile("identity_document", file)} />
                <p className="privacy-note">We do not ask for your Aadhaar or PAN number in this form. Aadhaar verification through UIDAI is not configured.</p>
                <label className="consent-check"><input type="checkbox" checked={form.identity_consent} onChange={(event) => setForm({ ...form, identity_consent: event.target.checked })} /><span>I consent to RYVO securely storing and reviewing this identity document for driver verification.</span></label>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="wizard-section review-section">
              <p className="section-lead">Please check your details before sending them for verification.</p>
              <div className="review-block"><div className="review-title"><h3>Driver & vehicle</h3><button type="button" className="text-button" onClick={() => setStep(1)}>Edit</button></div><div className="review-grid"><span>Full name<b>{form.full_name}</b></span><span>Mobile number<b>{getDriver()?.phone}</b></span><span>Vehicle category<b>{form.vehicle_category}</b></span><span>Registration number<b>{form.vehicle_registration_number}</b></span><span>Driving licence<b>••••{form.license_number.slice(-4)}</b></span><span>Identity proof<b>{form.identity_proof_type}</b></span></div></div>
              <div className="review-block"><div className="review-title"><h3>Uploaded documents</h3><button type="button" className="text-button" onClick={() => setStep(2)}>Edit</button></div><div className="document-list">{[["Profile photo", files.profile_photo], ["Licence front", files.license_front], ["Licence back", files.license_back], [`${form.identity_proof_type} document`, files.identity_document]].map(([label, file]) => <DocumentSummary key={label} label={label} file={file} />)}</div></div>
              <div className="secure-submit-note"><span>◈</span><p>Submitted details are encrypted and visible only to authorized verification staff.</p></div>
            </div>
          )}

          {error && <p className="wizard-error" role="alert">{error}</p>}
          <div className="wizard-actions">
            {step > 0 ? <button className="secondary-button" onClick={() => { setError(""); setStep(step - 1); }}>← Back</button> : <span className="required-note">All fields marked required must be completed.</span>}
            {step < 3
              ? <RyvoButton className="primary-button" onClick={next}>Continue <span>→</span></RyvoButton>
              : <RyvoButton className="primary-button" onClick={submit} disabled={busy}>{busy ? "Submitting…" : "Submit for verification"} {!busy && <span>→</span>}</RyvoButton>}
          </div>
        </section>
      </div>
    </main>
  );
}

function VerificationStatus({ application, onResubmit, onLogout, onRefresh, error }) {
  const isRejected = ["REJECTED", "RESUBMISSION_REQUIRED"].includes(application.status);
  const isReviewing = application.status === "UNDER_REVIEW";
  return (
    <main className="status-page ryvo-portal ryvo-driver">
      <header className="portal-topbar"><Brand compact /><button className="text-button" onClick={onLogout}>Sign out</button></header>
      <section className="status-card">
        <div className={`status-icon ${isRejected ? "rejected" : ""}`}>{isRejected ? "!" : "◷"}</div>
        <span className="eyebrow">{isRejected ? "ACTION REQUIRED" : "APPLICATION RECEIVED"}</span>
        <h1>{isRejected ? "A few details need your attention." : isReviewing ? "Your application is being reviewed." : "Your documents are under verification."}</h1>
        <p>{isRejected
          ? "Please review the note from our verification team and update your documents."
          : "Please wait for Admin approval. We’ll update your status here when the review is complete."}</p>
        {isRejected && application.rejection_reason && <div className="rejection-reason"><b>Reviewer note</b><span>{application.rejection_reason}</span></div>}
        <div className="status-meta"><span>APPLICATION STATUS</span><b>{application.status.replaceAll("_", " ")}</b></div>
        {isRejected && <button className="primary-button wide-button" onClick={onResubmit}>Update and resubmit <span>→</span></button>}
        {!isRejected && <button className="text-button status-refresh" onClick={onRefresh}>Check status</button>}
        {error && <p className="status-error" role="alert">{error}</p>}
        <p className="status-help">Need help? Contact RYVO Driver Support.</p>
      </section>
    </main>
  );
}

export default function App() {
  const [driver, setDriver] = useState(
    () => isActiveRole("DRIVER") ? getDriver() : null
  );
  const [application, setApplication] = useState(null);
  const [loading, setLoading] = useState(Boolean(getToken()));
  const [error, setError] = useState("");
  const [resubmitting, setResubmitting] = useState(false);

  useEffect(() => subscribeToRoleChanges((role) => {
    if (role === "DRIVER") return;
    setDriver(null);
    setApplication(null);
    setLoading(false);
    setError("");
    setResubmitting(false);
  }), []);

  useEffect(() => {
    const token = getToken();
    if (!token || !isActiveRole("DRIVER")) {
      if (token) clearSession();
      setLoading(false);
      return;
    }
    request("/driver/application")
      .then((data) => {
        if (isActiveRole("DRIVER") && getToken() === token) {
          setApplication(data.application || { status: "NOT_SUBMITTED" });
        }
      })
      .catch((requestError) => {
        if (isActiveRole("DRIVER") && getToken() === token) {
          setError(requestError.message);
        }
      })
      .finally(() => {
        if (isActiveRole("DRIVER") && getToken() === token) setLoading(false);
      });
  }, []);

  useEffect(() => {
    if (!getToken() || !application || !["PENDING", "UNDER_REVIEW"].includes(application.status)) return undefined;
    const timer = window.setInterval(() => {
      request("/driver/application")
        .then((data) => {
          setApplication(data.application || { status: "NOT_SUBMITTED" });
          setError("");
        })
        .catch((requestError) => setError(requestError.message));
    }, 30000);
    return () => window.clearInterval(timer);
  }, [application?.status]);

  async function refreshStatus() {
    try {
      const data = await request("/driver/application");
      setApplication(data.application || { status: "NOT_SUBMITTED" });
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  function logout() {
    clearSession();
    setDriver(null);
    setApplication(null);
    setError("");
  }

  if (!getToken() || !driver) return <AuthScreen onAuthenticated={(account) => { setDriver(account); setLoading(true); request("/driver/application").then((data) => setApplication(data.application || { status: "NOT_SUBMITTED" })).catch((requestError) => setError(requestError.message)).finally(() => setLoading(false)); }} />;
  if (loading) return <main className="loading-screen ryvo-portal ryvo-driver"><Brand compact /><span className="loading-spinner" /><p>Loading your driver portal…</p></main>;
  if (error && !application) return <main className="status-page ryvo-portal ryvo-driver"><div className="status-card"><p className="form-error">{error}</p><button className="secondary-button" onClick={logout}>Sign out and try again</button></div></main>;
  if (application?.status === "APPROVED" && !resubmitting) return <Dashboard driver={driver} application={application} onLogout={logout} />;
  if (application && ["PENDING", "UNDER_REVIEW"].includes(application.status) && !resubmitting) return <VerificationStatus application={application} onLogout={logout} onRefresh={refreshStatus} error={error} />;
  if (application && ["REJECTED", "RESUBMISSION_REQUIRED"].includes(application.status) && !resubmitting) return <VerificationStatus application={application} onResubmit={() => setResubmitting(true)} onLogout={logout} onRefresh={refreshStatus} error={error} />;

  return <ApplicationWizard onLogout={logout} onSubmitted={(result) => { setApplication(result); setResubmitting(false); setError(""); }} />;
}
