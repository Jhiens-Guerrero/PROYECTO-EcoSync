/**
 * Inicio de sesión: correo y contraseña, y Google OAuth 2.0 (RF-001).
 *
 * ARCHIVO MODIFICADO. El formulario original no cambia; se añade el flujo
 * *Authorization Code* de Google.
 *
 * El `state` se guarda en `sessionStorage` y se compara al volver de Google.
 * Esa comparación es la defensa del flujo contra CSRF: sin ella, un tercero
 * podría inducir al navegador a canjear un código que no pidió el usuario.
 */
import { api, ApiError } from "../api";
import { homeFor, saveSession } from "../auth";
import { byId, setBusy, showAlert } from "../ui";

const form = byId<HTMLFormElement>("loginForm");
const message = byId<HTMLElement>("message");
const button = byId<HTMLButtonElement>("submit");

const googleBlock = byId<HTMLElement>("googleBlock");
const googleButton = byId<HTMLButtonElement>("googleButton");

const STATE_KEY = "ecosystem.oauth.state";

/* -------------------------------------------- correo y contraseña */

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setBusy(button, true);
  try {
    const email = byId<HTMLInputElement>("email").value.trim();
    const password = byId<HTMLInputElement>("password").value;
    const session = saveSession(await api.login(email, password));
    window.location.assign(homeFor(session.role));
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(button, false);
  }
});

/* ------------------------------------------------- Google OAuth 2.0 */

/** Quita `code` y `state` de la barra de direcciones tras procesarlos. */
function cleanUrl(): void {
  window.history.replaceState({}, document.title, window.location.pathname);
}

/** Paso 3: ya volvimos de Google con un código; se canjea en el backend. */
async function completeGoogleLogin(code: string, state: string): Promise<void> {
  const expected = sessionStorage.getItem(STATE_KEY);
  sessionStorage.removeItem(STATE_KEY);
  cleanUrl();

  if (!expected || expected !== state) {
    showAlert(
      message,
      "La respuesta de Google no coincide con la solicitud enviada. Vuelve a intentarlo.",
      "danger",
    );
    return;
  }

  setBusy(googleButton, true);
  try {
    const session = saveSession(await api.googleCallback({ code, state }));
    window.location.assign(homeFor(session.role));
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(googleButton, false);
  }
}

/** Pasos 1 y 2: se pide la URL de consentimiento y se envía al usuario. */
googleButton.addEventListener("click", async () => {
  setBusy(googleButton, true);
  try {
    const { authorization_url, state } = await api.googleAuthorize();
    sessionStorage.setItem(STATE_KEY, state);
    window.location.assign(authorization_url);
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
    setBusy(googleButton, false);
  }
});

/**
 * Muestra el botón solo si la API confirma que Google está configurado.
 * Un 503 significa "este entorno no lo tiene habilitado", y entonces el botón
 * no debe existir en lugar de fallar cuando alguien lo pulse.
 */
async function setUpGoogle(): Promise<void> {
  const params = new URLSearchParams(window.location.search);
  const error = params.get("error");
  const code = params.get("code");
  const state = params.get("state");

  if (error) {
    cleanUrl();
    showAlert(message, "No se completó el acceso con Google. Puedes intentarlo de nuevo.", "warning");
  }

  try {
    await api.googleAuthorize();
    googleBlock.classList.remove("d-none");
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 503) {
      // Un 503 es la respuesta esperada cuando no está configurado; cualquier
      // otro fallo (por ejemplo, backend caído) sí merece quedar en consola.
      console.warn("No se pudo consultar el estado de Google OAuth", err);
    }
    return;
  }

  if (code && state) await completeGoogleLogin(code, state);
}

void setUpGoogle();
