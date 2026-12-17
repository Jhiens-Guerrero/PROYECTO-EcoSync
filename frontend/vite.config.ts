import { resolve } from "node:path";
import { defineConfig } from "vite";

const page = (name: string) => resolve(__dirname, `${name}.html`);

export default defineConfig({
  build: {
    rollupOptions: {
      input: {
        index: page("index"),
        register: page("register"),
        map: page("map"),
        reports: page("reports"),
        dropandgo: page("dropandgo"),
        admin: page("admin"),
        monitor: page("monitor"),
        route: page("route"),
        containers: page("containers"), // Integrante 1: gestión de contenedores (RF-021)
        plant: page("plant"), // Integrante 2
        wallet: page("wallet"), // Integrante 2
        staff: page("staff"), // Integrante 3: personal (RF-017, RF-022)
        catalog: page("catalog"), // Integrante 3: catálogo y canje (RF-006)
        dashboard: page("dashboard"), // Integrante 3: panel, catálogo y canjes (RF-019, RF-020)
        inbox: page("inbox"), // Integrante 3: bandeja de alertas (RF-012)
      },
    },
  },
  server: { port: 5173 },
});