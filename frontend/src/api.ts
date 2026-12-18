import { clearSession, getSession } from "./auth";
import { API_URL } from "./config";
import type {
  CitizenCatalog,
  Container,
  ContainerInput,
  DashboardMetrics,
  DropAndGoRequest,
  GoogleAuthorizeResponse,
  Inbox,
  LoginResponse,
  Multiplier,
  MessageResponse,
  NotificationItem,
  PackageLookup,
  PackageValidationPayload,
  PackageValidationResult,
  Parameter,
  PointsQuote,
  Policies,
  RedeemResult,
  Redemption,
  RedemptionStatus,
  ReportFullResult,
  Reward,
  RewardCreatePayload,
  RewardUpdatePayload,
  RouteDetail,
  RouteGeoJSON,
  RouteSummary,
  Staff,
  StaffAssignment,
  StaffCreatePayload,
  StaffUpdatePayload,
  StopCompletedResult,
  Wallet,
} from "./types";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

function extractDetail(body: unknown, fallback: string): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { msg?: string; loc?: unknown[] }) => `${d.loc?.slice(1).join(".") ?? ""}: ${d.msg ?? ""}`)
      .join(" · ");
  }
  return fallback;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const session = getSession();
  if (session) headers["Authorization"] = `Bearer ${session.token}`;

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "No se pudo conectar con el servidor. ¿Está encendido el backend?");
  }

  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);

  if (!response.ok) {
    if (response.status === 401 && session) {
      clearSession();
      window.location.replace("index.html");
    }
    throw new ApiError(response.status, extractDetail(data, `Error HTTP ${response.status}`));
  }
  return data as T;
}

