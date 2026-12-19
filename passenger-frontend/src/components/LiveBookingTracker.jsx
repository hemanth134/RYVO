import { useEffect, useRef, useState } from "react";
import { io } from "socket.io-client";
import { API_URL, parseApiResponse } from "../api";
import { getPassengerToken } from "../authStorage";
import "./LiveBookingTracker.css";

const MAPS_API_KEY = import.meta.env.VITE_GOOGLE_MAPS_BROWSER_API_KEY;
let mapsPromise;

function loadGoogleMaps() {
  if (window.google?.maps?.geometry) return Promise.resolve(window.google.maps);
  if (mapsPromise) return mapsPromise;

  mapsPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    const url = new URL("https://maps.googleapis.com/maps/api/js");
    url.searchParams.set("key", MAPS_API_KEY);
    url.searchParams.set("libraries", "geometry");
    script.src = url.toString();
    script.async = true;
    script.onerror = () => {
      mapsPromise = null;
      reject(new Error("Google Maps could not be loaded."));
    };
    script.onload = () => {
      if (!window.google?.maps?.geometry) {
        mapsPromise = null;
        reject(new Error("Google Maps did not initialize correctly."));
        return;
      }
      resolve(window.google.maps);
    };
    document.head.appendChild(script);
  });
  return mapsPromise;
}

function socketServerUrl() {
  const url = new URL(API_URL, window.location.origin);
  url.pathname = url.pathname.replace(/\/api\/?$/, "") || "/";
  url.search = "";
  url.hash = "";
  return url.toString();
}

function formatEta(seconds) {
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const remainingMinutes = minutes % 60;
  return remainingMinutes ? `${hours} hr ${remainingMinutes} min` : `${hours} hr`;
}

function updateMap(maps, map, driverMarker, targetMarker, routeLine, location, route, status) {
  if (!map) return;
  if (location) {
    const position = { lat: location.latitude, lng: location.longitude };
    driverMarker?.setPosition(position);
    map.setCenter(position);
  }
  if (!route?.encoded_polyline) {
    routeLine?.setPath([]);
    targetMarker?.setMap(null);
    return;
  }

  targetMarker?.setMap(map);
  const path = maps.geometry.encoding.decodePath(route.encoded_polyline);
  routeLine?.setPath(path);
  const bounds = new maps.LatLngBounds();
  path.forEach((point) => bounds.extend(point));
  map.fitBounds(bounds);
  if (
    Number.isFinite(route.target?.latitude)
    && Number.isFinite(route.target?.longitude)
  ) {
    targetMarker?.setPosition({
      lat: route.target.latitude,
      lng: route.target.longitude
    });
    targetMarker?.setTitle(status === "accepted" ? "Passenger pickup" : "Trip destination");
    targetMarker?.setLabel(status === "accepted" ? "P" : "A");
  }
}

async function getTrackingData(path, token) {
  const response = await fetch(`${API_URL}${path}`, {
    headers: { Authorization: `Bearer ${token}` }
  });
  const data = await parseApiResponse(response);
  if (!response.ok) throw new Error(data.message || "Tracking request failed.");
  return data;
}

