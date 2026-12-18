/**
 * Panel de control (Integrante 3).
 *
 * * Métricas del sistema con refresco periódico cada 30 s (RF-019).
 * * Catálogo de recompensas: alta, edición y desactivación (RF-020).
 * * Canjes por entregar: entregar o anular con devolución de puntos (RF-020 / RF-006).
 *
 * "Tiempo real" = sondeo periódico (igual que monitor.ts), sin WebSockets. No se
 * consulta mientras la pestaña está oculta (document.hidden) y se puede pausar.
 * El SUPERVISOR solo ve las métricas; el backend responde 403 al resto igualmente.
 */
import { api } from "../api";
import { requireRole } from "../auth";
import type { DashboardMetrics, Redemption, Reward } from "../types";
import { byId, el, formatDate, renderNavbar, setBusy, showAlert } from "../ui";

const session = requireRole("ADMIN", "COORDINADOR", "SUPERVISOR");
renderNavbar("dashboard.html");

const REFRESH_MS = 30_000;
const canManageCatalog = session.role === "ADMIN" || session.role === "COORDINADOR";
const message = byId<HTMLElement>("message");

function fail(error: unknown): void {
  showAlert(message, (error as Error).message, "danger");
}

function button(label: string, variant: string, onClick: (b: HTMLButtonElement) => void): HTMLButtonElement {
  const b = el("button", { className: `btn btn-sm ${variant}`, text: label, attrs: { type: "button" } });
  b.addEventListener("click", () => onClick(b));
  return b;
}

async function guarded(b: HTMLButtonElement, action: () => Promise<string>): Promise<void> {
  setBusy(b, true);
  try {
    showAlert(message, await action());
    await Promise.all([loadRewards(), loadRedemptions(), loadMetrics()]);
  } catch (error) {
    fail(error);
  } finally {
    setBusy(b, false);
  }
}

/* ----------------------------------------------------------- catálogo */
const form = byId<HTMLFormElement>("rewardForm");
const rId = byId<HTMLInputElement>("rId");
const rName = byId<HTMLInputElement>("rName");
const rCategory = byId<HTMLInputElement>("rCategory");
const rCost = byId<HTMLInputElement>("rCost");
const rStock = byId<HTMLInputElement>("rStock");
const rDescription = byId<HTMLInputElement>("rDescription");
const rewardBtn = byId<HTMLButtonElement>("rewardBtn");
const rewardCancel = byId<HTMLButtonElement>("rewardCancel");

let rewardsById = new Map<number, Reward>();

function resetForm(): void {
  form.reset();
  rId.value = "";
  rName.disabled = false;
  rewardBtn.textContent = "Publicar";
  rewardCancel.classList.add("d-none");
}

function editReward(reward: Reward): void {
  rId.value = String(reward.id);
  rName.value = reward.name;
  rName.disabled = true; // el nombre es inmutable: protege la instantánea de los canjes
  rCategory.value = reward.category;
  rCost.value = String(reward.points_cost);
  rStock.value = reward.stock === null ? "" : String(reward.stock);
  rDescription.value = reward.description;
  rewardBtn.textContent = "Guardar cambios";
  rewardCancel.classList.remove("d-none");
  form.scrollIntoView({ behavior: "smooth", block: "center" });
}

function rewardRow(reward: Reward): HTMLTableRowElement {
  const actions = el("div", { className: "d-inline-flex gap-1" });
  actions.append(button("Editar", "btn-outline-dark", () => editReward(reward)));
  if (reward.is_active) {
    actions.append(
      button("Desactivar", "btn-outline-danger", (b) =>
        void guarded(b, async () => {
          await api.deactivateReward(reward.id);
          return `«${reward.name}» ya no aparece en el catálogo del ciudadano.`;
        }),
      ),
    );
  } else {
    actions.append(
      button("Reactivar", "btn-outline-success", (b) =>
        void guarded(b, async () => {
          await api.updateReward(reward.id, {
            description: reward.description,
            category: reward.category,
            points_cost: reward.points_cost,
            stock: reward.stock,
            is_active: true,
          });
          return `«${reward.name}» vuelve a estar disponible.`;
        }),
      ),
    );
  }
  return el(
    "tr",
    {},
    el("td", {}, el("div", { className: "fw-semibold", text: reward.name }), el("div", { className: "small text-muted", text: reward.description })),
    el("td", { text: reward.category }),
    el("td", { className: "text-end", text: String(reward.points_cost) }),
    el("td", { className: "text-end", text: reward.stock === null ? "∞" : String(reward.stock) }),
    el("td", {}, el("span", { className: `badge ${reward.is_active ? "text-bg-success" : "text-bg-secondary"}`, text: reward.is_active ? "Activa" : "Inactiva" })),
    el("td", { className: "text-end" }, actions),
  );
}

async function loadRewards(): Promise<void> {
  const rewards = await api.rewardsAdmin(true);
  rewardsById = new Map(rewards.map((r) => [r.id, r]));
  byId("rewardRows").replaceChildren(
    ...(rewards.length
      ? rewards.map(rewardRow)
      : [el("tr", {}, el("td", { className: "text-center text-muted", text: "No hay recompensas. Publica la primera con el formulario.", attrs: { colspan: "6" } }))]),
  );
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  void guarded(rewardBtn, async () => {
    const stock = rStock.value.trim() === "" ? null : Number(rStock.value);
    const common = {
      description: rDescription.value.trim(),
      category: rCategory.value.trim(),
      points_cost: Number(rCost.value),
      stock,
    };
    if (rId.value) {
      const current = rewardsById.get(Number(rId.value));
      const saved = await api.updateReward(Number(rId.value), { ...common, is_active: current?.is_active ?? true });
      resetForm();
      return `«${saved.name}» actualizada.`;
    }
    const created = await api.createReward({ ...common, name: rName.value.trim() });
    resetForm();
    return `«${created.name}» publicada en el catálogo.`;
  });
});
rewardCancel.addEventListener("click", resetForm);

