import { api } from "../api";
import { requireRole } from "../auth";
import type { DropAndGoRequest } from "../types";
import { byId, el, formatDate, renderNavbar, setBusy, showAlert } from "../ui";

const session = requireRole("CIUDADANO");
renderNavbar("dropandgo.html");

const form = byId<HTMLFormElement>("dngForm");
const message = byId<HTMLElement>("message");
const submit = byId<HTMLButtonElement>("submit");
const containerSelect = byId<HTMLSelectElement>("container");
const tbody = byId<HTMLTableSectionElement>("history");

function row(r: DropAndGoRequest): HTMLTableRowElement {
  const badge = r.status === "RECOLECTADA" ? "text-bg-success" : "text-bg-secondary";
  return el(
    "tr",
    {},
    el("td", { text: r.package_code }),
    el("td", { text: r.container_code }),
    el("td", { text: r.material_type }),
    el("td", { text: r.weight_range_declared }),
    el("td", {}, el("span", { className: `badge ${badge}`, text: r.status })),
    el("td", { text: formatDate(r.created_at) }),
  );
}

async function loadHistory(): Promise<void> {
  const items = await api.myDropAndGo(session.userId);
  if (!items.length) {
    tbody.replaceChildren(
      el("tr", {}, el("td", { className: "text-center text-muted", text: "Aún no tienes solicitudes.", attrs: { colspan: "6" } })),
    );
    return;
  }
  tbody.replaceChildren(...items.map(row));
}

async function init(): Promise<void> {
  try {
    const containers = (await api.containers()).filter((c) => c.status !== "INACTIVO");
    containerSelect.replaceChildren(
      ...containers.map((c) => el("option", { text: `${c.code} — ${c.name}`, attrs: { value: c.code } })),
    );
    await loadHistory();
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setBusy(submit, true);
  try {
    const created = await api.createDropAndGo({
      container_code: containerSelect.value,
      material_type: byId<HTMLSelectElement>("material").value,
      weight_range_declared: byId<HTMLSelectElement>("weight").value,
      zone_sector: byId<HTMLInputElement>("sector").value.trim() || "Rímac Centro",
    });
    showAlert(message, `Solicitud registrada. Código de paquete: ${created.package_code}`);
    await loadHistory();
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(submit, false);
  }
});

void init();
