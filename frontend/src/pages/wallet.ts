/** Billetera Ecológica del ciudadano: saldo, impacto e historial (RF-005). */
import { api } from "../api";
import { requireRole } from "../auth";
import type { PointsTransaction, Wallet } from "../types";
import { byId, el, formatDate, renderNavbar, showAlert } from "../ui";

requireRole("CIUDADANO");
renderNavbar("wallet.html");

const message = byId<HTMLElement>("message");
const tbody = byId<HTMLTableSectionElement>("history");

function renderSummary(wallet: Wallet): void {
  byId("balance").textContent = String(wallet.eco_points_balance);
  byId("credited").textContent = String(wallet.total_credited);
  byId("weight").textContent = `${wallet.total_weight_kg.toFixed(1)} kg`;
  byId("co2").textContent = `${wallet.total_co2_saved_kg.toFixed(1)} kg`;
}

function row(tx: PointsTransaction): HTMLTableRowElement {
  const isCredit = tx.transaction_type === "ACREDITACION";
  const label = isCredit
    ? tx.points > 0
      ? "Depósito validado"
      : "Paquete rechazado"
    : "Canje";

  const points = el("span", {
    className: `fw-bold ${tx.points > 0 ? "text-success" : tx.points < 0 ? "text-danger" : "text-muted"}`,
    text: tx.points > 0 ? `+${tx.points}` : String(tx.points),
  });

  return el(
    "tr",
    {},
    el("td", { text: formatDate(tx.created_at) }),
    el("td", {}, el("span", { className: "badge text-bg-secondary", text: label })),
    el("td", { text: tx.description }),
    el("td", { text: tx.weight_kg === null ? "—" : `${tx.weight_kg.toFixed(2)} kg` }),
    el("td", { className: "text-end" }, points),
  );
}

function renderHistory(wallet: Wallet): void {
  if (!wallet.transactions.length) {
    tbody.replaceChildren(
      el(
        "tr",
        {},
        el("td", {
          className: "text-center text-muted",
          text: "Todavía no tienes movimientos. Registra una solicitud Drop & Go para empezar.",
          attrs: { colspan: "5" },
        }),
      ),
    );
    return;
  }
  tbody.replaceChildren(...wallet.transactions.map(row));
}

async function load(): Promise<void> {
  try {
    const wallet = await api.myWallet();
    renderSummary(wallet);
    renderHistory(wallet);
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  }
}

byId("refresh").addEventListener("click", () => void load());

void load();
