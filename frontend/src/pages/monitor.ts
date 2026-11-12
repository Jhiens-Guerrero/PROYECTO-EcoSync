/**
 * Monitoreo de rutas activas para el Supervisor de Operaciones (RF-023).
 *
 * La ERS pide seguimiento "en tiempo real". Se resuelve con un refresco
 * periódico del endpoint en lugar de WebSockets: el proyecto no incorpora
 * ninguna tecnología de mensajería en tiempo real y añadirla por una tabla de
 * progreso no se justifica. El intervalo se puede desactivar desde la propia
 * página para no consumir cuota cuando nadie la está mirando.
 */
import { api } from "../api";
import { requireRole } from "../auth";
import type { RouteSummary } from "../types";
import { byId, el, renderNavbar, setBusy, showAlert } from "../ui";

requireRole("SUPERVISOR", "COORDINADOR", "ADMIN");
renderNavbar("monitor.html");

const REFRESH_MS = 30_000;

const message = byId<HTMLElement>("message");
const tbody = byId<HTMLTableSectionElement>("routes");
const refreshButton = byId<HTMLButtonElement>("refresh");
const autoRefresh = byId<HTMLInputElement>("autoRefresh");

let timer: number | undefined;

const STATUS_VARIANT: Record<string, string> = {
  GENERADA: "text-bg-secondary",
  EN_CURSO: "text-bg-warning",
  COMPLETADA: "text-bg-success",
};

function progressBar(percent: number): HTMLElement {
  const bar = el("div", {
    className: "progress",
    attrs: {
      role: "progressbar",
      "aria-label": "Avance de la ruta",
      "aria-valuenow": percent.toFixed(0),
      "aria-valuemin": "0",
      "aria-valuemax": "100",
      style: "height: 1.1rem; min-width: 7rem",
    },
  });
  bar.append(
    el("div", {
      className: `progress-bar ${percent >= 100 ? "bg-success" : "bg-warning text-dark"}`,
      text: `${percent.toFixed(0)} %`,
      attrs: { style: `width: ${Math.max(percent, 8).toFixed(1)}%` },
    }),
  );
  return bar;
}

function row(route: RouteSummary): HTMLTableRowElement {
  return el(
    "tr",
    {},
    el("td", { className: "fw-bold", text: `#${route.id}` }),
    el("td", { text: route.driver_name ?? `Conductor ${route.driver_id}` }),
    el("td", { text: route.service_date }),
    el(
      "td",
      {},
      el("span", {
        className: `badge ${STATUS_VARIANT[route.status] ?? "text-bg-secondary"}`,
        text: route.status,
      }),
    ),
    el("td", {}, progressBar(route.progress_percent)),
    el("td", { text: `${route.pending_stops} de ${route.stops_count}` }),
    el("td", { text: `${(route.total_distance_m / 1000).toFixed(2)} km` }),
  );
}

function renderSummary(routes: RouteSummary[]): void {
  const pending = routes.reduce((sum, r) => sum + r.pending_stops, 0);
  const total = routes.reduce((sum, r) => sum + r.stops_count, 0);
  const done = routes.reduce((sum, r) => sum + r.completed_stops, 0);

  byId("activeCount").textContent = String(routes.length);
  byId("pendingCount").textContent = String(pending);
  byId("globalProgress").textContent = total > 0 ? `${((done / total) * 100).toFixed(0)} %` : "—";
  byId("updated").textContent = `Actualizado a las ${new Date().toLocaleTimeString("es-PE")}`;
}

async function load(): Promise<void> {
  setBusy(refreshButton, true);
  try {
    const routes = await api.activeRoutes();
    renderSummary(routes);
    tbody.replaceChildren(
      ...(routes.length
        ? routes.map(row)
        : [
            el(
              "tr",
              {},
              el("td", {
                className: "text-center text-muted",
                text: "No hay rutas en curso en este momento.",
                attrs: { colspan: "7" },
              }),
            ),
          ]),
    );
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(refreshButton, false);
  }
}

function applyAutoRefresh(): void {
  if (timer !== undefined) {
    window.clearInterval(timer);
    timer = undefined;
  }
  if (autoRefresh.checked) {
    timer = window.setInterval(() => void load(), REFRESH_MS);
  }
}

autoRefresh.addEventListener("change", applyAutoRefresh);
refreshButton.addEventListener("click", () => void load());

applyAutoRefresh();
void load();
