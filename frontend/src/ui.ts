import "bootstrap";
import "bootstrap/dist/css/bootstrap.min.css";
import "./styles/main.css";

import { clearSession, getSession } from "./auth";
import type { Role } from "./types";

type Variant = "success" | "danger" | "warning" | "info";

/** Crea un elemento con texto (textContent => sin riesgo de XSS). */
export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  options: { className?: string; text?: string; attrs?: Record<string, string> } = {},
  ...children: (Node | string)[]
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (options.className) node.className = options.className;
  if (options.text !== undefined) node.textContent = options.text;
  for (const [k, v] of Object.entries(options.attrs ?? {})) node.setAttribute(k, v);
  node.append(...children);
  return node;
}

export function byId<T extends HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error(`Elemento #${id} no encontrado`);
  return node as T;
}

export function showAlert(target: HTMLElement, message: string, variant: Variant = "success"): void {
  target.className = `alert alert-${variant} mt-3`;
  target.setAttribute("role", "alert");
  target.textContent = message;
}

export function setBusy(button: HTMLButtonElement, busy: boolean): void {
  button.disabled = busy;
  button.classList.toggle("disabled", busy);
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("es-PE", { dateStyle: "medium", timeStyle: "short" });
}

interface NavLink {
  href: string;
  label: string;
  roles: Role[] | "ALL";
}

const LINKS: NavLink[] = [
  { href: "map.html", label: "Mapa", roles: "ALL" },
  { href: "dropandgo.html", label: "Drop & Go", roles: ["CIUDADANO"] },
  { href: "wallet.html", label: "Mi billetera", roles: ["CIUDADANO"] }, // Integrante 2
  { href: "reports.html", label: "Denunciar", roles: ["CIUDADANO"] },
  { href: "route.html", label: "Mi ruta", roles: ["CONDUCTOR"] }, // Integrante 1
  { href: "monitor.html", label: "Monitoreo", roles: ["ADMIN", "COORDINADOR", "SUPERVISOR"] }, // Integrante 1
  { href: "containers.html", label: "Contenedores", roles: ["ADMIN", "COORDINADOR"] }, // Integrante 1
  { href: "plant.html", label: "Validación", roles: ["OPERARIO", "ADMIN"] }, // Integrante 2
  { href: "admin.html", label: "Gobernanza", roles: ["ADMIN"] },
  { href: "staff.html", label: "Personal", roles: ["ADMIN", "SUPERVISOR"] }, // Integrante 3
  { href: "catalog.html", label: "Catálogo", roles: ["CIUDADANO"] }, // Integrante 3
  { href: "inbox.html", label: "Alertas", roles: ["CIUDADANO"] }, // Integrante 3
  { href: "dashboard.html", label: "Panel", roles: ["ADMIN", "COORDINADOR", "SUPERVISOR"] }, // Integrante 3
];

/** Barra de navegación Bootstrap según el rol de la sesión. */
export function renderNavbar(active: string): void {
  const host = byId<HTMLElement>("navbar");
  const session = getSession();

  const links = el("ul", { className: "navbar-nav me-auto mb-2 mb-lg-0" });
  for (const link of LINKS) {
    if (link.roles !== "ALL" && (!session || !link.roles.includes(session.role))) continue;
    const a = el("a", {
      className: `nav-link${link.href === active ? " active" : ""}`,
      text: link.label,
      attrs: { href: link.href },
    });
    links.append(el("li", { className: "nav-item" }, a));
  }

  const right = el("div", { className: "d-flex align-items-center gap-2 text-white" });
  if (session) {
    right.append(
      el("span", { className: "small", text: `${session.fullName} · ${session.role}` }),
    );
    const logout = el("button", { className: "btn btn-outline-light btn-sm", text: "Salir" });
    logout.addEventListener("click", () => {
      clearSession();
      window.location.assign("index.html");
    });
    right.append(logout);
  } else {
    right.append(el("a", { className: "btn btn-outline-light btn-sm", text: "Ingresar", attrs: { href: "index.html" } }));
  }

  host.className = "navbar navbar-expand-lg navbar-dark eco-navbar";
  host.replaceChildren(
    el(
      "div",
      { className: "container" },
      el("a", { className: "navbar-brand fw-bold", text: "EcoSystem", attrs: { href: "map.html" } }),
      el(
        "button",
        {
          className: "navbar-toggler",
          attrs: { type: "button", "data-bs-toggle": "collapse", "data-bs-target": "#navContent", "aria-label": "Menú" },
        },
        el("span", { className: "navbar-toggler-icon" }),
      ),
      el("div", { className: "collapse navbar-collapse", attrs: { id: "navContent" } }, links, right),
    ),
  );
}
