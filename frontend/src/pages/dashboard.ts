/**
 * Panel de control (Integrante 3).
 *
 * * Catálogo de recompensas: alta, edición y desactivación (RF-020).
 * * Canjes por entregar: entregar o anular con devolución de puntos (RF-020 / RF-006).
 */
import { api } from "../api";
import { requireRole } from "../auth";
import type { Redemption, Reward } from "../types";
import { byId, el, formatDate, renderNavbar, setBusy, showAlert } from "../ui";

requireRole("ADMIN", "COORDINADOR");
renderNavbar("dashboard.html");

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
    await Promise.all([loadRewards(), loadRedemptions()]);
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

void Promise.all([loadRewards(), loadRedemptions()]).catch(fail);
