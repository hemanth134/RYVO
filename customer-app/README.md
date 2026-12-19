# RYVO Customer App

The Android customer app wraps the existing RYVO customer React experience.
It contains customer booking, profile, support, and ride-tracking screens only;
the driver and admin portals are not included. Customer authentication tokens
are stored with Android's secure storage plugin instead of WebView local
storage.

## Configure

1. Install Node.js 24 or newer and Android Studio with the Android SDK.
2. From this directory, install dependencies:

   ```powershell
   npm install
   ```

3. Copy `.env.example` to `.env`. Set:
   - `VITE_API_URL` to the deployed Flask API base URL ending in `/api`.
   - `VITE_GOOGLE_MAPS_BROWSER_API_KEY` to a browser key with Maps JavaScript
     API access, restricted to the app's `https://localhost` WebView origin and
     the required website origins.
4. Add `https://localhost` to the existing comma-separated
   `FRONTEND_ORIGINS` on the Flask server. Preserve any origins already used by
   the web portals. The API and Socket.IO endpoint must be reachable over HTTPS
   and accept the app's origin.

Do not put server-side Google keys, Flask secrets, or database credentials in
the app's `.env`. Values prefixed with `VITE_` are included in the client build.

## Run and build

Build the customer web bundle and sync native plugins:

```powershell
npm run cap:sync
```

Create a debug APK:

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
npm run android:debug
```

Install it on a connected Android device with USB debugging enabled:

```powershell
adb install -r android\app\build\outputs\apk\debug\app-debug.apk
```

The customer-only web preview can be started with `npm run dev`. The separate
customer app's native Android wrapper should be used for testing secure token
storage, the system back button, map rendering, location permissions, and
Socket.IO.

## Deployment readiness

`npm run android:release` builds an unsigned Android App Bundle. Sign the bundle
with a release keystore in Android Studio or through a protected CI signing
configuration; never commit keystores or passwords. Before publishing, verify
production API availability, Google Maps key restrictions and billing, backend
CORS/Socket.IO origins, authentication and logout, live tracking, and the app
on supported physical Android devices. No production API host or signing
credentials are included in this project.
