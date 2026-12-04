import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In local dev the Vite server proxies /api to the FastAPI backend on :8000.
// In Docker, nginx does the same proxying, so the built app also talks to
// the backend on the same origin.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
    },
  },
});
