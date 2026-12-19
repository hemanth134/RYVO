import React, { useState } from "react";
import "./PassengerRegister.css";
import { API_URL, parseApiResponse } from "../api";
import {
    RyvoAuthLayout,
    RyvoBrand,
    RyvoButton
} from "../../../shared/RyvoDesignSystem.jsx";

function PassengerRegister({ onBackToLogin }) {

    const [formData, setFormData] = useState({
        name: "",
        phone: "",
        email: "",
        password: "",
        confirmPassword: ""
    });

    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");

    const handleChange = (e) => {
        setFormData({
            ...formData,
            [e.target.name]: e.target.value
        });
    };

    const handleRegister = async (e) => {
        e.preventDefault();

        setError("");
        setSuccess("");

        if (formData.password !== formData.confirmPassword) {
            setError("Passwords do not match.");
            return;
        }

        if (!/^\d{10}$/.test(formData.phone)) {
            setError("Enter a valid 10-digit phone number.");
            return;
        }

        setLoading(true);

        try {
            const response = await fetch(
                `${API_URL}/passenger/register`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        name: formData.name,
                        phone: formData.phone,
                        email: formData.email,
                        password: formData.password
                    })
                }
            );

            const data = await parseApiResponse(response);

            if (!response.ok) {
                throw new Error(
                    data.message || data.msg || "Registration failed."
                );
            }

            setSuccess("Registration successful! Please login.");

            setFormData({
                name: "",
                phone: "",
                email: "",
                password: "",
                confirmPassword: ""
            });

        } catch (err) {
            setError(err.message || "Unable to connect to server.");
        } finally {
            setLoading(false);
        }
    };

    return (
        <RyvoAuthLayout
            className="ryvo-customer"
            portalLabel="CUSTOMER PORTAL"
            headline="Your next ride."
            emphasis="Your way."
            description="Create your account to book a ride and keep your journey details close at hand."
            points={[
                "Choose the vehicle that fits your trip",
                "Follow your booking status in one place",
                "Find your journey details whenever you need them"
            ]}
        >

            <div className="passenger-register-card ryvo-auth-card">

                <div className="passenger-register-brand">
                    <RyvoBrand portalLabel="CUSTOMER PORTAL" compact />
                </div>

                <div className="passenger-register-heading">
                    <h2>Create Account</h2>
                    <p>Register now and start your next journey with RYVO.</p>
                </div>

                {error && (
                    <div className="passenger-register-error">
                        {error}
                    </div>
                )}

                {success && (
                    <div className="passenger-register-success">
                        {success}
                    </div>
                )}

                <form onSubmit={handleRegister}>

                    <div className="passenger-register-input">
                        <label>Full Name</label>
                        <input
                            type="text"
                            name="name"
                            placeholder="Enter your full name"
                            value={formData.name}
                            onChange={handleChange}
                            required
                        />
                    </div>

                    <div className="passenger-register-input">
                        <label>Phone Number</label>
                        <input
                            type="tel"
                            name="phone"
                            placeholder="Enter 10-digit phone number"
                            value={formData.phone}
                            onChange={handleChange}
                            maxLength="10"
                            required
                        />
                    </div>

                    <div className="passenger-register-input">
                        <label>Email Address</label>
                        <input
                            type="email"
                            name="email"
                            placeholder="Enter your email"
                            value={formData.email}
                            onChange={handleChange}
                            required
                        />
                    </div>

                    <div className="passenger-register-input">
                        <label>Password</label>
                        <input
                            type="password"
                            name="password"
                            placeholder="Create password"
                            value={formData.password}
                            onChange={handleChange}
                            required
                        />
                    </div>

                    <div className="passenger-register-input">
                        <label>Confirm Password</label>
                        <input
                            type="password"
                            name="confirmPassword"
                            placeholder="Confirm your password"
                            value={formData.confirmPassword}
                            onChange={handleChange}
                            required
                        />
                    </div>

                    <RyvoButton
                        type="submit"
                        className="passenger-register-button"
                        disabled={loading}
                    >
                        {loading ? "Creating Account..." : "Create Account"}
                    </RyvoButton>

                </form>

                <div className="passenger-register-footer">
                    <p>
                        Already have an account?
                        <button
                            type="button"
                            onClick={onBackToLogin}
                        >
                            Login
                        </button>
                    </p>
                </div>

            </div>

        </RyvoAuthLayout>
    );
}

export default PassengerRegister;