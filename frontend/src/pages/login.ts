import { homeFor, saveSession } from "../auth";
import { api } from "../api";
import { byId, setBusy, showAlert } from "../ui";

const form = byId<HTMLFormElement>("loginForm");
const message = byId<HTMLElement>("message");
const button = byId<HTMLButtonElement>("submit");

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
