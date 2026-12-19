# RYVO Customer Website

The RYVO Customer Website is served with the RYVO Driver Portal and Admin
Dashboard by the unified frontend server. Its shared visual tokens and reusable
brand, button, card, and icon components are maintained in `shared/`. The
RYVO logo used across the portals is `passenger-frontend/public/ryvo-logo.jpeg`.

From `frontend/`:

```powershell
npm run dev
```

Open `http://localhost:5177/customer`. The website uses the shared Flask API
through the frontend server's `/api` proxy. Customer sessions are verified by
the backend and cannot be used to access Driver or Admin APIs. The public
Customer Website does not link to Admin sign-in.
