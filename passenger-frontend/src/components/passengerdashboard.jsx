    import React, { useEffect, useState } from "react";
    import "./PassengerDashboard.css";
    import LiveBookingTracker from "./LiveBookingTracker";
    import { API_URL } from "../api";
    import { getPassengerToken } from "../authStorage";
    import {
      RyvoBrand,
      RyvoButton,
      RyvoCard,
      RyvoIcon
    } from "../../../shared/RyvoDesignSystem.jsx";

    const CUSTOMER_VEHICLES = [
      { name: "Bike", value: "bike", icon: "bike", detail: "1 passenger" },
      { name: "Auto", value: "auto", icon: "auto", detail: "Up to 4 passengers" },
      { name: "Sedan", value: "sedan", icon: "car", detail: "Up to 4 passengers" },
      { name: "Economy", value: "economy", icon: "car", detail: "Up to 6 passengers" },
      { name: "Premium", value: "premium", icon: "car", detail: "Comfort with added safety" }
    ];
    const PASSENGER_LIMIT_BY_VEHICLE = {
      bike: 1,
      auto: 4,
      sedan: 4,
      economy: 6,
      premium: 6
    };

    function PlaceAutocomplete({ label, value, onChange, onSelect }) {
      const [suggestions, setSuggestions] = useState([]);
      const [searchError, setSearchError] = useState("");
      const [selectedLabel, setSelectedLabel] = useState("");
      const inputId = `location-${label.toLowerCase().replace(/\s+/g, "-")}`;

      useEffect(() => {
        if (value.trim().length < 3 || selectedLabel === value) {
          setSuggestions([]);
          setSearchError("");
          return undefined;
        }
        const controller = new AbortController();
        const timer = setTimeout(async () => {
          try {
            const token = await getPassengerToken();
            const response = await fetch(
              `${API_URL}/places/autocomplete?input=${encodeURIComponent(value.trim())}`,
              {
                headers: token ? { Authorization: `Bearer ${token}` } : {},
                signal: controller.signal
              }
            );
            const data = await response.json();
            if (!response.ok) {
              throw new Error(data.message || "Location search is unavailable.");
            }
            setSuggestions(data.suggestions || []);
            setSearchError("");
          } catch (error) {
            if (error.name !== "AbortError") {
              setSuggestions([]);
              setSearchError(error.message);
            }
          }
        }, 300);
        return () => {
          clearTimeout(timer);
          controller.abort();
        };
      }, [value, selectedLabel]);

      return (
        <div className="customer-place-field">
          <label htmlFor={inputId}>{label}</label>
          <input
            id={inputId}
            type="text"
            autoComplete="off"
            placeholder={`Search ${label.toLowerCase()}`}
            value={value}
            onChange={(event) => {
              setSelectedLabel("");
              onChange(event.target.value);
            }}
            required
          />
          {suggestions.length > 0 && (
            <div className="customer-place-suggestions" role="listbox">
              {suggestions.map((place) => (
                <button
                  type="button"
                  role="option"
                  aria-selected="false"
                  key={place.place_id}
                  onClick={() => {
                    setSelectedLabel(place.label);
                    setSuggestions([]);
                    onSelect(place);
                  }}
                >
                  <b>{place.primary_text}</b>
                  <small>{place.secondary_text}</small>
                </button>
              ))}
            </div>
          )}
          {searchError && <small className="customer-place-error" role="alert">{searchError}</small>}
          {!searchError && !suggestions.length && value.trim().length >= 3 && selectedLabel !== value && (
            <small className="customer-place-hint">Choose an address from the suggestions.</small>
          )}
        </div>
      );
    }

    function PassengerDashboard({ passenger, onLogout }) {

    const [activePage, setActivePage] = useState("Dashboard");
        const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

    useEffect(() => {
      const handleAndroidBack = (event) => {
        if (mobileMenuOpen) {
          setMobileMenuOpen(false);
          event.preventDefault();
        } else if (activePage !== "Dashboard") {
          setActivePage("Dashboard");
          event.preventDefault();
        }
      };
      window.addEventListener("ryvo:android-back", handleAndroidBack);
      return () => window.removeEventListener("ryvo:android-back", handleAndroidBack);
    }, [activePage, mobileMenuOpen]);

    const [dashboardData, setDashboardData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    // Booking History States
    const [historyBookings, setHistoryBookings] = useState([]);
    const [historyLoading, setHistoryLoading] = useState(false);
    const [historyError, setHistoryError] = useState("");

    const [bookingForm, setBookingForm] = useState({
  pickup_location: "",
  drop_location: "",
  vehicle_type: "sedan",
  pickup_datetime: "",
  passenger_count: 1,
  pickup_place_id: "",
  drop_place_id: ""
});

const [bookingLoading, setBookingLoading] = useState(false);
const [bookingError, setBookingError] = useState("");
const [bookingSuccess, setBookingSuccess] = useState("");
const [pricingQuote, setPricingQuote] = useState(null);
const [quoteLoading, setQuoteLoading] = useState(false);
const [quoteError, setQuoteError] = useState("");
const [settingsData, setSettingsData] = useState({
  preferences: {
    appearance: "light",
    communication_method: "call",
    nearby_driver_alert: false
  },
  places: []
});
const [settingsError, setSettingsError] = useState("");
const [settingsBusy, setSettingsBusy] = useState(false);
const [homeSearch, setHomeSearch] = useState("");
const [workSearch, setWorkSearch] = useState("");
const [savedSearch, setSavedSearch] = useState("");
const [savedLabel, setSavedLabel] = useState("");
const [complaintForm, setComplaintForm] = useState({
  subject: "",
  message: "",
  booking_id: ""
});
const [complaints, setComplaints] = useState([]);
const [complaintsLoading, setComplaintsLoading] = useState(false);
const [complaintLoading, setComplaintLoading] = useState(false);
const [complaintError, setComplaintError] = useState("");
const [complaintSuccess, setComplaintSuccess] = useState("");

useEffect(() => {
  const { pickup_place_id, drop_place_id, vehicle_type, passenger_count } = bookingForm;
  if (!pickup_place_id || !drop_place_id) {
    setPricingQuote(null);
    setQuoteError("");
    setQuoteLoading(false);
    return undefined;
  }
  const controller = new AbortController();
  const timer = setTimeout(async () => {
    try {
      setQuoteLoading(true);
      setQuoteError("");
      const token = await getPassengerToken();
      const response = await fetch(`${API_URL}/pricing/quote`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          origin_place_id: pickup_place_id,
          destination_place_id: drop_place_id,
          vehicle_type,
          passenger_count: Number(passenger_count)
        }),
        signal: controller.signal
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || "Could not calculate the ride fare.");
      setPricingQuote(data.quote);
    } catch (error) {
      if (error.name !== "AbortError") {
        setPricingQuote(null);
        setQuoteError(error.message);
      }
    } finally {
      if (!controller.signal.aborted) setQuoteLoading(false);
    }
  }, 250);
  return () => {
    clearTimeout(timer);
    controller.abort();
  };
}, [
  bookingForm.pickup_place_id,
  bookingForm.drop_place_id,
  bookingForm.vehicle_type,
  bookingForm.passenger_count
]);

