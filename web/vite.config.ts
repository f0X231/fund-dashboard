/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// GitHub Pages serves the site from https://<user>.github.io/fund-dashboard/
export default defineConfig({
  base: "/fund-dashboard/",
  plugins: [react()],
  build: { chunkSizeWarningLimit: 900 },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});
