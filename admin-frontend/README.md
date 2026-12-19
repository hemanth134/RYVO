# LHB Admin Dashboard

Responsive administrator website for the shared LHB Flask API.

## Unified local development

From `frontend/`:

```powershell
npm run dev
```

The unified server hosts the private login at
`http://localhost:5177/admin/login` and the protected dashboard at
`http://localhost:5177/admin`. Unauthenticated requests to the dashboard route
redirect to private sign-in. The public Customer Website does not link to Admin.
The backend API remains shared at `http://127.0.0.1:5000/api`.

Provision Admin accounts only from a trusted backend terminal, with the
backend virtual environment activated:

```powershell
flask --app app create-admin
```

The command prompts for the account details and a hidden password. There is no
public Admin registration endpoint. Admin access tokens expire after eight
hours; logout revokes the active token in the backend.

## Connected backend features

The dashboard uses admin APIs for database-backed customer, driver, application
and ride statistics; driver application review and protected document viewing;
customer activation; ride status management; and customer complaints submitted
through the Customer portal. Admin JWTs are role-checked server-side, expire
after eight hours, and are revoked on logout.

The Payments page includes a persistent manual driver wallet ledger. Admins can
record a confirmed earning once for an assigned completed ride, review payout
requests, and mark payouts paid only after entering the external transfer
reference. Pending requests reserve driver funds.

No UPI/payment gateway is connected. Booking fare figures remain estimates,
and tax, commission, incentive, customer-payment, and automated payout
calculations remain unavailable until a provider and verified rules are
configured. Global platform controls also remain limited to existing APIs.
