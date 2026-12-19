import { useState } from "react";
import "./PassengerLogin.css";
import { API_URL, parseApiResponse } from "../api";
import { setPassengerToken } from "../authStorage";
import { activateRole } from "../../../shared/roleSession.js";
import {
    RyvoAuthLayout,
    RyvoBrand,
    RyvoButton
} from "../../../shared/RyvoDesignSystem.jsx";

function PassengerLogin({ onLogin, onRegister }) {

    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [showPassword, setShowPassword] = useState(false);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    // Forgot Password States
    const [forgotMode, setForgotMode] = useState(false);
    const [otpSent, setOtpSent] = useState(false);
    const [otp, setOtp] = useState("");
    const [newPassword, setNewPassword] = useState("");
    const [confirmPassword, setConfirmPassword] = useState("");
    const [success, setSuccess] = useState("");
    const [showNewPassword, setShowNewPassword] = useState(false);

    // =================================
    // LOGIN
    // =================================

    const handleLogin = async (e) => {
        e.preventDefault();

        setError("");
        setLoading(true);

        try {

            const response = await fetch(
                `${API_URL}/passenger/login`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        email: email,
                        password: password
                    })
                }
            );

            const data = await parseApiResponse(response);

            if (!response.ok) {
                throw new Error(data.message || data.msg || "Login failed.");
            }

            const token = data.access_token || data.token;
            const passengerData = data.passenger;

            if (!token || !passengerData) {
                throw new Error("Invalid login response from server.");
            }

            await setPassengerToken(token);
            activateRole("CUSTOMER");

            onLogin(passengerData);

        } catch (err) {

            setError(err.message || "Unable to connect to server.");

        } finally {

            setLoading(false);

        }
    };

    // =================================
    // REQUEST OTP
    // =================================

    const handleForgotPassword = async (e) => {
        e.preventDefault();

        setError("");
        setSuccess("");
        setLoading(true);

        try {

            const response = await fetch(
                `${API_URL}/passenger/forgot-password`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        email: email
                    })
                }
            );

            const data = await parseApiResponse(response);

            if (!response.ok) {
                throw new Error(data.message || "Unable to send OTP.");
            }

            setOtpSent(true);
            setSuccess(
                data.message || "If this email is registered, an OTP will be sent."
            );

        } catch (err) {

            setError(err.message || "Unable to send OTP.");

        } finally {

            setLoading(false);

        }
    };

    // =================================
    // RESET PASSWORD
    // =================================

    const handleResetPassword = async (e) => {
        e.preventDefault();

        setError("");
        setSuccess("");

        if (newPassword.length < 8) {
            setError("Password must be at least 8 characters.");
            return;
        }

        if (newPassword !== confirmPassword) {
            setError("Passwords do not match.");
            return;
        }

        setLoading(true);

        try {

            const response = await fetch(
                `${API_URL}/passenger/reset-password`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        email: email,
                        otp: otp,
                        new_password: newPassword
                    })
                }
            );

            const data = await parseApiResponse(response);

            if (!response.ok) {
                throw new Error(data.message || "Password reset failed.");
            }

            setSuccess(
                "Password reset successful! Please login with your new password."
            );

            setOtpSent(false);
            setForgotMode(false);
            setPassword("");
            setOtp("");
            setNewPassword("");
            setConfirmPassword("");

        } catch (err) {

            setError(err.message || "Unable to reset password.");

        } finally {

            setLoading(false);

        }
    };

    // =================================
    // BACK TO LOGIN
    // =================================

    const backToLogin = () => {

        setForgotMode(false);
        setOtpSent(false);
        setOtp("");
        setNewPassword("");
        setConfirmPassword("");
        setError("");
        setSuccess("");

    };

    // =================================
    // UI
    // =================================

    return (

        <RyvoAuthLayout
            className="ryvo-customer"
            portalLabel="CUSTOMER PORTAL"
            headline="Your next ride."
            emphasis="Your way."
            description="Choose a ride, keep your plans in view, and make every journey feel simpler."
            points={[
                "Choose the vehicle that fits your trip",
                "Follow your booking status in one place",
                "Find your journey details whenever you need them"
            ]}
        >

            <div className="passenger-login-card ryvo-auth-card">

                <div className="passenger-login-brand">
                    <RyvoBrand portalLabel="CUSTOMER PORTAL" compact />
                </div>

                {/* FORGOT PASSWORD SCREEN */}

                {forgotMode ? (

                    <>

                        <div className="passenger-login-heading">

                            <h2>Reset Password</h2>

                            <p>
                                {otpSent
                                    ? "Enter the OTP sent to your registered email."
                                    : "Enter your registered email to receive an OTP."}
                            </p>

                        </div>

                        {error && (
                            <div className="passenger-login-error">
                                {error}
                            </div>
                        )}

                        {success && (
                            <div className="passenger-login-success">
                                {success}
                            </div>
                        )}

                        {!otpSent ? (

                            <form onSubmit={handleForgotPassword}>

                                <div className="passenger-login-input-group">

                                    <label>Email Address</label>

                                    <input
                                        type="email"
                                        placeholder="Enter your registered email"
                                        value={email}
                                        onChange={(e) => setEmail(e.target.value)}
                                        required
                                    />

                                </div>

                                <RyvoButton
                                    type="submit"
                                    className="passenger-login-button"
                                    disabled={loading}
                                >
                                    {loading ? "Sending OTP..." : "Send OTP"}
                                </RyvoButton>

                            </form>

                        ) : (

                            <form onSubmit={handleResetPassword}>

                                <div className="passenger-login-input-group">

                                    <label>Email Address</label>

                                    <input
                                        type="email"
                                        value={email}
                                        readOnly
                                    />

                                </div>

                                <div className="passenger-login-input-group">

                                    <label>6-Digit OTP</label>

                                    <input
                                        type="text"
                                        placeholder="Enter OTP"
                                        value={otp}
                                        onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))}
                                        maxLength="6"
                                        required
                                    />

                                </div>

                                <div className="passenger-login-input-group">

                                    <label>New Password</label>

                                    <div className="passenger-password-wrapper">

                                        <input
                                            type={showNewPassword ? "text" : "password"}
                                            placeholder="Enter new password"
                                            value={newPassword}
                                            onChange={(e) => setNewPassword(e.target.value)}
                                            required
                                        />

                                        <button
                                            type="button"
                                            className="passenger-toggle-password"
                                            onClick={() => setShowNewPassword(!showNewPassword)}
                                        >
                                            {showNewPassword ? "Hide" : "Show"}
                                        </button>

                                    </div>

                                </div>

                                <div className="passenger-login-input-group">

                                    <label>Confirm New Password</label>

                                    <input
                                        type="password"
                                        placeholder="Confirm new password"
                                        value={confirmPassword}
                                        onChange={(e) => setConfirmPassword(e.target.value)}
                                        required
                                    />

                                </div>

                                <RyvoButton
                                    type="submit"
                                    className="passenger-login-button"
                                    disabled={loading}
                                >
                                    {loading ? "Resetting..." : "Reset Password"}
                                </RyvoButton>

                            </form>

                        )}

                        <div className="passenger-login-footer">

                            <button
                                type="button"
                                className="passenger-back-login"
                                onClick={backToLogin}
                            >
                                ← Back to Login
                            </button>

                        </div>

                    </>

                ) : (

                    /* NORMAL LOGIN SCREEN */

                    <>

                        <div className="passenger-login-heading">

                            <h2>Welcome Back!</h2>

                            <p>
                                Login to book and manage your rides.
                            </p>

                        </div>

                        {error && (
                            <div className="passenger-login-error">
                                {error}
                            </div>
                        )}

                        {success && (
                            <div className="passenger-login-success">
                                {success}
                            </div>
                        )}

                        <form onSubmit={handleLogin}>

                            <div className="passenger-login-input-group">

                                <label>Email Address</label>

                                <input
                                    type="email"
                                    placeholder="Enter your email"
                                    value={email}
                                    onChange={(e) => setEmail(e.target.value)}
                                    required
                                />

                            </div>

                            <div className="passenger-login-input-group">

                                <label>Password</label>

                                <div className="passenger-password-wrapper">

                                    <input
                                        type={showPassword ? "text" : "password"}
                                        placeholder="Enter your password"
                                        value={password}
                                        onChange={(e) => setPassword(e.target.value)}
                                        required
                                    />

                                    <button
                                        type="button"
                                        className="passenger-toggle-password"
                                        onClick={() => setShowPassword(!showPassword)}
                                    >
                                        {showPassword ? "Hide" : "Show"}
                                    </button>

                                </div>

                            </div>

                            <div className="passenger-login-options">

                                <label>
                                    <input type="checkbox" />
                                    Remember me
                                </label>

                                <button
                                    type="button"
                                    className="passenger-forgot-link"
                                    onClick={() => {
                                        setForgotMode(true);
                                    }}
                                >
                                    Forgot Password?
                                </button>

                            </div>

                            <RyvoButton type="submit" className="passenger-login-btn">
                                Login
                            </RyvoButton>

                        </form>

                        <div className="passenger-login-footer">

                            <p>
                                Don&apos;t have an account?{" "}
                                <button
                                    type="button"
                                    className="passenger-register-link"
                                    onClick={onRegister}
                                >
                                    Register
                                </button>
                            </p>

                        </div>

                    </>

                )}

            </div>

        </RyvoAuthLayout>

    );
}

export default PassengerLogin;
