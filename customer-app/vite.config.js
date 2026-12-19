import path from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const configDirectory = path.dirname(fileURLToPath(import.meta.url));
const projectRoot = path.resolve(configDirectory, "..");
const appModules = path.join(configDirectory, "node_modules");

export default defineConfig({
  root: configDirectory,
  envDir: configDirectory,
  base: "./",
  plugins: [react()],
  resolve: {
    alias: [
      {
        find: /^react$/,
        replacement: path.join(appModules, "react", "index.js")
      },
      {
        find: /^react\/(.+)$/,
        replacement: `${path.join(appModules, "react")}/$1`
      },
      {
        find: /^react-dom$/,
        replacement: path.join(appModules, "react-dom", "index.js")
      },
      {
        find: /^react-dom\/(.+)$/,
        replacement: `${path.join(appModules, "react-dom")}/$1`
      },
      {
        find: /^socket.io-client$/,
        replacement: path.join(appModules, "socket.io-client", "build", "esm", "index.js")
      }
    ],
    dedupe: ["react", "react-dom"]
  },
  optimizeDeps: {
    include: ["react", "react-dom/client", "socket.io-client"]
  },
  server: {
    host: "0.0.0.0",
    port: 5179,
    strictPort: true,
    fs: {
      allow: [projectRoot]
    }
  },
  build: {
    outDir: path.join(configDirectory, "dist"),
    emptyOutDir: true
  }
});
