/** URL base de la API; configurable con VITE_API_URL (ver .env.example). */
export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000/api/v1";
export const SESSION_KEY = "ecosystem.session";
