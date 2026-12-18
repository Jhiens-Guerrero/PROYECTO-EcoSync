/**
 * Gestión del personal operativo (Integrante 3 — RF-017, RF-022).
 *
 * ADMIN gestiona COORDINADOR, SUPERVISOR, OPERARIO y CONDUCTOR; SUPERVISOR solo
 * CONDUCTOR y OPERARIO. La interfaz ofrece únicamente los roles del alcance de
 * la sesión, pero la autoridad es el backend (responde 403 fuera del alcance).
 */
import { api } from "../api";
import { requireRole } from "../auth";
import type { Role, Shift, Staff } from "../types";
import { byId, el, renderNavbar, setBusy, showAlert } from "../ui";

const session = requireRole("ADMIN", "SUPERVISOR");
renderNavbar("staff.html");

const SCOPE: Record<"ADMIN" | "SUPERVISOR", Role[]> = {
  ADMIN: ["COORDINADOR", "SUPERVISOR", "OPERARIO", "CONDUCTOR"],
  SUPERVISOR: ["CONDUCTOR", "OPERARIO"],
};
const FIELD_ROLES: Role[] = ["CONDUCTOR", "OPERARIO"];
const SHIFT_LABEL: Record<Shift, string> = { MANANA: "Mañana", TARDE: "Tarde", NOCHE: "Noche" };

const scope = SCOPE[session.role as "ADMIN" | "SUPERVISOR"];
const message = byId<HTMLElement>("message");
const rows = byId<HTMLTableSectionElement>("staffRows");
const panel = byId<HTMLElement>("editPanel");

let selected: Staff | null = null;

byId("scopeHint").textContent =
  session.role === "ADMIN"
    ? "Como administrador gestionas coordinadores, supervisores, operarios y conductores."
    : "Como supervisor gestionas a los conductores y operarios: alta, edición, turnos y zonas.";

byId<HTMLSelectElement>("cRole").replaceChildren(
  ...scope.map((role) => el("option", { text: role, attrs: { value: role } })),
);

function fail(error: unknown): void {
  showAlert(message, (error as Error).message, "danger");
}

async function guarded(button: HTMLButtonElement, action: () => Promise<string>): Promise<void> {
  setBusy(button, true);
  try {
    showAlert(message, await action());
    await load();
  } catch (error) {
    fail(error);
  } finally {
    setBusy(button, false);
  }
}

function actionButton(label: string, variant: string, onClick: () => void): HTMLButtonElement {
  const button = el("button", { className: `btn btn-sm ${variant}`, text: label, attrs: { type: "button" } });
  button.addEventListener("click", onClick);
  return button;
}

function toggleActive(staff: Staff, button: HTMLButtonElement): void {
  void guarded(button, async () => {
    if (staff.is_active) {
      await api.deactivateStaff(staff.id);
      return `${staff.full_name} fue desactivado y ya no puede iniciar sesión.`;
    }
    await api.staffUpdate(staff.id, {
      full_name: staff.full_name,
      email: staff.email,
      zone_sector: staff.zone_sector,
      is_active: true,
    });
    return `${staff.full_name} fue reactivado.`;
  });
}

function row(staff: Staff): HTMLTableRowElement {
  const status = el("span", {
    className: `badge ${staff.is_active ? "text-bg-success" : "text-bg-secondary"}`,
    text: staff.is_active ? "Activo" : "Inactivo",
  });
  const manage = actionButton("Gestionar", "btn-outline-dark", () => openPanel(staff));
  const toggle = actionButton(
    staff.is_active ? "Desactivar" : "Reactivar",
    staff.is_active ? "btn-outline-danger" : "btn-outline-success",
    () => toggleActive(staff, toggle),
  );
  const shift = staff.assignment ? SHIFT_LABEL[staff.assignment.shift] : "—";
  return el(
    "tr",
    {},
    el("td", { text: staff.full_name }),
    el("td", { text: staff.email }),
    el("td", { text: staff.role }),
    el("td", { text: staff.zone_sector }),
    el("td", {}, status),
    el("td", { text: shift }),
    el("td", { text: staff.assignment?.zone_sector ?? "—" }),
    el("td", { className: "text-end" }, el("div", { className: "d-inline-flex gap-1" }, manage, toggle)),
  );
}

