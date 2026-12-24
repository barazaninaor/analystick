import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  base: process.env.BASE_PATH ?? "/",
  plugins: [react()],
  build: { chunkSizeWarningLimit: 800 },
  server: { port: 5180, strictPort: true, proxy: { "/api": "http://127.0.0.1:8010" } },
});
