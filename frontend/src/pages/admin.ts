import { api } from "../api";
import { requireRole } from "../auth";
import type { Policies, Staff } from "../types";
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

function renderStaff(list: Staff[]): void {
  const rows = list.map((s) => {
    const action = el("button", {
      className: "btn btn-sm btn-outline-danger",
      text: s.is_active ? "Desactivar" : "Inactivo",
    });
    action.disabled = !s.is_active;
    action.addEventListener("click", async () => {
      try {
        await api.deactivateStaff(s.id);
        showAlert(message, `Usuario ${s.email} desactivado.`);
        await load();
      } catch (error) {
        showAlert(message, (error as Error).message, "danger");
      }
    });
    return [text(s.full_name), text(s.email), text(s.role), text(s.is_active ? "Activo" : "Inactivo"), action];
  });
  byId("staffTable").replaceChildren(table(["Nombre", "Correo", "Rol", "Estado", ""], rows));
}

async function load(): Promise<void> {
  try {
    const [policies, staff] = await Promise.all([api.policies(), api.staff()]);
    renderPolicies(policies);
    renderStaff(staff);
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

byId<HTMLFormElement>("staffForm").addEventListener("submit", (e) => {
  e.preventDefault();
  void guarded(byId<HTMLButtonElement>("staffBtn"), async () => {
    await api.createStaff({
      full_name: byId<HTMLInputElement>("sName").value.trim(),
      email: byId<HTMLInputElement>("sEmail").value.trim(),
      password: byId<HTMLInputElement>("sPassword").value,
      role: byId<HTMLSelectElement>("sRole").value,
      zone_sector: "Rímac Centro",
    });
    byId<HTMLFormElement>("staffForm").reset();
    return "Personal registrado correctamente.";
  });
});

void load();
