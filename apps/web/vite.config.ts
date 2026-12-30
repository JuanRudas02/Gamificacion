/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react-swc";
import path from "path";

// En desarrollo la web y Django comparten origen gracias a este proxy, igual que en Vercel.
// Se conserva la cabecera Host para que la verificación CSRF de Django vea el mismo origen.
const apiProxy = { "/api": { target: process.env.API_PROXY ?? "http://localhost:8000", changeOrigin: false } };

export default defineConfig({
  server: { host: "::", port: 5173, proxy: apiProxy },
  preview: { proxy: apiProxy },
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
  build: {
    target: "es2020",
    rollupOptions: {
      output: {
        manualChunks: {
          react: ["react", "react-dom", "react-router-dom"],
          query: ["@tanstack/react-query"],
          motion: ["framer-motion"],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
