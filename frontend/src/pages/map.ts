import L from "leaflet";
import "leaflet/dist/leaflet.css";

import { api } from "../api";
import { getSession } from "../auth";
import type { Container } from "../types";
import { byId, el, renderNavbar, setBusy, showAlert } from "../ui";

renderNavbar("map.html");

const map = L.map("map").setView([-12.033, -77.029], 14);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "&copy; OpenStreetMap contributors",
}).addTo(map);
const markers = L.layerGroup().addTo(map);

const message = byId<HTMLElement>("message");
const selectedInput = byId<HTMLInputElement>("selected");
const reportButton = byId<HTMLButtonElement>("reportButton");
const session = getSession();
let selected: Container | null = null;

if (!session) {
  byId<HTMLElement>("loginHint").classList.remove("d-none");
  reportButton.disabled = true;
}

function popupFor(container: Container): HTMLElement {
  const box = el(
    "div",
    {},
    el("strong", { text: container.name }),
    el("p", { className: "mb-1", text: container.address }),
    el("p", { className: "mb-1", text: `Estado: ${container.status}` }),
    el("p", { className: "mb-1", text: `Reportes: ${container.current_reports_count}` }),
  );
  if (container.status === "DISPONIBLE") {
    const choose = el("button", { className: "btn btn-sm btn-eco", text: "Seleccionar" });
    choose.addEventListener("click", () => {
      selected = container;
      selectedInput.value = `${container.code} — ${container.name}`;
    });
    box.append(choose);
  }
  return box;
}

async function loadContainers(): Promise<void> {
  try {
    const active = (await api.containers()).filter((c) => c.status !== "INACTIVO");
    markers.clearLayers();
    selected = null;
    selectedInput.value = "";

    byId("total").textContent = String(active.length);
    byId("available").textContent = String(active.filter((c) => c.status === "DISPONIBLE").length);
    byId("full").textContent = String(active.filter((c) => c.status === "LLENO").length);

    const bounds: L.LatLngTuple[] = [];
    for (const c of active) {
      L.circleMarker([c.latitude, c.longitude], {
        radius: 10,
        color: "#fff",
        weight: 2,
        fillColor: c.status === "LLENO" ? "#e11d48" : "#059669",
        fillOpacity: 0.95,
      })
        .bindPopup(popupFor(c))
        .addTo(markers);
      bounds.push([c.latitude, c.longitude]);
    }
    if (bounds.length) map.fitBounds(bounds, { padding: [35, 35], maxZoom: 15 });
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  }
}

byId("reportForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!selected) {
    showAlert(message, "Selecciona primero un contenedor disponible en el mapa.", "warning");
    return;
  }
  setBusy(reportButton, true);
  try {
    const r = await api.reportFull(selected.id);
    await loadContainers();
    showAlert(
      message,
      `Reporte registrado en ${r.container_code}: ${r.reports_registered}/${r.threshold_required}. Estado: ${r.current_status}`,
    );
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(reportButton, !session);
  }
});

byId("refresh").addEventListener("click", () => void loadContainers());
void loadContainers();
