import { api } from "../api";
import { requireRole } from "../auth";
import { byId, renderNavbar, setBusy, showAlert } from "../ui";

requireRole("CIUDADANO");
renderNavbar("reports.html");

const form = byId<HTMLFormElement>("wasteForm");
const message = byId<HTMLElement>("message");
const submit = byId<HTMLButtonElement>("submit");
const lat = byId<HTMLInputElement>("lat");
const lon = byId<HTMLInputElement>("lon");
const gps = byId<HTMLButtonElement>("gps");

gps.addEventListener("click", () => {
  if (!("geolocation" in navigator)) {
    showAlert(message, "Tu navegador no soporta geolocalización.", "warning");
    return;
  }
  gps.textContent = "Obteniendo ubicación…";
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      lat.value = pos.coords.latitude.toFixed(6);
      lon.value = pos.coords.longitude.toFixed(6);
      gps.textContent = "Coordenadas capturadas ✓";
    },
    (err) => {
      gps.textContent = "Capturar coordenadas GPS";
      showAlert(message, `No se pudo obtener la ubicación: ${err.message}`, "warning");
    },
    { enableHighAccuracy: true },
  );
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!form.checkValidity()) {
    form.classList.add("was-validated");
    return;
  }
  setBusy(submit, true);
  try {
    await api.createWasteReport({
      description: byId<HTMLTextAreaElement>("desc").value.trim(),
      photo_evidence_url: byId<HTMLInputElement>("photo").value.trim(),
      address_reference: byId<HTMLInputElement>("ref").value.trim(),
      latitude: Number(lat.value),
      longitude: Number(lon.value),
    });
    showAlert(message, "¡Denuncia registrada correctamente!");
    form.reset();
    form.classList.remove("was-validated");
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(submit, false);
  }
});