export default function LiveBookingTracker({ booking }) {
  const [token, setToken] = useState(null);
  const [status, setStatus] = useState((booking.status || "pending").toLowerCase());
  const [driver, setDriver] = useState(null);
  const [vehicle, setVehicle] = useState(null);
  const [location, setLocation] = useState(null);
  const [route, setRoute] = useState(null);
  const [connectionError, setConnectionError] = useState("");
  const [routeError, setRouteError] = useState("");
  const [mapError, setMapError] = useState("");
  const [now, setNow] = useState(Date.now);
  const lastRouteRequestAt = useRef(0);
  const routeStatusRef = useRef(status);
  const mapElementRef = useRef(null);
  const mapRef = useRef(null);
  const driverMarkerRef = useRef(null);
  const targetMarkerRef = useRef(null);
  const routeLineRef = useRef(null);
  const locationRef = useRef(location);
  const routeRef = useRef(route);
  const statusRef = useRef(status);

  useEffect(() => {
    let active = true;
    getPassengerToken()
      .then((savedToken) => {
        if (active) setToken(savedToken);
      })
      .catch((error) => {
        if (active) setConnectionError(error.message);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    locationRef.current = location;
    routeRef.current = route;
    statusRef.current = status;
  }, [location, route, status]);

  useEffect(() => {
    const intervalId = window.setInterval(() => setNow(Date.now()), 5000);
    return () => window.clearInterval(intervalId);
  }, []);

  useEffect(() => {
    if (!token) return undefined;

    let active = true;
    const socket = io(socketServerUrl(), { auth: { token } });
    getTrackingData(`/passenger/bookings/${booking.id}/track`, token)
      .then((data) => {
        if (!active) return;
        setStatus((data.booking.status || "pending").toLowerCase());
        setDriver(data.driver);
        setVehicle(data.vehicle);
        setLocation(data.booking.driver_location);
      })
      .catch((error) => {
        if (active) setConnectionError(error.message);
      });

    socket.on("connect", () => {
      setConnectionError("");
      socket.emit("join_tracking", { booking_id: Number(booking.id) });
    });
    socket.on("booking_status", (update) => {
      if (Number(update.booking_id) === Number(booking.id)) {
        setStatus((update.status || "").toLowerCase());
      }
    });
    socket.on("driver_location", (update) => {
      if (Number(update.booking_id) === Number(booking.id)) setLocation(update);
    });
    socket.on("tracking_error", (error) => {
      setConnectionError(error.message || "Could not join live tracking.");
    });
    socket.on("connect_error", (error) => {
      setConnectionError(error.message || "Live tracking connection failed.");
    });

    return () => {
      active = false;
      socket.disconnect();
    };
  }, [booking.id, token]);

  useEffect(() => {
    if (!["accepted", "ongoing"].includes(status)) return undefined;

    if (routeStatusRef.current !== status) {
      routeStatusRef.current = status;
      lastRouteRequestAt.current = 0;
    }
    let active = true;
    const updateRoute = async () => {
      if (!token || !location) return;
      if (Date.now() - lastRouteRequestAt.current < 30000) return;
      lastRouteRequestAt.current = Date.now();
      try {
        const data = await getTrackingData(
          `/passenger/bookings/${booking.id}/route`,
          token
        );
        if (active) {
          setRoute(data);
          setRouteError("");
        }
      } catch (error) {
        if (active) {
          setRoute(null);
        }
        if (
          active
          && error.message !== "Waiting for the driver's first location update."
        ) {
          setRouteError(error.message);
        }
      }
    };

    updateRoute();
    const intervalId = window.setInterval(updateRoute, 30000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [booking.id, status, token, location]);

  useEffect(() => {
    if (!MAPS_API_KEY || !mapElementRef.current) return undefined;
    let active = true;
    loadGoogleMaps()
      .then((maps) => {
        if (!active || !mapElementRef.current) return;
        const center = { lat: 17.385, lng: 78.4867 };
        mapRef.current = new maps.Map(mapElementRef.current, {
          center,
          zoom: 14,
          mapTypeControl: false,
          streetViewControl: false,
          fullscreenControl: true
        });
        driverMarkerRef.current = new maps.Marker({
          map: mapRef.current,
          position: center,
          title: "Driver location",
          label: "D"
        });
        targetMarkerRef.current = new maps.Marker({ map: mapRef.current });
        routeLineRef.current = new maps.Polyline({
          map: mapRef.current,
          strokeColor: "#2f6d54",
          strokeOpacity: 0.9,
          strokeWeight: 5
        });
        updateMap(
          maps,
          mapRef.current,
          driverMarkerRef.current,
          targetMarkerRef.current,
          routeLineRef.current,
          locationRef.current,
          routeRef.current,
          statusRef.current
        );
      })
      .catch((error) => {
        if (active) setMapError(error.message);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !window.google?.maps?.geometry) return;
    updateMap(
      window.google.maps,
      map,
      driverMarkerRef.current,
      targetMarkerRef.current,
      routeLineRef.current,
      location,
      route,
      status
    );
  }, [location, route, status]);

  const isLive = ["accepted", "ongoing"].includes(status);
  const targetAddress = status === "accepted"
    ? booking.pickup_location
    : booking.drop_location;
  const locationTime = location?.updated_at
    ? Date.parse(location.updated_at)
    : Number.NaN;
  const hasFreshLocation = Number.isFinite(locationTime)
    && now - locationTime < 45000
    && now - locationTime > -10000;

  return (
    <article className="live-tracking-card">
      <header className="live-tracking-heading">
        <div>
          <span className="passenger-tracking-id">RIDE #{booking.id}</span>
          <h3>{booking.pickup_location || "Pickup"} <span aria-hidden="true">→</span> {booking.drop_location || "Drop-off"}</h3>
          <p>{status === "pending" ? "Waiting for a driver to accept your booking." : `Ride status: ${status}`}</p>
        </div>
        <span className={`passenger-status-badge ${status}`}>{status}</span>
      </header>

      {driver && (
        <div className="live-driver-details">
          <b>{driver.name}</b>
          {vehicle?.vehicle_type && <span>{vehicle.vehicle_type}</span>}
          {vehicle?.number_plate && <span>{vehicle.number_plate}</span>}
        </div>
      )}

      {isLive && (
        <>
          <div className="live-route-summary" aria-live="polite">
            <div><small>DRIVER</small><b>{hasFreshLocation ? "Live location" : location ? "Last location is stale" : "Waiting for driver's GPS"}</b></div>
            <div><small>HEADING TO</small><b>{targetAddress || "Destination unavailable"}</b></div>
            {route && (
              <>
                <div><small>ESTIMATED ARRIVAL</small><b>{formatEta(route.duration_seconds)}</b></div>
                <div><small>REMAINING DISTANCE</small><b>{(route.distance_meters / 1000).toFixed(1)} km</b></div>
              </>
            )}
          </div>
          {MAPS_API_KEY ? (
            <div className="live-map-wrap">
              <div className="live-map" ref={mapElementRef} aria-label="Live driver map" />
              {mapError && <p className="live-map-message" role="alert">{mapError}</p>}
            </div>
          ) : (
            <div className="live-map-placeholder">
              {location
                ? `Driver location: ${location.latitude.toFixed(5)}, ${location.longitude.toFixed(5)}`
                : "A map will appear when the driver starts sharing location."}
              <small>Set VITE_GOOGLE_MAPS_BROWSER_API_KEY to enable the live map.</small>
            </div>
          )}
          {routeError && <p className="live-tracking-error" role="alert">{routeError}</p>}
          {route?.target?.latitude != null && route?.target?.longitude != null && (
            <a
              className="live-navigation-link"
              href={`https://www.google.com/maps/dir/?api=1&destination=${route.target.latitude},${route.target.longitude}&travelmode=driving`}
              target="_blank"
              rel="noreferrer"
            >
              Open route in Google Maps
            </a>
          )}
        </>
      )}

      {(connectionError || (!token && isLive)) && (
        <p className="live-tracking-error" role="alert">
          {connectionError || "Please sign in again to track this booking."}
        </p>
      )}
    </article>
  );
}
