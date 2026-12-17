/** Catálogo de recompensas y canje del ciudadano (Integrante 3 — RF-006). */
import { api } from "../api";
import { requireRole } from "../auth";
import type { CitizenRewardItem, Redemption, RedemptionStatus } from "../types";
import { byId, el, formatDate, renderNavbar, setBusy, showAlert } from "../ui";

requireRole("CIUDADANO");
renderNavbar("catalog.html");

const message = byId<HTMLElement>("message");
const grid = byId<HTMLElement>("rewards");
const mine = byId<HTMLTableSectionElement>("mine");

const STATUS_BADGE: Record<RedemptionStatus, { label: string; className: string }> = {
  SOLICITADO: { label: "Por entregar", className: "text-bg-warning" },
  ENTREGADO: { label: "Entregado", className: "text-bg-success" },
  ANULADO: { label: "Anulado (puntos devueltos)", className: "text-bg-secondary" },
};

function stockText(stock: number | null): string {
  if (stock === null) return "Sin límite de unidades";
  if (stock === 0) return "Agotado";
  return `${stock} ${stock === 1 ? "unidad disponible" : "unidades disponibles"}`;
}

function rewardCard(item: CitizenRewardItem, balance: number): HTMLElement {
  const button = el("button", { className: "btn btn-eco w-100", text: "Canjear", attrs: { type: "button" } });
  let hint = "";
  if (!item.available) hint = "Esta recompensa se agotó.";
  else if (!item.affordable) hint = `Te faltan ${item.points_cost - balance} puntos.`;
  button.disabled = !item.available || !item.affordable;

  button.addEventListener("click", async () => {
    if (!window.confirm(`¿Canjear «${item.name}» por ${item.points_cost} puntos?`)) return;
    setBusy(button, true);
    try {
      const result = await api.redeem(item.id);
      showAlert(message, `${result.message} Nuevo saldo: ${result.new_balance} puntos.`);
      await load();
    } catch (error) {
      showAlert(message, (error as Error).message, "danger");
      setBusy(button, false);
    }
  });

  const body = el(
    "div",
    { className: "eco-card p-3 h-100 d-flex flex-column gap-2" },
    el("span", { className: "eco-badge align-self-start", text: item.category }),
    el("h3", { className: "h6 mb-0", text: item.name }),
    el("p", { className: "text-muted small mb-0 flex-grow-1", text: item.description || "Sin descripción." }),
    el("p", { className: "fw-bold mb-0", text: `${item.points_cost} puntos` }),
    el("p", { className: "small text-muted mb-0", text: stockText(item.stock) }),
    button,
  );
  if (hint) body.append(el("p", { className: "small text-danger mb-0", text: hint }));
  return el("div", { className: "col-sm-6 col-lg-4" }, body);
}

function redemptionRow(r: Redemption): HTMLTableRowElement {
  const badge = STATUS_BADGE[r.status];
  return el(
    "tr",
    {},
    el("td", { text: formatDate(r.created_at) }),
    el("td", { text: r.reward_name }),
    el("td", { className: "text-end", text: String(r.points_spent) }),
    el("td", {}, el("span", { className: `badge ${badge.className}`, text: badge.label })),
  );
}

async function load(): Promise<void> {
  try {
    const [catalog, redemptions] = await Promise.all([api.myCatalog(), api.myRedemptions()]);
    byId("balance").textContent = String(catalog.eco_points_balance);
    grid.replaceChildren(
      ...(catalog.rewards.length
        ? catalog.rewards.map((r) => rewardCard(r, catalog.eco_points_balance))
        : [el("p", { className: "text-muted", text: "Todavía no hay recompensas publicadas." })]),
    );
    mine.replaceChildren(
      ...(redemptions.length
        ? redemptions.map(redemptionRow)
        : [el("tr", {}, el("td", { className: "text-center text-muted", text: "Aún no has canjeado recompensas.", attrs: { colspan: "4" } }))]),
    );
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  }
}

byId("refresh").addEventListener("click", () => void load());

void load();
