/** Bandeja de alertas del ciudadano (Integrante 3 — RF-012). */
import { api } from "../api";
import { requireRole } from "../auth";
import type { NotificationItem } from "../types";
import { byId, el, formatDate, renderNavbar, setBusy, showAlert } from "../ui";

requireRole("CIUDADANO");
renderNavbar("inbox.html");

const message = byId<HTMLElement>("message");
const list = byId<HTMLUListElement>("alerts");
const unreadOnly = byId<HTMLInputElement>("unreadOnly");
const markAll = byId<HTMLButtonElement>("markAll");

function fail(error: unknown): void {
  showAlert(message, (error as Error).message, "danger");
}

function alertItem(n: NotificationItem): HTMLLIElement {
  const isNew = n.read_at === null;
  const header = el(
    "div",
    { className: "d-flex flex-wrap justify-content-between align-items-center gap-2" },
    el(
      "h2",
      { className: "h6 mb-0" },
      n.title,
      ...(isNew ? [" ", el("span", { className: "badge text-bg-danger", text: "Nueva" })] : []),
    ),
    el("span", { className: "small text-muted", text: formatDate(n.created_at) }),
  );
  const card = el(
    "div",
    { className: `eco-card p-3 ${isNew ? "border-start border-4 border-success" : "opacity-75"}` },
    header,
    el("p", { className: "mb-2 mt-1", text: n.message }),
  );
  if (isNew) {
    const read = el("button", { className: "btn btn-outline-dark btn-sm", text: "Marcar como leída", attrs: { type: "button" } });
    read.addEventListener("click", async () => {
      setBusy(read, true);
      try {
        await api.markRead(n.id);
        await load();
      } catch (error) {
        fail(error);
        setBusy(read, false);
      }
    });
    card.append(read);
  } else if (n.read_at) {
    card.append(el("p", { className: "small text-muted mb-0", text: `Leída el ${formatDate(n.read_at)}` }));
  }
  return el("li", {}, card);
}

async function load(): Promise<void> {
  try {
    const inbox = await api.inbox(unreadOnly.checked);
    byId("unread").textContent = String(inbox.unread_count);
    markAll.disabled = inbox.unread_count === 0;
    list.replaceChildren(
      ...(inbox.notifications.length
        ? inbox.notifications.map(alertItem)
        : [el("li", { className: "eco-card p-3 text-muted text-center", text: unreadOnly.checked ? "No tienes alertas sin leer." : "Todavía no tienes alertas. Te avisaremos cuando el camión se acerque a tu sector." })]),
    );
  } catch (error) {
    fail(error);
  }
}

markAll.addEventListener("click", async () => {
  setBusy(markAll, true);
  try {
    const { updated } = await api.markAllRead();
    showAlert(message, updated === 1 ? "1 alerta marcada como leída." : `${updated} alertas marcadas como leídas.`);
    await load();
  } catch (error) {
    fail(error);
  } finally {
    setBusy(markAll, false);
    markAll.disabled = byId("unread").textContent === "0";
  }
});
unreadOnly.addEventListener("change", () => void load());
byId("refresh").addEventListener("click", () => void load());

void load();