useEffect(() => {
  if (activePage !== "Settings") return undefined;
  const controller = new AbortController();
  (async () => {
    try {
      setSettingsError("");
      const token = await getPassengerToken();
      const response = await fetch(`${API_URL}/passenger/settings`, {
        headers: { Authorization: `Bearer ${token}` },
        signal: controller.signal
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.message || "Could not load settings.");
      setSettingsData(data);
    } catch (error) {
      if (error.name !== "AbortError") setSettingsError(error.message);
    }
  })();
  return () => controller.abort();
}, [activePage]);

const saveCustomerPreferences = async (changes) => {
  setSettingsBusy(true);
  setSettingsError("");
  try {
    const token = await getPassengerToken();
    const response = await fetch(`${API_URL}/passenger/settings`, {
      method: "PUT",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        ...settingsData.preferences,
        ...changes
      })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || "Could not save settings.");
    setSettingsData(data);
  } catch (error) {
    setSettingsError(error.message);
  } finally {
    setSettingsBusy(false);
  }
};

const saveCustomerPlace = async (type, label, place) => {
  setSettingsBusy(true);
  setSettingsError("");
  try {
    const token = await getPassengerToken();
    const response = await fetch(`${API_URL}/passenger/settings/places`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json"
      },
      body: JSON.stringify({ type, label, place_id: place.place_id })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || "Could not save the place.");
    setSettingsData(data);
    if (type === "HOME") setHomeSearch(place.label);
    if (type === "WORK") setWorkSearch(place.label);
    if (type === "SAVED") setSavedSearch("");
  } catch (error) {
    setSettingsError(error.message);
  } finally {
    setSettingsBusy(false);
  }
};

