/**
 * Vista del conductor: ruta optimizada del día (RF-009, RF-010, RF-011).
 *
 * Reutiliza las utilidades existentes (`api`, `ui`, `auth`) y Leaflet, que ya es
 * dependencia del proyecto. No introduce librerías nuevas.
 */
import L from "leaflet";
import "leaflet/dist/leaflet.css";

import { api, ApiError } from "../api";
import { requireRole } from "../auth";
import type { RouteDetail, RouteStop } from "../types";
import { byId, el, renderNavbar, setBusy, showAlert } from "../ui";

requireRole("CONDUCTOR");
renderNavbar("route.html");

const map = L.map("map").setView([-12.033, -77.029], 14);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "&copy; OpenStreetMap contributors",
}).addTo(map);
const layer = L.layerGroup().addTo(map);

const message = byId<HTMLElement>("message");
const generateButton = byId<HTMLButtonElement>("generate");
const refreshButton = byId<HTMLButtonElement>("refresh");
const tbody = byId<HTMLTableSectionElement>("stops");

let current: RouteDetail | null = null;

/** Marcador circular con el número de parada dibujado dentro. */
function numberedIcon(sequence: number, done: boolean): L.DivIcon {
  return L.divIcon({
    className: "",
    html:
      `<div style="width:28px;height:28px;border-radius:50%;` +
      `background:${done ? "#64748b" : "#059669"};color:#fff;border:2px solid #fff;` +
      `display:flex;align-items:center;justify-content:center;` +
      `font-weight:700;font-size:13px;box-shadow:0 1px 4px rgb(15 23 42 / 35%)">${sequence}</div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  });
}

function formatKm(meters: number): string {
  return `${(meters / 1000).toFixed(2)} km`;
}

function formatMinutes(minutes: number): string {
  const total = Math.round(minutes);
  const hours = Math.floor(total / 60);
  const rest = total % 60;
  return hours > 0 ? `${hours} h ${rest} min` : `${rest} min`;
}

function renderSummary(route: RouteDetail): void {
  byId("stopsCount").textContent = String(route.stops_count);
  byId("completedCount").textContent = String(route.completed_stops);
  byId("distance").textContent = formatKm(route.total_distance_m);
  byId("duration").textContent = formatMinutes(route.estimated_duration_min);
}

async function completeStop(stop: RouteStop, button: HTMLButtonElement): Promise<void> {
  if (!current) return;
  setBusy(button, true);
  try {
    const result = await api.completeStop(current.id, stop.id);
    showAlert(message, `${result.message} Quedan ${result.pending_stops} paradas.`);
    await loadRoute();
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
    setBusy(button, false);
  }
}

function stopRow(stop: RouteStop): HTMLTableRowElement {
  const done = stop.status === "VACIADO";
  const badge = el("span", {
    className: `badge ${done ? "text-bg-success" : "text-bg-secondary"}`,
    text: done ? "Vaciado" : "Pendiente",
  });

  const action = el("button", {
    className: "btn btn-sm btn-eco",
    text: done ? "Listo" : "Marcar vaciado",
  });
  action.disabled = done;
  action.addEventListener("click", () => void completeStop(stop, action));

  return el(
    "tr",
    {},
    el("td", { className: "fw-bold", text: String(stop.sequence) }),
    el("td", { text: `${stop.container_code} — ${stop.container_name}` }),
    el("td", { text: stop.address }),
    el("td", { text: formatKm(stop.distance_from_previous_m) }),
    el("td", { text: formatMinutes(stop.eta_minutes) }),
    el("td", {}, badge),
    el("td", {}, action),
  );
}

function renderStops(route: RouteDetail): void {
  if (!route.stops.length) {
    tbody.replaceChildren(
      el(
        "tr",
        {},
        el("td", {
          className: "text-center text-muted",
          text: "La ruta no tiene paradas.",
          attrs: { colspan: "7" },
        }),
      ),
    );
    return;
  }
  tbody.replaceChildren(...route.stops.map(stopRow));
}

async function drawMap(routeId: number): Promise<void> {
  const geojson = await api.routeGeoJSON(routeId);
  layer.clearLayers();
  const bounds: L.LatLngTuple[] = [];

  for (const feature of geojson.features) {
    const kind = feature.properties.kind;

    if (kind === "route") {
      const coordinates = feature.geometry.coordinates as [number, number][];
      const latlngs = coordinates.map(([lon, lat]) => [lat, lon] as L.LatLngTuple);
      L.polyline(latlngs, { color: "#047857", weight: 4, opacity: 0.75 }).addTo(layer);
      bounds.push(...latlngs);
      continue;
    }

    const [lon, lat] = feature.geometry.coordinates as [number, number];
    if (kind === "depot") {
      L.circleMarker([lat, lon], {
        radius: 9,
        color: "#fff",
        weight: 2,
        fillColor: "#1e293b",
        fillOpacity: 1,
      })
        .bindPopup(el("strong", { text: "Depósito municipal" }))
        .addTo(layer);
    } else {
      const sequence = Number(feature.properties.sequence);
      const done = feature.properties.status === "VACIADO";
      L.marker([lat, lon], { icon: numberedIcon(sequence, done) })
        .bindPopup(
          el(
            "div",
            {},
            el("strong", { text: `${sequence}. ${feature.properties.container_name}` }),
            el("p", { className: "mb-1", text: String(feature.properties.address) }),
            el("p", {
              className: "mb-0",
              text: `Llegada estimada: ${formatMinutes(Number(feature.properties.eta_minutes))}`,
            }),
          ),
        )
        .addTo(layer);
    }
    bounds.push([lat, lon]);
  }

  if (bounds.length) map.fitBounds(bounds, { padding: [35, 35], maxZoom: 15 });
}

async function loadRoute(): Promise<void> {
  try {
    current = await api.myRouteToday();
    if (!current) return;
    renderSummary(current);
    renderStops(current);
    await drawMap(current.id);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      current = null;
      showAlert(
        message,
        "Todavía no has generado la ruta de hoy. Pulsa «Obtener ruta del día».",
        "info",
      );
      return;
    }
    showAlert(message, (error as Error).message, "danger");
  }
}

generateButton.addEventListener("click", async () => {
  setBusy(generateButton, true);
  try {
    current = await api.generateDailyRoute();
    if (!current) return;
    showAlert(
      message,
      `Ruta generada con ${current.stops_count} paradas · ${formatKm(current.total_distance_m)}.`,
    );
    await loadRoute();
  } catch (error) {
    showAlert(message, (error as Error).message, "warning");
  } finally {
    setBusy(generateButton, false);
  }
});

refreshButton.addEventListener("click", () => void loadRoute());

/* Anuncio de llegada al sector (RF-012, emisión desde la ruta). */
const sectorInput = byId<HTMLInputElement>("sector");
const announceButton = byId<HTMLButtonElement>("announce");
const announceMessage = byId<HTMLElement>("announceMessage");

announceButton.addEventListener("click", async () => {
  const sector = sectorInput.value.trim();
  if (!sector) {
    showAlert(announceMessage, "Indica el sector que vas a visitar.", "warning");
    return;
  }
  setBusy(announceButton, true);
  try {
    const result = await api.announceArrival(sector);
    showAlert(announceMessage, result.message);
  } catch (error) {
    showAlert(announceMessage, (error as Error).message, "danger");
  } finally {
    setBusy(announceButton, false);
  }
});

void loadRoute();
