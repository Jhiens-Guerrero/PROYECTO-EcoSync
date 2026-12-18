import { api } from "../api";
import { requireRole } from "../auth";
import type { Policies } from "../types";
import { byId, el, renderNavbar, setBusy, showAlert } from "../ui";

requireRole("ADMIN");
renderNavbar("admin.html");

const message = byId<HTMLElement>("message");
const THRESHOLD_KEY = "DEFAULT_CONTAINER_REPORT_THRESHOLD";

function table(headers: string[], rows: HTMLElement[][]): HTMLTableElement {
  const head = el("tr", {}, ...headers.map((h) => el("th", { text: h })));
  const body = rows.map((cells) => el("tr", {}, ...cells.map((c) => el("td", {}, c))));
  return el("table", { className: "table table-sm table-striped mb-0" }, el("thead", {}, head), el("tbody", {}, ...body));
}

const text = (value: string | number): HTMLElement => el("span", { text: String(value) });

function renderPolicies(p: Policies): void {
  byId("params").replaceChildren(
    table(["Clave", "Valor", "Unidad"], p.system_parameters.map((x) => [text(x.param_key), text(x.param_value), text(x.unit)])),
  );
  byId("multipliers").replaceChildren(
    table(["Material", "Puntos/kg", "CO₂ evitado/kg"], p.material_multipliers.map((m) => [text(m.material_type), text(m.points_per_kg), text(m.co2_saved_per_kg)])),
  );
  const current = p.system_parameters.find((x) => x.param_key === THRESHOLD_KEY);
  if (current) byId<HTMLInputElement>("threshold").value = String(current.param_value);
}

async function load(): Promise<void> {
  try {
    // La gestión del personal vive en staff.html (Integrante 3, RF-017 / RF-022).
    renderPolicies(await api.policies());
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  }
}

async function guarded(button: HTMLButtonElement, action: () => Promise<string>): Promise<void> {
  setBusy(button, true);
  try {
    showAlert(message, await action());
    await load();
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(button, false);
  }
}

byId<HTMLFormElement>("thresholdForm").addEventListener("submit", (e) => {
  e.preventDefault();
  void guarded(byId<HTMLButtonElement>("thresholdBtn"), async () => {
    const value = Number(byId<HTMLInputElement>("threshold").value);
    await api.setParameter(THRESHOLD_KEY, value, "Número mínimo de reportes distintos para marcar LLENO", "reportes");
    return `Umbral actualizado a ${value}.`;
  });
});

byId<HTMLFormElement>("multiplierForm").addEventListener("submit", (e) => {
  e.preventDefault();
  void guarded(byId<HTMLButtonElement>("multiplierBtn"), async () => {
    const material = byId<HTMLInputElement>("material").value.trim();
    await api.saveMultiplier(material, Number(byId<HTMLInputElement>("points").value));
    return `Multiplicador de ${material.toUpperCase()} guardado.`;
  });
});

void load();
