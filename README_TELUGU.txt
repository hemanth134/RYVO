LHB WEBSITE - UNIFIED LOCAL DEVELOPMENT

The Customer Website, Driver Portal, and Admin Dashboard are served from one
frontend server. They use the existing Flask API and the database configured
for that backend. No database or portal source project is duplicated.

LOCAL ROUTES
  Customer Website: http://localhost:5177/customer
  Driver Portal:    http://localhost:5177/driver
  Admin Dashboard:  http://localhost:5177/admin
  Private Admin login: http://localhost:5177/admin/login

1) START THE BACKEND
Open PowerShell:
  cd C:\Users\hk317\Desktop\LHB_Project\backend
  .\venv\Scripts\Activate.ps1
  python app.py

The API listens on http://127.0.0.1:5000/api. It uses the existing DATABASE_URL
from backend/.env (currently configured for MySQL). The unified website does not
create a database or migrate existing records.

2) START THE UNIFIED WEBSITE
Open a second PowerShell terminal:
  cd C:\Users\hk317\Desktop\LHB_Project\frontend
  npm run dev

This starts one Vite server on port 5177 for all three portal routes.
To create the unified production build:
  npm run build

3) ADMIN ACCESS
Admin sign-in is private and is not linked from the public Customer Website.
Provision an Admin account only from a trusted backend terminal:
  cd C:\Users\hk317\Desktop\LHB_Project\backend
  .\venv\Scripts\Activate.ps1
  flask --app app create-admin

The command prompts for account details and a hidden password of at least
12 characters. Public Admin registration is not available. Admin access tokens
expire after eight hours and are revoked when signing out.

4) DRIVER DOCUMENT SECURITY
Set LHB_DOCUMENT_ENCRYPTION_KEY in backend/.env before submitting verification
applications. Documents and licence numbers are encrypted by the backend and
served only through authenticated API routes. Mobile OTP, email/SMS notices,
and an Aadhaar verification provider are not configured.

5) DRIVER WALLET AND PAYMENT LIMITATIONS
The shared database now includes an Admin-entered driver wallet ledger and
payout requests. Admins may record a verified earning once for an assigned,
completed ride. Drivers can request a payout from their available balance;
pending requests reserve that balance. An Admin must confirm an external
transfer with its reference before a payout is recorded as paid.

No UPI/payment gateway is connected. Booking fare figures remain estimates,
not payment or earning records. Tax, commission calculations, incentives, and
automated payments/payouts remain disabled until a provider and verified
business rules are configured. New wallet tables are created additively when
the backend starts; existing tables and records are not rewritten.

6) LIVE RIDE TRACKING (WEB PORTALS)
Live tracking is foreground-only in the current React driver portal; this is
not an Android APK and does not continue tracking after the browser is closed
or suspended. After accepting a ride, the driver opens the active ride card and
selects Start location sharing, then grants browser location permission. Use
HTTPS outside localhost. The passenger follows updates from Track My Ride.

Copy frontend/.env.example to frontend/.env and set
VITE_GOOGLE_MAPS_BROWSER_API_KEY to a browser key restricted to your deployed
site referrers and the Maps JavaScript API. Keep GOOGLE_MAPS_SERVER_API_KEY in
backend/.env restricted to server-side Places and Routes API access. ETA and
remaining distance are recalculated every 30 seconds through Routes API.

For production Socket.IO, configure the reverse proxy to forward /socket.io/
WebSocket upgrades and run one threaded Gunicorn worker, for example:
  gunicorn --worker-class gthread --workers 1 --threads 100 app:app
Set FRONTEND_ORIGINS to the exact deployed portal origins.

Never share or commit .env secrets. Use HTTPS, rate limits, secure production
secret management, and a security review before deployment.
