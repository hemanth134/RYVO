# RYVO Driver Portal

This React portal is for RYVO drivers only. It connects to the existing Flask API on port 5000 and supports account signup/login, document submission, verification status, and the approved-driver dashboard. Customer and Driver portals share the logo asset at `passenger-frontend/public/ryvo-logo.jpeg` and visual tokens and reusable brand, button, card, and icon components from `shared/`.

## Unified local development

```powershell
cd C:\Users\hk317\Desktop\LHB_Project\frontend
npm run dev
```

Open `http://localhost:5177/driver`. The Driver Portal is served by the same
frontend server as the Customer Website and Admin Dashboard. The shared API
defaults to `http://127.0.0.1:5000/api`.

The approved-driver Wallet displays Admin-recorded earnings, paid payouts, and
pending payout requests. Drivers may request a manual payout from available
funds; a pending request reserves those funds until Admin review. The portal
does not estimate earnings from fares or collect bank/UPI payout details.

Configure `LHB_DOCUMENT_ENCRYPTION_KEY` in `backend/.env` before submitting an application. The backend encrypts licence numbers and uploaded verification documents at rest. Mobile OTP and an Aadhaar verification provider are not configured, so the portal uses the existing password login and does not request Aadhaar/PAN numbers.

Driver document review is managed through the private Admin Dashboard at
`/admin`; Admin access is not linked from the public Customer Website.