const removeCustomerPlace = async (placeId) => {
  try {
    const token = await getPassengerToken();
    const response = await fetch(`${API_URL}/passenger/settings/places/${placeId}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` }
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || "Could not remove the place.");
    setSettingsData(data);
  } catch (error) {
    setSettingsError(error.message);
  }
};
    // =================================
    // FETCH PASSENGER DASHBOARD
    // =================================

    useEffect(() => {

        const fetchDashboard = async () => {

        try {

            const token = await getPassengerToken();

            if (!token) {
            throw new Error("Please login again.");
            }

            const response = await fetch(
            `${API_URL}/passenger/dashboard`,
            {
                method: "GET",
                headers: {
                Authorization: `Bearer ${token}`,
                "Content-Type": "application/json"
                }
            }
            );

            const data = await response.json();

            if (!response.ok) {
            throw new Error(data.message || "Unable to load dashboard.");
            }

            setDashboardData(data);

        } catch (err) {

            setError(err.message);

        } finally {

            setLoading(false);

        }

        };

        fetchDashboard();

    }, []);

    // =================================
    // FETCH BOOKING HISTORY
    // =================================

    useEffect(() => {

    if (
    activePage !== "Booking History" &&
    activePage !== "My Bookings" &&
    activePage !== "Track My Ride"
    ) {
    return;
    }

        const fetchBookingHistory = async () => {

        try {

            setHistoryLoading(true);
            setHistoryError("");

            const token = await getPassengerToken();

            if (!token) {
            throw new Error("Please login again.");
            }

            const response = await fetch(
            `${API_URL}/passenger/booking-history`,
            {
                method: "GET",
                headers: {
                Authorization: `Bearer ${token}`,
                "Content-Type": "application/json"
                }
            }
            );

            const data = await response.json();

            if (!response.ok) {
            throw new Error(data.message || "Unable to load booking history.");
            }

            setHistoryBookings(data.bookings || []);

        } catch (err) {

            setHistoryError(err.message);

        } finally {

            setHistoryLoading(false);

        }

        };

        fetchBookingHistory();

    }, [activePage]);

    useEffect(() => {
        if (activePage !== "Help & Support") return undefined;
        let active = true;

        const fetchComplaints = async () => {
            setComplaintsLoading(true);
            setComplaintError("");
            try {
                const token = await getPassengerToken();
                if (!token) throw new Error("Please login again.");
                const response = await fetch(`${API_URL}/passenger/complaints`, {
                    headers: { Authorization: `Bearer ${token}` }
                });
                const data = await response.json();
                if (!response.ok) {
                    throw new Error(data.message || "Unable to load support requests.");
                }
                if (active) setComplaints(data.complaints || []);
            } catch (requestError) {
                if (active) setComplaintError(requestError.message);
            } finally {
                if (active) setComplaintsLoading(false);
            }
        };

        fetchComplaints();
        return () => { active = false; };
    }, [activePage]);

    // =================================
    // MENU ITEMS
    // =================================

    const menuItems = [
        { name: "Dashboard", icon: "dashboard" },
        { name: "Book a Ride", icon: "ride" },
        { name: "My Bookings", icon: "bookings" },
        { name: "Booking History", icon: "history" },
        { name: "Track My Ride", icon: "pin" },
        { name: "Payments", icon: "wallet" },
        { name: "Help & Support", icon: "help" },
        { name: "My Profile", icon: "profile" },
        { name: "Settings", icon: "settings" }
    ];
    const mobilePrimaryPages = ["Dashboard", "Book a Ride", "My Bookings", "Track My Ride"];
    const moreMenuItems = menuItems.filter(
        (item) => !mobilePrimaryPages.includes(item.name)
    );

    const selectPage = (page) => {
        setActivePage(page);
        setMobileMenuOpen(false);
    };

    const startBooking = (vehicleType = bookingForm.vehicle_type) => {
        setBookingForm((current) => ({ ...current, vehicle_type: vehicleType }));
        setBookingError("");
        setBookingSuccess("");
        selectPage("Book a Ride");
    };

    // =================================
    // BOOKING FORM
    // =================================

    const handleBookingChange = (e) => {

        setBookingForm({
        ...bookingForm,
        [e.target.name]: e.target.name === "passenger_count"
          ? Number(e.target.value)
          : e.target.value
        });

    };

const handlePlaceChange = (field, placeIdField, value) => {
  setBookingForm((current) => ({
    ...current,
    [field]: value,
    [placeIdField]: ""
  }));
};

const handleBookingSubmit = async (e) => {

  e.preventDefault();

  try {

    setBookingLoading(true);
    setBookingError("");
    setBookingSuccess("");

    const token = await getPassengerToken();

    if (!token) {
      throw new Error("Please login again.");
    }
    if (!pricingQuote) {
      throw new Error("Choose pickup and destination from the location suggestions to get a verified fare.");
    }

    const response = await fetch(
      `${API_URL}/bookings`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          origin_place_id: bookingForm.pickup_place_id,
          destination_place_id: bookingForm.drop_place_id,
          vehicle_type: bookingForm.vehicle_type,
          pickup_datetime: bookingForm.pickup_datetime,
          passenger_count: Number(bookingForm.passenger_count)
        })
      }
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.message || "Booking failed.");
    }

    setBookingSuccess("Your ride has been booked successfully!");

    setBookingForm({
      pickup_location: "",
      drop_location: "",
      pickup_place_id: "",
      drop_place_id: "",
      vehicle_type: "sedan",
      pickup_datetime: "",
      passenger_count: 1
    });

    setActivePage("My Bookings");

  } catch (err) {

    setBookingError(err.message);

  } finally {

    setBookingLoading(false);

  }

};