/* ---------------------------------------------------- canjes por entregar */
function redemptionRow(r: Redemption): HTMLTableRowElement {
  const deliver = button("Entregar", "btn-eco", (b) =>
    void guarded(b, async () => {
      await api.deliverRedemption(r.id);
      return `Canje #${r.id} marcado como entregado.`;
    }),
  );
  const cancel = button("Anular", "btn-outline-danger", (b) => {
    if (!window.confirm(`¿Anular el canje #${r.id}? Se devolverán ${r.points_spent} puntos al ciudadano.`)) return;
    void guarded(b, async () => {
      await api.cancelRedemption(r.id);
      return `Canje #${r.id} anulado: se devolvieron ${r.points_spent} puntos.`;
    });
  });
  return el(
    "tr",
    {},
    el("td", { className: "fw-bold", text: `#${r.id}` }),
    el("td", { text: formatDate(r.created_at) }),
    el("td", { text: r.citizen_name ?? `Ciudadano ${r.citizen_id}` }),
    el("td", { text: r.reward_name }),
    el("td", { className: "text-end", text: String(r.points_spent) }),
    el("td", { className: "text-end" }, el("div", { className: "d-inline-flex gap-1" }, deliver, cancel)),
  );
}

async function loadRedemptions(): Promise<void> {
  const pending = await api.redemptions("SOLICITADO");
  byId("redemptionRows").replaceChildren(
    ...(pending.length
      ? pending.map(redemptionRow)
      : [el("tr", {}, el("td", { className: "text-center text-muted", text: "No hay canjes pendientes de entrega.", attrs: { colspan: "6" } }))]),
  );
}

byId("refreshRedemptions").addEventListener("click", () => void loadRedemptions().catch(fail));

/* --------------------------------------------------------------- métricas */
const period = byId<HTMLSelectElement>("period");
const realtime = byId<HTMLInputElement>("realtime");
const refreshMetrics = byId<HTMLButtonElement>("refreshMetrics");
let timer: number | undefined;

const kg = (value: number): string => `${value.toLocaleString("es-PE", { maximumFractionDigits: 1 })} kg`;
const setText = (id: string, value: string | number): void => {
  byId(id).textContent = String(value);
};

function renderMetrics(m: DashboardMetrics): void {
  setText("mContainers", m.containers.active);
  setText("mContainersDetail", `${m.containers.available} disponibles · ${m.containers.full} llenos · ${m.containers.inactive} inactivos`);
  setText("mRoutes", m.routes.active);
  setText("mRoutesDetail", `${m.routes.completed_in_period} completadas · ${m.routes.stops_completed_in_period} paradas vaciadas`);
  setText("mPackages", m.processing.packages_processed);
  setText("mPackagesDetail", `${m.processing.packages_rejected} rechazados`);
  setText("mWeight", kg(m.processing.total_weight_kg));
  setText("mCo2", `${kg(m.processing.total_co2_saved_kg)} de CO₂ evitado`);
  setText("mAwarded", m.points.points_awarded);
  setText("mRedeemed", m.points.points_redeemed_net);
  setText("mPending", m.points.redemptions_pending_delivery);
  setText("mWaste", m.waste.pending_reports);
  byId("materialRows").replaceChildren(
    ...(m.materials.length
      ? m.materials.map((mat) =>
          el(
            "tr",
            {},
            el("td", { text: mat.material_type }),
            el("td", { className: "text-end", text: mat.weight_kg.toFixed(1) }),
            el("td", { className: "text-end", text: String(mat.points) }),
          ),
        )
      : [el("tr", {}, el("td", { className: "text-center text-muted", text: "Sin material validado en el periodo.", attrs: { colspan: "3" } }))]),
  );
  setText("metricsUpdated", `Actualizado a las ${new Date().toLocaleTimeString("es-PE")} · periodo de ${m.period_days} días`);
}

async function loadMetrics(): Promise<void> {
  setBusy(refreshMetrics, true);
  try {
    renderMetrics(await api.dashboard(Number(period.value)));
  } catch (error) {
    fail(error);
  } finally {
    setBusy(refreshMetrics, false);
  }
}

function applyRealtime(): void {
  if (timer !== undefined) {
    window.clearInterval(timer);
    timer = undefined;
  }
  if (realtime.checked) {
    timer = window.setInterval(() => {
      if (!document.hidden) void loadMetrics(); // no se consulta con la pestaña oculta
    }, REFRESH_MS);
  }
}

realtime.addEventListener("change", applyRealtime);
period.addEventListener("change", () => void loadMetrics());
refreshMetrics.addEventListener("click", () => void loadMetrics());
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && realtime.checked) void loadMetrics(); // al volver, datos frescos
});

/* ---------------------------------------------------------------- arranque */
applyRealtime();
void loadMetrics();
if (canManageCatalog) {
  void Promise.all([loadRewards(), loadRedemptions()]).catch(fail);
} else {
  byId("catalogSection").classList.add("d-none");
  byId("redemptionSection").classList.add("d-none");
}
