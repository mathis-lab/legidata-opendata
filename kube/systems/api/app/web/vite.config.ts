import { defineConfig } from "vite";
import preact from "@preact/preset-vite";

// En dev (`npm run dev`), l'API tourne à côté : uv run uvicorn legidata_api.app:app --reload
export default defineConfig({
  plugins: [preact()],
  server: { proxy: { "/api": "http://localhost:8000" } },
  build: { outDir: "dist", emptyOutDir: true },
});