const handleComplaintSubmit = async (e) => {
    e.preventDefault();
    setComplaintLoading(true);
    setComplaintError("");
    setComplaintSuccess("");

    try {
        const token = await getPassengerToken();
        if (!token) throw new Error("Please login again.");

        const response = await fetch(`${API_URL}/passenger/complaints`, {
            method: "POST",
            headers: {
                Authorization: `Bearer ${token}`,
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                subject: complaintForm.subject,
                message: complaintForm.message,
                booking_id: complaintForm.booking_id
                    ? Number(complaintForm.booking_id)
                    : null
            })
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.message || "Unable to submit your request.");
        }

        setComplaints((existing) => [data.complaint, ...existing]);
        setComplaintForm({ subject: "", message: "", booking_id: "" });
        setComplaintSuccess(data.message);
    } catch (requestError) {
        setComplaintError(requestError.message);
    } finally {
        setComplaintLoading(false);
    }
};
    // =================================
    // DASHBOARD PAGE
    // =================================

    const renderDashboard = () => {

        const statistics = dashboardData?.booking_statistics || {};
        const recentBookings = dashboardData?.recent_bookings || [];
        const activeRides =
        (statistics.accepted || 0) + (statistics.ongoing || 0);

        return (
        <div className="customer-home">
          <section className="customer-hero">
            <div className="customer-hero-copy">
              <span className="customer-eyebrow"><i /> RYVO CUSTOMER</span>
              <h2>Go <em>ride.</em></h2>
              <p>Smart rides. Better journeys.</p>
              <RyvoButton
                className="customer-hero-button"
                onClick={() => startBooking()}
              >
                Plan a ride <span aria-hidden="true">→</span>
              </RyvoButton>
            </div>
            <div className="customer-hero-art" aria-hidden="true">
              <span className="customer-art-ring customer-art-ring--one" />
              <span className="customer-art-ring customer-art-ring--two" />
              <span className="customer-art-road" />
              <span className="customer-art-car"><RyvoIcon name="car" /></span>
            </div>
          </section>

          <button
            type="button"
            className="customer-destination-button"
            onClick={() => startBooking()}
          >
            <span className="customer-destination-icon"><RyvoIcon name="pin" /></span>
            <span className="customer-destination-copy">
              <small>READY FOR YOUR NEXT TRIP?</small>
              <b>Where would you like to go?</b>
            </span>
            <span className="customer-destination-arrow" aria-hidden="true">→</span>
          </button>

          <section className="customer-vehicle-section">
            <div className="customer-section-title">
              <div>
                <span className="customer-section-kicker">PICK YOUR RIDE</span>
                <h2>Choose a vehicle</h2>
              </div>
              <button type="button" className="customer-text-action" onClick={() => startBooking()}>
                Book a ride <span aria-hidden="true">→</span>
              </button>
            </div>
            <div className="customer-vehicle-grid">
              {CUSTOMER_VEHICLES.map((vehicle) => (
                <button
                  type="button"
                  className="customer-vehicle-card"
                  key={vehicle.value}
                  onClick={() => startBooking(vehicle.value)}
                  aria-label={`Book a ${vehicle.name}`}
                >
                  <span className="customer-vehicle-icon"><RyvoIcon name={vehicle.icon} /></span>
                  <span className="customer-vehicle-copy">
                    <b>{vehicle.name}</b>
                    <small>{vehicle.detail}</small>
                  </span>
                  <span className="customer-vehicle-arrow" aria-hidden="true">→</span>
                </button>
              ))}
            </div>
          </section>

          <section className="customer-activity-section" aria-label="Your ride activity">
            <div className="customer-section-title">
              <div>
                <span className="customer-section-kicker">YOUR ACTIVITY</span>
                <h2>Ride summary</h2>
              </div>
              <button type="button" className="customer-text-action" onClick={() => selectPage("Booking History")}>
                Full history <span aria-hidden="true">→</span>
              </button>
            </div>
            <div className="passenger-stats-grid customer-stats-grid">
              <RyvoCard as="article" className="passenger-stat-card">
                <div className="passenger-stat-icon blue"><RyvoIcon name="bookings" /></div>
                <div><h2>{statistics.total_bookings ?? 0}</h2><p>Total bookings</p></div>
              </RyvoCard>
              <RyvoCard as="article" className="passenger-stat-card">
                <div className="passenger-stat-icon orange"><RyvoIcon name="history" /></div>
                <div><h2>{statistics.pending ?? 0}</h2><p>Pending</p></div>
              </RyvoCard>
              <RyvoCard as="article" className="passenger-stat-card">
                <div className="passenger-stat-icon green"><RyvoIcon name="ride" /></div>
                <div><h2>{statistics.completed ?? 0}</h2><p>Completed</p></div>
              </RyvoCard>
              <RyvoCard as="article" className="passenger-stat-card">
                <div className="passenger-stat-icon purple"><RyvoIcon name="pin" /></div>
                <div><h2>{activeRides}</h2><p>Active rides</p></div>
              </RyvoCard>
            </div>
          </section>

          <RyvoCard className="passenger-content-card customer-recent-card">
            <div className="customer-section-title">
              <div>
                <span className="customer-section-kicker">RECENT ACTIVITY</span>
                <h2>Your recent rides</h2>
              </div>
              <button type="button" className="customer-text-action" onClick={() => selectPage("My Bookings")}>
                View bookings <span aria-hidden="true">→</span>
              </button>
            </div>
            {recentBookings.length ? (
              <div className="customer-booking-list">
                {recentBookings.map((booking, index) => (
                  <article className="customer-booking-row" key={booking.booking_id ?? booking.id ?? index}>
                    <span className="customer-booking-icon"><RyvoIcon name="ride" /></span>
                    <div className="customer-booking-route">
                      <b>{booking.pickup_location || "Pickup"} <span aria-hidden="true">→</span> {booking.drop_location || "Drop-off"}</b>
                      <small>
                        Ride #{booking.id} · {booking.vehicle_type || "Vehicle not set"}
                        {booking.pickup_datetime
                          ? ` · ${new Date(booking.pickup_datetime).toLocaleDateString()}`
                          : ""}
                      </small>
                    </div>
                    <span className="passenger-status-badge">{booking.status || "Status unavailable"}</span>
                    {(booking.estimated_fare ?? booking.fare) != null && (
                      <b className="customer-booking-fare">
                        ₹{booking.estimated_fare ?? booking.fare}
                      </b>
                    )}
                  </article>
                ))}
              </div>
            ) : (
              <div className="customer-empty-rides">
                <span className="customer-empty-icon"><RyvoIcon name="ride" /></span>
                <div>
                  <b>No rides yet</b>
                  <p>Your bookings will appear here after you request a ride.</p>
                </div>
                <RyvoButton onClick={() => startBooking()}>Book your first ride</RyvoButton>
              </div>
            )}
          </RyvoCard>
        </div>
        );

    };

    // =================================
    // MY BOOKINGS PAGE
    // =================================

    
