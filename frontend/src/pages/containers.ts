/**
 * Gestión de contenedores (RF-021): alta, edición, desactivación y reactivación.
 *
 * Solo ADMIN y COORDINADOR (mismo criterio que la API: MANAGERS en containers/router.py).
 */
import L from "leaflet";
import "leaflet/dist/leaflet.css";

import { api, ApiError } from "../api";
import { requireRole } from "../auth";
import type { Container, ContainerInput } from "../types";
import { byId, el, renderNavbar, setBusy, showAlert } from "../ui";

requireRole("ADMIN", "COORDINADOR");
renderNavbar("containers.html");

const map = L.map("map").setView([-12.033, -77.029], 14);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "&copy; OpenStreetMap contributors",
}).addTo(map);
const markers = L.layerGroup().addTo(map);

const form = byId<HTMLFormElement>("containerForm");
const codeInput = byId<HTMLInputElement>("code");
const nameInput = byId<HTMLInputElement>("name");
const addressInput = byId<HTMLInputElement>("address");
const latitudeInput = byId<HTMLInputElement>("latitude");
const longitudeInput = byId<HTMLInputElement>("longitude");
const capacityInput = byId<HTMLInputElement>("capacity");
const saveButton = byId<HTMLButtonElement>("save");
const cancelButton = byId<HTMLButtonElement>("cancel");
const formTitle = byId<HTMLElement>("formTitle");
const message = byId<HTMLElement>("message");
const tbody = byId<HTMLTableSectionElement>("rows");

/** Id del contenedor que se está editando; null = alta. */
let editingId: number | null = null;

function badge(status: Container["status"]): HTMLElement {
  const styles: Record<Container["status"], { cls: string; text: string }> = {
    DISPONIBLE: { cls: "text-bg-success", text: "Disponible" },
    LLENO: { cls: "text-bg-danger", text: "Lleno" },
    INACTIVO: { cls: "text-bg-secondary", text: "Inactivo" },
  };
  const style = styles[status];
  return el("span", { className: `badge ${style.cls}`, text: style.text });
}

function markerColor(status: Container["status"]): string {
  if (status === "LLENO") return "#e11d48";
  if (status === "INACTIVO") return "#64748b";
  return "#059669";
}

function clearForm(): void {
  editingId = null;
  form.reset();
  capacityInput.value = "150";
  codeInput.disabled = false;
  formTitle.textContent = "Nuevo contenedor";
  cancelButton.classList.add("d-none");
  saveButton.textContent = "Guardar";
}

/** Carga un contenedor existente en el formulario para editarlo. El código no cambia. */
function fillForm(container: Container): void {
  editingId = container.id;
  codeInput.value = container.code;
  codeInput.disabled = true;
  nameInput.value = container.name;
  addressInput.value = container.address;
  latitudeInput.value = String(container.latitude);
  longitudeInput.value = String(container.longitude);
  capacityInput.value = String(container.capacity_kg);
  formTitle.textContent = `Editar ${container.code}`;
  cancelButton.classList.remove("d-none");
  saveButton.textContent = "Guardar cambios";
  showAlert(message, "Editando. Modifica los campos y guarda.", "info");
}

function readInput(): ContainerInput {
  return {
    name: nameInput.value.trim(),
    address: addressInput.value.trim(),
    latitude: Number(latitudeInput.value),
    longitude: Number(longitudeInput.value),
    capacity_kg: Number(capacityInput.value),
  };
}

function rowFor(container: Container): HTMLTableRowElement {
  const edit = el("button", { className: "btn btn-sm btn-outline-dark me-1", text: "Editar" });
  edit.disabled = container.status === "INACTIVO";
  edit.addEventListener("click", () => fillForm(container));

  const toggle =
    container.status === "INACTIVO"
      ? el("button", { className: "btn btn-sm btn-eco", text: "Reactivar" })
      : el("button", { className: "btn btn-sm btn-outline-danger", text: "Desactivar" });
  toggle.addEventListener("click", () => void toggleActive(container, toggle));

  return el(
    "tr",
    {},
    el("td", { className: "fw-bold", text: container.code }),
    el("td", { text: container.name }),
    el("td", {}, badge(container.status)),
    el("td", { text: String(container.current_reports_count) }),
    el("td", { className: "text-nowrap" }, edit, toggle),
  );
}

function render(containers: Container[]): void {
  markers.clearLayers();
  const bounds: L.LatLngTuple[] = [];
  for (const container of containers) {
    L.circleMarker([container.latitude, container.longitude], {
      radius: 9,
      color: "#fff",
      weight: 2,
      fillColor: markerColor(container.status),
      fillOpacity: 0.95,
    })
      .bindPopup(el("strong", { text: `${container.code} — ${container.name}` }))
      .on("click", () => fillForm(container))
      .addTo(markers);
    bounds.push([container.latitude, container.longitude]);
  }
  if (bounds.length) map.fitBounds(bounds, { padding: [35, 35], maxZoom: 15 });

  tbody.replaceChildren(
    ...(containers.length
      ? containers.map(rowFor)
      : [el("tr", {}, el("td", { className: "text-muted text-center", text: "Sin contenedores.", attrs: { colspan: "5" } }))]),
  );
}

async function load(): Promise<void> {
  try {
    render(await api.containers());
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  }
}

async function toggleActive(container: Container, button: HTMLButtonElement): Promise<void> {
  const reactivating = container.status === "INACTIVO";
  if (!reactivating && !window.confirm(`¿Desactivar ${container.code}? Dejará de aparecer en el mapa ciudadano.`)) {
    return;
  }
  setBusy(button, true);
  try {
    if (reactivating) {
      await api.reactivateContainer(container.id);
      showAlert(message, `${container.code} reactivado.`);
    } else {
      await api.deactivateContainer(container.id);
      showAlert(message, `${container.code} desactivado.`, "warning");
    }
    await load();
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(button, false);
  }
}

/* Clic en el mapa: copia las coordenadas al formulario. */
map.on("click", (event: L.LeafletMouseEvent) => {
  latitudeInput.value = event.latlng.lat.toFixed(6);
  longitudeInput.value = event.latlng.lng.toFixed(6);
});

cancelButton.addEventListener("click", () => {
  clearForm();
  message.replaceChildren();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!form.reportValidity()) return;
  setBusy(saveButton, true);
  try {
    if (editingId === null) {
      await api.createContainer({ ...readInput(), code: codeInput.value.trim() });
      showAlert(message, "Contenedor registrado.");
    } else {
      await api.updateContainer(editingId, readInput());
      showAlert(message, "Cambios guardados.");
    }
    clearForm();
    await load();
  } catch (error) {
    // 422 trae el detalle de validación (p. ej. fuera del Rímac o longitud excedida).
    showAlert(message, error instanceof ApiError ? error.message : (error as Error).message, "danger");
  } finally {
    setBusy(saveButton, false);
  }
});

void load();
