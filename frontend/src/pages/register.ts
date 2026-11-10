import { api } from "../api";
import { homeFor, saveSession } from "../auth";
import { byId, setBusy, showAlert } from "../ui";

const form = byId<HTMLFormElement>("registerForm");
const message = byId<HTMLElement>("message");
const button = byId<HTMLButtonElement>("submit");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!form.checkValidity()) {
    form.classList.add("was-validated");
    return;
  }
  setBusy(button, true);
  try {
    const email = byId<HTMLInputElement>("email").value.trim();
    const password = byId<HTMLInputElement>("password").value;
    await api.register({
      full_name: byId<HTMLInputElement>("fullName").value.trim(),
      email,
      password,
      zone_sector: byId<HTMLInputElement>("sector").value.trim() || "Rímac Centro",
    });
    const session = saveSession(await api.login(email, password));
    window.location.assign(homeFor(session.role));
  } catch (error) {
    showAlert(message, (error as Error).message, "danger");
  } finally {
    setBusy(button, false);
  }
});
