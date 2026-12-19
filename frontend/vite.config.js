import path from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const configDirectory = path.dirname(fileURLToPath(import.meta.url));
const projectRoot = path.resolve(configDirectory, "..");
const passengerPublicDirectory = path.join(
  projectRoot,
  "passenger-frontend",
  "public"
);

function portalEntryMiddleware() {
  function rewritePortalEntry(request, response, next) {
    const requestUrl = request.url || "/";
    const queryIndex = requestUrl.indexOf("?");
    const pathname = queryIndex === -1
      ? requestUrl
      : requestUrl.slice(0, queryIndex);
    const search = queryIndex === -1 ? "" : requestUrl.slice(queryIndex);
    let entry;

    if (pathname === "/") {
      response.statusCode = 302;
      response.setHeader("Location", "/customer");
      response.end();
      return;
    }

    if (
      /^\/admin(?:\/|$)/.test(pathname)
      || /^\/secure-admin-login(?:\/|$)/.test(pathname)
      || /^\/admin-dashboard(?:\/|$)/.test(pathname)
    ) {
      entry = "/admin-frontend/index.html";
    } else if (/^\/customer(?:\/|$)/.test(pathname)) {
      entry = "/passenger-frontend/index.html";
    } else if (/^\/driver(?:\/|$)/.test(pathname)) {
      entry = "/driver-frontend/index.html";
    }

    if (entry) request.url = `${entry}${search}`;
    next();
  }

  return {
    name: "lhb-portal-entry-routes",
    configureServer(server) {
      server.middlewares.use(rewritePortalEntry);
    },
    configurePreviewServer(server) {
      server.middlewares.use(rewritePortalEntry);
    }
  };
}

export default defineConfig({
  root: projectRoot,
  envDir: configDirectory,
  plugins: [react(), portalEntryMiddleware()],
  publicDir: passengerPublicDirectory,
  resolve: {
    alias: [
      {
        find: /^react$/,
        replacement: path.join(configDirectory, "node_modules", "react", "index.js")
      },
      {
        find: /^react\/(.+)$/,
        replacement: `${path.join(configDirectory, "node_modules", "react")}/$1`
      },
      {
        find: /^react-dom$/,
        replacement: path.join(configDirectory, "node_modules", "react-dom", "index.js")
      },
      {
        find: /^react-dom\/(.+)$/,
        replacement: `${path.join(configDirectory, "node_modules", "react-dom")}/$1`
      }
    ],
    dedupe: ["react", "react-dom"]
  },
  optimizeDeps: {
    force: true,
    include: [
      "react",
      "react-dom/client",
      "react/jsx-dev-runtime",
      "react/jsx-runtime"
    ]
  },
  server: {
    host: "localhost",
    port: 5177,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:5000",
        changeOrigin: true
      },
      "/socket.io": {
        target: "http://127.0.0.1:5000",
        changeOrigin: true,
        ws: true
      }
    }
  },
  preview: {
    host: "localhost",
    port: 5177,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:5000",
        changeOrigin: true
      },
      "/socket.io": {
        target: "http://127.0.0.1:5000",
        changeOrigin: true,
        ws: true
      }
    }
  },
  build: {
    outDir: path.join(configDirectory, "dist"),
    emptyOutDir: true,
    rollupOptions: {
      input: {
        index: path.join(configDirectory, "index.html"),
        admin: path.join(projectRoot, "admin-frontend", "index.html"),
        customer: path.join(projectRoot, "passenger-frontend", "index.html"),
        driver: path.join(projectRoot, "driver-frontend", "index.html")
      }
    }
  }
});