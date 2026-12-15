/**
 * Estación de validación del operario de planta (RF-014, RF-015, RF-016).
 *
 * Flujo: buscar el paquete por su código → revisar los datos del ciudadano →
 * registrar peso y material (o rechazar) → confirmar. La previsualización de
 * puntos usa el endpoint `/plant/quote`, que no persiste nada.
 */
import { api } from "../api";
import { requireRole } from "../auth";
import type { PackageLookup } from "../types";
import { byId, el, renderNavbar, setBusy, showAlert } from "../ui";

requireRole("OPERARIO", "ADMIN");
renderNavbar("plant.html");

const message = byId<HTMLElement>("message");
const lookupForm = byId<HTMLFormElement>("lookupForm");
const lookupBtn = byId<HTMLButtonElement>("lookupBtn");
const codeInput = byId<HTMLInputElement>("code");

const packagePanel = byId<HTMLElement>("packagePanel");
const validationPanel = byId<HTMLElement>("validationPanel");
const validateForm = byId<HTMLFormElement>("validateForm");
const validateBtn = byId<HTMLButtonElement>("validateBtn");

const weightInput = byId<HTMLInputElement>("weight");
const materialSelect = byId<HTMLSelectElement>("material");
const rejectedCheck = byId<HTMLInputElement>("rejected");
const reasonWrapper = byId<HTMLElement>("reasonWrapper");
const reasonInput = byId<HTMLInputElement>("reason");
const preview = byId<HTMLElement>("preview");

let currentPackage: PackageLookup | null = null;

function showPackage(pkg: PackageLookup): void {
  byId("pkgCitizen").textContent = `${pkg.citizen_name} (#${pkg.citizen_id})`;
  byId("pkgMaterial").textContent = pkg.material_type_declared;
  byId("pkgWeight").textContent = pkg.weight_range_declared;
  byId("pkgContainer").textContent = pkg.container_code;
  byId("pkgStatus").textContent = pkg.status;

  materialSelect.replaceChildren(
    ...pkg.available_materials.map((m) =>
      el("option", { text: m, attrs: { value: m } }),
    ),
  );
  // Preselecciona lo declarado por el ciudadano si sigue siendo un material válido.
  if (pkg.available_materials.includes(pkg.material_type_declared)) {
    materialSelect.value = pkg.material_type_declared;
  }

  packagePanel.classList.remove("d-none");
  validationPanel.classList.toggle("d-none", !pkg.can_be_validated);

  if (!pkg.can_be_validated) {
    showAlert(
      message,
      `Este paquete ya fue procesado (estado: ${pkg.status}). No admite una nueva validación.`,
      "warning",
    );
  }
}

function resetPanels(): void {
  currentPackage = null;
  packagePanel.classList.add("d-none");
  validationPanel.classList.add("d-none");
  validateForm.reset();
  reasonWrapper.classList.add("d-none");
  preview.textContent = "Puntos estimados: —";
}

/** Consulta el valor en puntos sin confirmar la validación. */
async function refreshPreview(): Promise<void> {
  const weight = Number(weightInput.value);
  const material = materialSelect.value;
  if (rejectedCheck.checked || !material || !Number.isFinite(weight) || weight <= 0) {
    preview.textContent = rejectedCheck.checked
      ? "Rechazado: 0 puntos"
      : "Puntos estimados: —";
    return;
  }
  try {
    const quote = await api.quotePoints(material, weight);
    preview.textContent = `Puntos estimados: ${quote.points} · CO₂ evitado: ${quote.co2_saved_kg} kg`;
  } catch {
    preview.textContent = "Puntos estimados: —";
  }
}

rejectedCheck.addEventListener("change", () => {
  const rejecting = rejectedCheck.checked;
  reasonWrapper.classList.toggle("d-none", !rejecting);
  weightInput.disabled = rejecting;
  materialSelect.disabled = rejecting;
  void refreshPreview();
});

weightInput.addEventListener("change", () => void refreshPreview());
materialSelect.addEventListener("change", () => void refreshPreview());

lookupForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = codeInput.value.trim().toUpperCase();
  if (!code) return;

  setBusy(lookupBtn, true);
  resetPanels();
  try {
    currentPackage = await api.lookupPackage(code);
    showPackage(currentPackage);
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(lookupBtn, false);
  }
});

validateForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentPackage) return;

  const rejecting = rejectedCheck.checked;
  if (rejecting && !reasonInput.value.trim()) {
    showAlert(message, "Indica el motivo del rechazo.", "warning");
    return;
  }
  if (!rejecting && (!weightInput.value || !materialSelect.value)) {
    showAlert(message, "Registra el peso real y el material confirmado.", "warning");
    return;
  }

  setBusy(validateBtn, true);
  try {
    const result = await api.validatePackage(currentPackage.package_code, {
      rejected: rejecting,
      weight_kg: rejecting ? null : Number(weightInput.value),
      material_type: rejecting ? null : materialSelect.value,
      rejection_reason: rejecting ? reasonInput.value.trim() : null,
    });

    showAlert(
      message,
      rejecting
        ? `Paquete ${result.package_code} rechazado. Se cerró el ciclo con 0 puntos, sin penalización para el ciudadano.`
        : `Paquete ${result.package_code} validado: ${result.points_awarded} puntos acreditados ` +
            `(${result.co2_saved_kg} kg de CO₂ evitados). Nuevo saldo: ${result.new_balance}.`,
    );
    resetPanels();
    codeInput.value = "";
    codeInput.focus();
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(validateBtn, false);
  }
});

codeInput.focus();
