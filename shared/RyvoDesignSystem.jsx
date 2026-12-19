import React from "react";

const ICON_PATHS = {
  dashboard: "M3 3h7v7H3z M14 3h7v7h-7z M14 14h7v7h-7z M3 14h7v7H3z",
  bookings: "M7 3h10v3h3v15H4V6h3z M8 3v5 M16 3v5 M4 10h16 M8 14h3 M8 17h6",
  history: "M3 12a9 9 0 1 0 2.64-6.36L3 8 M3 3v5h5 M12 7v5l3 2",
  pin: "M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z M12 10a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z",
  wallet: "M4 6.5h15a2 2 0 0 1 2 2V19H5a2 2 0 0 1-2-2V6a3 3 0 0 1 3-3h12 M3 8h18v6h-5a2.5 2.5 0 0 1 0-5h5 M16 12h.01",
  help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z M9.6 9a2.5 2.5 0 1 1 4.4 1.6c-1.1 1.1-2 1.3-2 3 M12 17h.01",
  profile: "M20 21a8 8 0 0 0-16 0 M12 13a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z",
  settings: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z M12 2v2 M12 20v2 M4.93 4.93l1.42 1.42 M17.65 17.65l1.42 1.42 M2 12h2 M20 12h2 M4.93 19.07l1.42-1.42 M17.65 6.35l1.42-1.42",
  ride: "M5 19 19 5 M10 5h9v9",
  car: "M5 17h14l1-6-2-5H6l-2 5 1 6Z M4 11h16 M7 17v2 M17 17v2 M7 14h.01 M17 14h.01",
  auto: "M4 16h16l-1-7H5l-1 7Z M7 9V6h10v3 M4 12h16 M7 16v2 M17 16v2 M7 13h.01 M17 13h.01",
  bike: "M5.5 18a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z M18.5 18a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z M8.5 15h5l-4-7h4l3 7 M7 9h3 M14 8h2"
};

export function RyvoIcon({ name, className = "" }) {
  return (
    <svg
      className={`ryvo-icon ${className}`.trim()}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d={ICON_PATHS[name] || ICON_PATHS.ride} />
    </svg>
  );
}

export function RyvoBrand({
  portalLabel = "",
  compact = false,
  className = ""
}) {
  return (
    <div className={`ryvo-brand ${compact ? "ryvo-brand--compact" : ""} ${className}`.trim()}>
      <img className="ryvo-brand-mark" src="/ryvo-logo.jpeg" alt="" aria-hidden="true" />
      <span className="ryvo-brand-copy">
        <b>RYVO</b>
        <small>Ride Your Way</small>
        {portalLabel && <i>{portalLabel}</i>}
      </span>
    </div>
  );
}

export function RyvoButton({
  variant = "primary",
  className = "",
  type = "button",
  children,
  ...props
}) {
  return (
    <button
      type={type}
      className={`ryvo-button ryvo-button--${variant} ${className}`.trim()}
      {...props}
    >
      {children}
    </button>
  );
}

export function RyvoCard({
  as: Element = "section",
  className = "",
  children,
  ...props
}) {
  return (
    <Element className={`ryvo-card ${className}`.trim()} {...props}>
      {children}
    </Element>
  );
}

export function RyvoAuthLayout({
  portalLabel,
  headline,
  emphasis,
  description,
  points = [],
  className = "",
  children
}) {
  return (
    <main className={`ryvo-auth-layout ryvo-portal ${className}`.trim()}>
      <section className="ryvo-auth-story">
        <RyvoBrand portalLabel={portalLabel} />
        <div className="ryvo-story-copy">
          <span className="ryvo-story-kicker"><i /> RIDE YOUR WAY</span>
          <h1>{headline}<em>{emphasis}</em></h1>
          <p>{description}</p>
          {points.length > 0 && (
            <div className="ryvo-story-points">
              {points.map((point, index) => (
                <div key={point}>
                  <span>{String(index + 1).padStart(2, "0")}</span>
                  <p>{point}</p>
                </div>
              ))}
            </div>
          )}
        </div>
        <p className="ryvo-story-foot">RYVO <span>·</span> RIDE YOUR WAY</p>
      </section>
      <section className="ryvo-auth-panel-wrap">
        {children}
      </section>
    </main>
  );
}
