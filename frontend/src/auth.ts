import { SESSION_KEY } from "./config";
import type { LoginResponse, Role, Session } from "./types";

export function saveSession(data: LoginResponse): Session {
  const session: Session = {
    token: data.access_token,
    userId: data.user_id,
    fullName: data.full_name,
    role: data.role,
  };
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  return session;
}

export function getSession(): Session | null {
  const raw = sessionStorage.getItem(SESSION_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as Session;
  } catch {
    sessionStorage.removeItem(SESSION_KEY);
    return null;
  }
}

export function clearSession(): void {
  sessionStorage.removeItem(SESSION_KEY);
}

export function homeFor(role: Role): string {
  if (role === "ADMIN") return "admin.html";
  if (role === "CONDUCTOR") return "route.html"; // Integrante 1: ruta del día
  if (role === "COORDINADOR") return "dashboard.html"; // Integrante 3: panel (RF-019)
  if (role === "SUPERVISOR") return "monitor.html"; // Integrante 1: RF-023
  if (role === "OPERARIO") return "plant.html"; // Integrante 2
  return "map.html";
}

/** Señal interna: detiene la carga del módulo mientras el navegador redirige. */
class RedirectSignal extends Error {}

window.addEventListener("error", (event) => {
  if (event.error instanceof RedirectSignal) event.preventDefault(); // no es un error real
});

/** Redirige al login si no hay sesión o el rol no está permitido. */
export function requireRole(...roles: Role[]): Session {
  const session = getSession();
  if (!session) {
    window.location.replace("index.html");
    throw new RedirectSignal("Sin sesión");
  }
  if (!roles.includes(session.role)) {
    window.location.replace(homeFor(session.role));
    throw new RedirectSignal("Rol no permitido");
  }
  return session;
}