export const api = {
  login: (email: string, password: string) =>
    request<LoginResponse>("POST", "/auth/login", { email, password }),
  register: (payload: { full_name: string; email: string; password: string; zone_sector: string }) =>
    request<{ id: number }>("POST", "/auth/register", payload),

  containers: () => request<Container[]>("GET", "/containers/"),
  createContainer: (payload: ContainerInput & { code: string }) =>
    request<Container>("POST", "/containers/", payload),
  updateContainer: (id: number, payload: ContainerInput) =>
    request<Container>("PUT", `/containers/${id}`, payload),
  deactivateContainer: (id: number) => request<void>("DELETE", `/containers/${id}`),
  reactivateContainer: (id: number) => request<Container>("POST", `/containers/${id}/reactivate`),
  reportFull: (containerId: number) =>
    request<ReportFullResult>("POST", `/containers/${containerId}/report-full`),

  createWasteReport: (payload: {
    description: string;
    photo_evidence_url: string;
    address_reference: string;
    latitude: number;
    longitude: number;
  }) => request<{ id: number }>("POST", "/waste-reports/", payload),

  createDropAndGo: (payload: {
    container_code: string;
    material_type: string;
    weight_range_declared: string;
    zone_sector: string;
  }) => request<DropAndGoRequest>("POST", "/drop-and-go/requests", payload),
  myDropAndGo: (citizenId: number) =>
    request<DropAndGoRequest[]>("GET", `/drop-and-go/requests/citizen/${citizenId}`),

  policies: () => request<Policies>("GET", "/governance/policies"),
  setParameter: (key: string, value: number, description: string, unit: string) =>
    request<Parameter>("PUT", `/governance/policies/parameters/${key}`, {
      param_value: value,
      description,
      unit,
    }),
  saveMultiplier: (material: string, points: number) =>
    request<Multiplier>("POST", "/governance/policies/multipliers", {
      material_type: material,
      points_per_kg: points,
    }),
  staff: () => request<Staff[]>("GET", "/governance/staff"),
  createStaff: (payload: StaffCreatePayload) => request<Staff>("POST", "/governance/staff", payload),
  deactivateStaff: (id: number) => request<{ status: string }>("DELETE", `/governance/staff/${id}`),

  // Módulo de enrutamiento (Integrante 1)
  generateDailyRoute: () => request<RouteDetail>("POST", "/routing/routes/daily"),
  myRouteToday: () => request<RouteDetail>("GET", "/routing/routes/me/today"),
  activeRoutes: () => request<RouteSummary[]>("GET", "/routing/routes/active"),
  routeDetails: (routeId: number) => request<RouteDetail>("GET", `/routing/routes/${routeId}`),
  routeGeoJSON: (routeId: number) => request<RouteGeoJSON>("GET", `/routing/routes/${routeId}/geojson`),
  completeStop: (routeId: number, stopId: number) =>
    request<StopCompletedResult>("POST", `/routing/routes/${routeId}/stops/${stopId}/complete`),
  announceArrival: (sector: string) =>
    request<MessageResponse>(
      "POST",
      `/drop-and-go/sectors/${encodeURIComponent(sector)}/announce-arrival`,
    ),

  // Google OAuth (RF-001)
  googleAuthorize: () => request<GoogleAuthorizeResponse>("GET", "/auth/google/authorize"),
  googleCallback: (payload: { code: string; state: string }) =>
    request<LoginResponse>("POST", "/auth/google/callback", payload),

  /* ------------------------------------ Integrante 2: planta y billetera */
  lookupPackage: (code: string) =>
    request<PackageLookup>("GET", `/plant/packages/${encodeURIComponent(code)}`),
  quotePoints: (materialType: string, weightKg: number) =>
    request<PointsQuote>(
      "GET",
      `/plant/quote?material_type=${encodeURIComponent(materialType)}&weight_kg=${weightKg}`,
    ),
  validatePackage: (code: string, payload: PackageValidationPayload) =>
    request<PackageValidationResult>(
      "POST",
      `/plant/packages/${encodeURIComponent(code)}/validate`,
      payload,
    ),
  myWallet: () => request<Wallet>("GET", "/rewards/wallet"),
  citizenWallet: (citizenId: number) => request<Wallet>("GET", `/rewards/wallet/${citizenId}`),

  /* ------------------------------- Integrante 3: personal (RF-017, RF-022) */
  staffUpdate: (id: number, payload: StaffUpdatePayload) =>
    request<Staff>("PUT", `/governance/staff/${id}`, payload),
  staffResetPassword: (id: number, newPassword: string) =>
    request<void>("PUT", `/governance/staff/${id}/password`, { new_password: newPassword }),
  staffAssign: (id: number, shift: string, zoneSector: string) =>
    request<StaffAssignment>("PUT", `/governance/staff/${id}/assignment`, {
      shift,
      zone_sector: zoneSector,
    }),

  /* --------------------------- Integrante 3: catálogo y canje (RF-020, RF-006) */
  rewardsAdmin: (includeInactive = true) =>
    request<Reward[]>("GET", `/catalog/rewards?include_inactive=${includeInactive}`),
  createReward: (payload: RewardCreatePayload) => request<Reward>("POST", "/catalog/rewards", payload),
  updateReward: (id: number, payload: RewardUpdatePayload) =>
    request<Reward>("PUT", `/catalog/rewards/${id}`, payload),
  deactivateReward: (id: number) => request<void>("DELETE", `/catalog/rewards/${id}`),
  redemptions: (status?: RedemptionStatus) =>
    request<Redemption[]>("GET", status ? `/catalog/redemptions?status=${status}` : "/catalog/redemptions"),
  deliverRedemption: (id: number) => request<Redemption>("POST", `/catalog/redemptions/${id}/deliver`),
  cancelRedemption: (id: number) => request<Redemption>("POST", `/catalog/redemptions/${id}/cancel`),
  myCatalog: () => request<CitizenCatalog>("GET", "/catalog/me"),
  redeem: (rewardId: number) => request<RedeemResult>("POST", `/catalog/rewards/${rewardId}/redeem`),
  myRedemptions: () => request<Redemption[]>("GET", "/catalog/redemptions/me"),

  /* ------------------ Integrante 3: bandeja de alertas y panel (RF-012, RF-019) */
  inbox: (unreadOnly = false) => request<Inbox>("GET", `/notifications/me?unread_only=${unreadOnly}`),
  markRead: (id: number) => request<NotificationItem>("POST", `/notifications/me/${id}/read`),
  markAllRead: () => request<{ updated: number }>("POST", "/notifications/me/read-all"),
  dashboard: (periodDays = 30) =>
    request<DashboardMetrics>("GET", `/dashboard/metrics?period_days=${periodDays}`),
};