function openPanel(staff: Staff): void {
  selected = staff;
  panel.classList.remove("d-none");
  byId("editTitle").textContent = `Gestionar a ${staff.full_name}`;
  byId("editSubtitle").textContent = `${staff.role} · ${staff.email}`;
  byId<HTMLInputElement>("eName").value = staff.full_name;
  byId<HTMLInputElement>("eEmail").value = staff.email;
  byId<HTMLInputElement>("eZone").value = staff.zone_sector;
  byId<HTMLInputElement>("pNew").value = "";

  const isField = FIELD_ROLES.includes(staff.role);
  const assignForm = byId<HTMLFormElement>("assignForm");
  for (const control of Array.from(assignForm.elements) as HTMLInputElement[]) control.disabled = !isField;
  byId("assignNotice").classList.toggle("d-none", isField);
  byId<HTMLSelectElement>("aShift").value = staff.assignment?.shift ?? "MANANA";
  byId<HTMLInputElement>("aZone").value = staff.assignment?.zone_sector ?? staff.zone_sector;
  panel.scrollIntoView({ behavior: "smooth", block: "start" });
}

function closePanel(): void {
  selected = null;
  panel.classList.add("d-none");
}

async function load(): Promise<void> {
  try {
    const list = await api.staff();
    rows.replaceChildren(
      ...(list.length
        ? list.map(row)
        : [el("tr", {}, el("td", { className: "text-center text-muted", text: "No hay personal registrado en tu alcance.", attrs: { colspan: "8" } }))]),
    );
    if (selected) {
      const fresh = list.find((s) => s.id === selected?.id);
      if (fresh) selected = fresh;
    }
  } catch (error) {
    fail(error);
  }
}

byId<HTMLFormElement>("createForm").addEventListener("submit", (e) => {
  e.preventDefault();
  void guarded(byId<HTMLButtonElement>("createBtn"), async () => {
    const created = await api.createStaff({
      full_name: byId<HTMLInputElement>("cName").value.trim(),
      email: byId<HTMLInputElement>("cEmail").value.trim(),
      password: byId<HTMLInputElement>("cPassword").value,
      role: byId<HTMLSelectElement>("cRole").value as Role,
      zone_sector: byId<HTMLInputElement>("cZone").value.trim(),
    });
    byId<HTMLFormElement>("createForm").reset();
    return `${created.full_name} (${created.role}) registrado correctamente.`;
  });
});

byId<HTMLFormElement>("editForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const staff = selected;
  if (!staff) return;
  void guarded(byId<HTMLButtonElement>("editBtn"), async () => {
    const updated = await api.staffUpdate(staff.id, {
      full_name: byId<HTMLInputElement>("eName").value.trim(),
      email: byId<HTMLInputElement>("eEmail").value.trim(),
      zone_sector: byId<HTMLInputElement>("eZone").value.trim(),
    });
    openPanel(updated);
    return `Datos de ${updated.full_name} actualizados.`;
  });
});

byId<HTMLFormElement>("passwordForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const staff = selected;
  if (!staff) return;
  void guarded(byId<HTMLButtonElement>("passwordBtn"), async () => {
    await api.staffResetPassword(staff.id, byId<HTMLInputElement>("pNew").value);
    byId<HTMLInputElement>("pNew").value = "";
    return `Contraseña de ${staff.full_name} restablecida. Comunícasela por un canal seguro.`;
  });
});

byId<HTMLFormElement>("assignForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const staff = selected;
  if (!staff) return;
  void guarded(byId<HTMLButtonElement>("assignBtn"), async () => {
    const shift = byId<HTMLSelectElement>("aShift").value;
    const zone = byId<HTMLInputElement>("aZone").value.trim();
    const assignment = await api.staffAssign(staff.id, shift, zone);
    return `${staff.full_name}: turno ${SHIFT_LABEL[assignment.shift]} en ${assignment.zone_sector}.`;
  });
});

byId("closeEdit").addEventListener("click", closePanel);
byId("refresh").addEventListener("click", () => void load());

void load();
