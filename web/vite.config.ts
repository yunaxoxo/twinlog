import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run build` writes into the Python package, where `drift ui` serves it.
// `npm run dev` proxies the JSON API to a running `drift ui`.
export default defineConfig({
  plugins: [react()],
  base: "./",
  build: { outDir: "../drift/ui/static", emptyOutDir: true, assetsInlineLimit: 0 },
  server: { port: 5174, proxy: { "/api": "http://127.0.0.1:8766" } },
});