const renderMyBookings = () => {

    const activeBookings = historyBookings.filter((booking) =>
        ["pending", "accepted", "ongoing"].includes(
            (booking.status || "").toLowerCase()
        )
    );

    return (

        <div className="passenger-content-card">

            <div className="passenger-section-heading">

                <div>
                    <h2>My Bookings</h2>
                    <p>View your pending and active rides.</p>
                </div>

                <button
                    className="passenger-text-btn"
                    onClick={() => setActivePage("Dashboard")}
                >
                    Back to Dashboard
                </button>

            </div>

            {historyLoading ? (

                <p>Loading your bookings...</p>

            ) : historyError ? (

                <p role="alert">{historyError}</p>

            ) : activeBookings.length > 0 ? (

                <div className="passenger-table-wrapper">

                    <table className="passenger-bookings-table">

                        <thead>
                            <tr>
                                <th>Booking ID</th>
                                <th>Pickup Location</th>
                                <th>Drop Location</th>
                                <th>Date & Time</th>
                                <th>Vehicle</th>
                                <th>Fare</th>
                                <th>Status</th>
                            </tr>
                        </thead>

                        <tbody>

                            {activeBookings.map((booking) => (

                                <tr key={booking.id}>

                                    <td>#{booking.id}</td>

                                    <td>
                                        {booking.pickup_location || "—"}
                                    </td>

                                    <td>
                                        {booking.drop_location || "—"}
                                    </td>

                                    <td>
                                        {booking.pickup_datetime
                                            ? new Date(booking.pickup_datetime).toLocaleString()
                                            : "—"}
                                    </td>

                                    <td>
                                        {booking.vehicle_type || "—"}
                                    </td>

                                    <td>
                                        {booking.estimated_fare != null
                                            ? `₹${booking.estimated_fare}`
                                            : "—"}
                                    </td>

                                    <td>
                                        <span className="passenger-status-badge">
                                            {booking.status}
                                        </span>
                                    </td>

                                </tr>

                            ))}

                        </tbody>

                    </table>

                </div>

            ) : (

                <p>No active bookings found.</p>

            )}

        </div>

    );

};


    // =================================
    // BOOKING HISTORY PAGE
    // =================================

    const renderBookingHistory = () => {

        return (

        <div className="passenger-content-card">

            <div className="passenger-section-heading">

            <div>
                <h2>Booking History</h2>
                <p>View all your previous and current bookings.</p>
            </div>

            <button
                className="passenger-text-btn"
                onClick={() => setActivePage("Dashboard")}
            >
                Back to Dashboard
            </button>

            </div>

            {historyLoading ? (

            <p>Loading booking history...</p>

            ) : historyError ? (

            <p role="alert">{historyError}</p>

            ) : historyBookings.length > 0 ? (

            <div className="passenger-table-wrapper">

                <table className="passenger-bookings-table">

                <thead>
                    <tr>
                    <th>Booking ID</th>
                    <th>Pickup Location</th>
                    <th>Drop Location</th>
                    <th>Date & Time</th>
                    <th>Vehicle</th>
                    <th>Fare</th>
                    <th>Status</th>
                    </tr>
                </thead>

                <tbody>

                    {historyBookings.map((booking) => (

                    <tr key={booking.id}>

                        <td>#{booking.id}</td>
                        <td>{booking.pickup_location || "—"}</td>
                        <td>{booking.drop_location || "—"}</td>

                        <td>
                        {booking.pickup_datetime
                            ? new Date(booking.pickup_datetime).toLocaleString()
                            : "—"}
                        </td>

                        <td>{booking.vehicle_type || "—"}</td>

                        <td>
                        {booking.estimated_fare != null
                            ? `₹${booking.estimated_fare}`
                            : "—"}
                        </td>

                        <td>
                        <span
                            className="passenger-status-badge"
                            style={{
                            display: "inline-block",
                            padding: "5px 10px",
                            borderRadius: "20px",
                            background:
                                booking.status === "completed" ? "#dcfce7" :
                                booking.status === "cancelled" ? "#fee2e2" :
                                booking.status === "ongoing" ? "#dbeafe" :
                                booking.status === "accepted" ? "#ede9fe" :
                                "#fef3c7",
                            color:
                                booking.status === "completed" ? "#166534" :
                                booking.status === "cancelled" ? "#991b1b" :
                                booking.status === "ongoing" ? "#1d4ed8" :
                                booking.status === "accepted" ? "#6d28d9" :
                                "#92400e"
                            }}
                        >
                            {booking.status || "Unknown"}
                        </span>
                        </td>

                    </tr>

                    ))}

                </tbody>

                </table>

            </div>

            ) : (

            <p>No booking history found.</p>

            )}

        </div>

        );

    };

      // =================================
  // BOOK A RIDE PAGE
  // =================================

  const renderBookRide = () => {
    return (

      <div className="passenger-content-card">

        <div className="passenger-section-heading">
          <div>
            <h2>Book a Ride</h2>
            <p>Enter your trip details to book your next ride.</p>
          </div>
        </div>

        {bookingSuccess && (
          <p style={{ color: "green", marginBottom: "15px" }}>
            {bookingSuccess}
          </p>
        )}

        {bookingError && (
          <p role="alert" style={{ color: "red", marginBottom: "15px" }}>
            {bookingError}
          </p>
        )}

        <div className="customer-booking-layout">
        <form className="customer-booking-form" onSubmit={handleBookingSubmit}>

          <PlaceAutocomplete
            label="Pickup location"
            value={bookingForm.pickup_location}
            onChange={(value) => handlePlaceChange(
              "pickup_location",
              "pickup_place_id",
              value
            )}
            onSelect={(place) => setBookingForm((current) => ({
              ...current,
              pickup_location: place.label,
              pickup_place_id: place.place_id
            }))}
          />

          <PlaceAutocomplete
            label="Destination"
            value={bookingForm.drop_location}
            onChange={(value) => handlePlaceChange(
              "drop_location",
              "drop_place_id",
              value
            )}
            onSelect={(place) => setBookingForm((current) => ({
              ...current,
              drop_location: place.label,
              drop_place_id: place.place_id
            }))}
          />

          <div className="passenger-form-group">
            <label>Choose your vehicle</label>
            <div className="customer-vehicle-picker" role="group" aria-label="Vehicle type">
              {CUSTOMER_VEHICLES.map((vehicle) => (
                <button
                  type="button"
                  className={`customer-vehicle-choice ${bookingForm.vehicle_type === vehicle.value ? "selected" : ""}`}
                  key={vehicle.value}
                  aria-pressed={bookingForm.vehicle_type === vehicle.value}
                  onClick={() => setBookingForm((current) => ({
                    ...current,
                    vehicle_type: vehicle.value
                  }))}
                >
                  <RyvoIcon name={vehicle.icon} />
                  <span>{vehicle.name}</span>
                  {bookingForm.vehicle_type === vehicle.value && <i aria-hidden="true">✓</i>}
                </button>
              ))}
            </div>
          </div>

          <div className="passenger-form-group">
            <label htmlFor="ride-passenger-count">Passengers</label>
            <select
              id="ride-passenger-count"
              name="passenger_count"
              value={bookingForm.passenger_count}
              onChange={handleBookingChange}
              required
            >
              {Array.from(
                { length: PASSENGER_LIMIT_BY_VEHICLE[bookingForm.vehicle_type] },
                (_, index) => index + 1
              ).map((count) => (
                <option key={count} value={count}>
                  {count} {count === 1 ? "passenger" : "passengers"}
                </option>
              ))}
            </select>
          </div>

          <div className="passenger-form-group">
            <label>Pickup Date & Time</label>
            <input
              type="datetime-local"
              name="pickup_datetime"
              value={bookingForm.pickup_datetime}
              onChange={handleBookingChange}
              min={new Date().toISOString().slice(0, 16)}
              required
            />
          </div>

          <RyvoButton
            type="submit"
            className="passenger-primary-btn customer-submit-btn"
            disabled={bookingLoading || quoteLoading || !pricingQuote}
          >
            {bookingLoading ? "Booking..." : quoteLoading ? "Calculating fare..." : "Confirm Booking"}
          </RyvoButton>

        </form>

        <aside className="customer-trip-preview">
          <div className="customer-map-preview customer-route-status" aria-live="polite">
            <span className="customer-map-pin"><RyvoIcon name="pin" /></span>
            <b>{quoteLoading ? "Calculating road route…" : pricingQuote ? "Road route verified" : "Route estimate"}</b>
            <small>Google Maps routing · Andhra Pradesh & Telangana</small>
          </div>
          <div className="customer-route-summary">
            <span className="customer-route-point customer-route-point--pickup" />
            <div><small>PICKUP</small><b>{bookingForm.pickup_location || "Add a pickup location"}</b></div>
            <span className="customer-route-connector" />
            <span className="customer-route-point customer-route-point--drop" />
            <div><small>DESTINATION</small><b>{bookingForm.drop_location || "Add a destination"}</b></div>
          </div>
          {quoteError && <p className="customer-place-error" role="alert">{quoteError}</p>}
          {pricingQuote && (
            <div className="customer-fare-quote" aria-live="polite">
              <span>Estimated total fare</span>
              <strong>₹{pricingQuote.fare}</strong>
              <small>
                {pricingQuote.distance_km} km billed · ₹{pricingQuote.rate_per_km_per_person}/km/person · {pricingQuote.passenger_count} {pricingQuote.passenger_count === 1 ? "passenger" : "passengers"}
              </small>
              <small>Final fare uses the server-calculated route and current Admin rates.</small>
            </div>
          )}
          {!pricingQuote && !quoteError && (
            <p className="customer-map-disclaimer">
              Choose a pickup and destination from the location suggestions to calculate a road-distance fare.
            </p>
          )}
        </aside>
        </div>

      </div>

    );

  };

  const renderSupport = () => (
    <div className="passenger-content-card">
      <div className="passenger-section-heading">
        <div>
          <h2>Help & Support</h2>
          <p>Send a support request to the RYVO team.</p>
        </div>
      </div>
      {complaintError && <p className="support-error" role="alert">{complaintError}</p>}
      {complaintSuccess && <p className="support-success" role="status">{complaintSuccess}</p>}
      <form className="support-form" onSubmit={handleComplaintSubmit}>
        <div className="passenger-form-group">
          <label htmlFor="complaint-subject">Subject</label>
          <input
            id="complaint-subject"
            value={complaintForm.subject}
            onChange={(event) => setComplaintForm({
              ...complaintForm,
              subject: event.target.value
            })}
            minLength="3"
            maxLength="120"
            required
          />
        </div>
        <div className="passenger-form-group">
          <label htmlFor="complaint-booking">Booking ID (optional)</label>
          <input
            id="complaint-booking"
            type="number"
            min="1"
            value={complaintForm.booking_id}
            onChange={(event) => setComplaintForm({
              ...complaintForm,
              booking_id: event.target.value
            })}
          />
        </div>
        <div className="passenger-form-group">
          <label htmlFor="complaint-message">How can we help?</label>
          <textarea
            id="complaint-message"
            value={complaintForm.message}
            onChange={(event) => setComplaintForm({
              ...complaintForm,
              message: event.target.value
            })}
            minLength="10"
            maxLength="5000"
            rows="5"
            required
          />
        </div>
        <RyvoButton type="submit" className="passenger-primary-btn" disabled={complaintLoading}>
          {complaintLoading ? "Submitting…" : "Submit support request"}
        </RyvoButton>
      </form>

      <section className="support-history">
        <h3>Your requests</h3>
        {complaintsLoading ? <p>Loading support requests…</p>
          : complaints.length === 0 ? <p>No support requests yet.</p>
            : complaints.map((item) => (
              <article className="support-request" key={item.id}>
                <div><b>{item.subject}</b><span>{item.status.replaceAll("_", " ")}</span></div>
                {item.booking_id && <small>Booking #{item.booking_id}</small>}
                <p>{item.message}</p>
                {item.resolution && <p className="support-resolution">{item.resolution}</p>}
              </article>
            ))}
      </section>
    </div>
  );

  const renderTrackMyRide = () => {
    const activeBookings = historyBookings.filter((booking) =>
      ["pending", "accepted", "ongoing"].includes(
        (booking.status || "").toLowerCase()
      )
    );

    return (
      <RyvoCard className="passenger-content-card">
        <div className="passenger-section-heading">
          <div>
            <h2>Track My Ride</h2>
            <p>Check the latest status of your active bookings.</p>
          </div>
        </div>
        {historyLoading ? (
          <p>Loading your active rides...</p>
        ) : historyError ? (
          <p role="alert">{historyError}</p>
        ) : activeBookings.length ? (
          <div className="passenger-tracking-list">
            {activeBookings.map((booking) => (
              <LiveBookingTracker key={booking.id} booking={booking} />
            ))}
          </div>
        ) : (
          <div className="ryvo-empty-state">
            <RyvoIcon name="pin" />
            <h3>No active rides to track</h3>
            <p>Your pending and accepted bookings will appear here.</p>
            <RyvoButton
              onClick={() => setActivePage("Book a Ride")}
              className="passenger-primary-btn"
            >
              Book a Ride
            </RyvoButton>
          </div>
        )}
      </RyvoCard>
    );
  };

  const renderPayments = () => (
    <RyvoCard className="passenger-content-card">
      <div className="passenger-section-heading">
        <div>
          <h2>Payments</h2>
          <p>Payment history and transaction details.</p>
        </div>
      </div>
      <div className="ryvo-empty-state">
        <span aria-hidden="true">₹</span>
        <h3>Payment history is not connected yet</h3>
        <p>
          Ride payments will appear here once a payment provider is configured.
          No payment records are available right now.
        </p>
      </div>
    </RyvoCard>
  );

  const renderSettings = () => {
    const home = settingsData.places.find((place) => place.type === "HOME");
    const work = settingsData.places.find((place) => place.type === "WORK");
    const savedPlaces = settingsData.places.filter((place) => place.type === "SAVED");
    return (
      <div className="customer-settings-grid">
        {settingsError && <p className="customer-place-error" role="alert">{settingsError}</p>}
        <RyvoCard className="passenger-content-card customer-settings-card">
          <div className="passenger-section-heading"><div><h2>Home address</h2><p>Save a verified place for faster booking.</p></div></div>
          {home && <p className="customer-saved-address">{home.address}</p>}
          <PlaceAutocomplete label="Home address" value={homeSearch || home?.address || ""} onChange={setHomeSearch} onSelect={(place) => saveCustomerPlace("HOME", "Home", place)} />
        </RyvoCard>
        <RyvoCard className="passenger-content-card customer-settings-card">
          <div className="passenger-section-heading"><div><h2>Work address</h2><p>Save your regular office destination.</p></div></div>
          {work && <p className="customer-saved-address">{work.address}</p>}
          <PlaceAutocomplete label="Work address" value={workSearch || work?.address || ""} onChange={setWorkSearch} onSelect={(place) => saveCustomerPlace("WORK", "Work", place)} />
        </RyvoCard>
        <RyvoCard className="passenger-content-card customer-settings-card">
          <div className="passenger-section-heading"><div><h2>Saved places</h2><p>Save up to 20 Andhra Pradesh or Telangana places.</p></div></div>
          <label className="customer-settings-label">Place name<input value={savedLabel} maxLength={60} onChange={(event) => setSavedLabel(event.target.value)} placeholder="e.g. Parents' home" /></label>
          <PlaceAutocomplete label="Find a saved place" value={savedSearch} onChange={setSavedSearch} onSelect={(place) => {
            if (!savedLabel.trim()) {
              setSettingsError("Enter a name for this saved place first.");
              return;
            }
            saveCustomerPlace("SAVED", savedLabel.trim(), place);
            setSavedLabel("");
          }} />
          <div className="customer-settings-saved-list">
            {savedPlaces.map((place) => (
              <div key={place.id}><span><b>{place.label}</b><small>{place.address}</small></span><button type="button" onClick={() => removeCustomerPlace(place.id)}>Remove</button></div>
            ))}
          </div>
        </RyvoCard>
        <RyvoCard className="passenger-content-card customer-settings-card">
          <div className="passenger-section-heading"><div><h2>Preferences</h2><p>Choose how RYVO should work for you.</p></div></div>
          <label className="customer-settings-label">Appearance<select value={settingsData.preferences.appearance} disabled={settingsBusy} onChange={(event) => saveCustomerPreferences({ appearance: event.target.value })}><option value="light">Light mode</option><option value="dark">Dark mode</option></select></label>
          <label className="customer-settings-label">Communication with driver<select value={settingsData.preferences.communication_method} disabled={settingsBusy} onChange={(event) => saveCustomerPreferences({ communication_method: event.target.value })}><option value="call">Phone call</option><option value="sms">SMS</option></select></label>
          <label className="customer-settings-toggle"><input type="checkbox" checked={settingsData.preferences.nearby_driver_alert} disabled={settingsBusy} onChange={(event) => saveCustomerPreferences({ nearby_driver_alert: event.target.checked })} /><span><b>Driver nearby alert</b><small>Preference is saved; live proximity notifications need browser location and notification permissions.</small></span></label>
          <div className="customer-settings-account-actions">
            <RyvoButton className="passenger-primary-btn" onClick={onLogout}>Switch account</RyvoButton>
            <button type="button" className="customer-settings-signout" onClick={onLogout}>Sign out</button>
          </div>
        </RyvoCard>
      </div>
    );
  };
    // =================================
    // MAIN RETURN
    // =================================

    return (

        <div className={`passenger-dashboard ryvo-portal ryvo-customer ${settingsData.preferences.appearance === "dark" ? "customer-theme-dark" : ""}`}>

        <aside className="passenger-sidebar">
        <div className="ryvo-sidebar-brand">
          <RyvoBrand portalLabel="CUSTOMER PORTAL" />
        </div>
        <nav>
            {menuItems.map((item) => (
                <button
                    key={item.name}
                    type="button"
                    className={activePage === item.name ? "active" : ""}
                    data-mobile-hidden={!mobilePrimaryPages.includes(item.name) ? "true" : undefined}
                    aria-current={activePage === item.name ? "page" : undefined}
                    onClick={() => selectPage(item.name)}
                >
                    <span><RyvoIcon name={item.icon} /></span> {item.name}
                </button>
            ))}
            <button
                type="button"
                className={`customer-more-button ${moreMenuItems.some((item) => item.name === activePage) ? "active" : ""}`}
                aria-expanded={mobileMenuOpen}
                aria-controls="customer-more-menu"
                onClick={() => setMobileMenuOpen((isOpen) => !isOpen)}
            >
                <span><RyvoIcon name="settings" /></span><small>More</small>
            </button>
        </nav>
        {mobileMenuOpen && (
            <div className="customer-more-menu" id="customer-more-menu" aria-label="More customer pages">
                <div className="customer-more-menu-heading">
                    <b>More</b>
                    <button type="button" aria-label="Close menu" onClick={() => setMobileMenuOpen(false)}>×</button>
                </div>
                {moreMenuItems.map((item) => (
                    <button
                        type="button"
                        key={item.name}
                        className={activePage === item.name ? "active" : ""}
                        onClick={() => selectPage(item.name)}
                    >
                        <RyvoIcon name={item.icon} /><span>{item.name}</span>
                    </button>
                ))}
                <button type="button" className="customer-more-signout" onClick={onLogout}>
                    <span aria-hidden="true">↪</span> Sign out
                </button>
            </div>
        )}
        <button type="button" className="customer-sidebar-logout" onClick={onLogout}>Log out</button>
    </aside>

        <main className="passenger-main">
          <header className="passenger-dashboard-header">
            <div>
              <p>RYVO CUSTOMER / {activePage.toUpperCase()}</p>
              <h1>{activePage === "Dashboard" ? "Your journeys" : activePage}</h1>
            </div>
            <div className="passenger-header-profile">
              <span className="passenger-header-avatar" aria-hidden="true">
                {(passenger?.name || "C").slice(0, 1).toUpperCase()}
              </span>
              <div>
                <h4>{passenger?.name || "Customer"}</h4>
                <p>Customer</p>
              </div>
            </div>
          </header>

           {activePage === "Book a Ride" ? (
            renderBookRide()
                ) : loading ? (
                    <p>Loading dashboard...</p>
                ) : error ? (
                    <p role="alert">{error}</p>
                ) : activePage === "Dashboard" ? (

            

            renderDashboard()

      

) : activePage === "My Bookings" ? (

    renderMyBookings()

) : activePage === "Booking History" ? (

    renderBookingHistory()

        ) : activePage === "Track My Ride" ? (

    renderTrackMyRide()

        ) : activePage === "Payments" ? (

    renderPayments()

        ) : activePage === "Help & Support" ? (

    renderSupport()

    ) : activePage === "Settings" ? (

    renderSettings()

    ) : (

            <div className="passenger-content-card">
                <h2>{activePage}</h2>
                <p>This section is not available yet.</p>
            </div>

            )}

        </main>

        </div>

    );

    }

    export default PassengerDashboard;