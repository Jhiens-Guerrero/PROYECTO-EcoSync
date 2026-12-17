export type Role =
  | "CIUDADANO"
  | "CONDUCTOR"
  | "OPERARIO"
  | "ADMIN"
  | "COORDINADOR"
  | "SUPERVISOR";

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user_id: number;
  full_name: string;
  role: Role;
  eco_points: number;
}

export interface Session {
  token: string;
  userId: number;
  fullName: string;
  role: Role;
}

export interface Container {
  id: number;
  code: string;
  name: string;
  address: string;
  latitude: number;
  longitude: number;
  status: "DISPONIBLE" | "LLENO" | "INACTIVO";
  current_reports_count: number;
  capacity_kg: number;
}

export interface ReportFullResult {
  container_code: string;
  reports_registered: number;
  threshold_required: number;
  current_status: string;
  ready_for_tsp_collection: boolean;
}

export interface DropAndGoRequest {
  id: number;
  package_code: string;
  citizen_id: number;
  container_code: string;
  material_type: string;
  weight_range_declared: string;
  zone_sector: string;
  status: string;
  created_at: string;
}

export interface Parameter {
  id: number;
  param_key: string;
  param_value: number;
  unit: string;
  description: string;
}

export interface Multiplier {
  id: number;
  material_type: string;
  points_per_kg: number;
  co2_saved_per_kg: number;
  is_active: boolean;
}

export interface Policies {
  system_parameters: Parameter[];
  material_multipliers: Multiplier[];
}

export interface Staff {
  id: number;
  full_name: string;
  email: string;
  role: Role;
  zone_sector: string;
  is_active: boolean;
  /** Turno y zona vigentes (Integrante 3, RF-022); null si no tiene. */
  assignment?: StaffAssignment | null;
}

export interface RouteStop {
  id: number;
  sequence: number;
  container_code: string;
  container_name: string;
  address: string;
  distance_from_previous_m: number;
  eta_minutes: number;
  status: string;
}

export interface RouteDetail {
  id: number;
  stops_count: number;
  completed_stops: number;
  total_distance_m: number;
  estimated_duration_min: number;
  stops: RouteStop[];
}

export interface RouteSummary {
  id: number;
  driver_id: number;
  driver_name?: string | null;
  service_date: string;
  status: string;
  total_distance_m: number;
  estimated_duration_min: number;
  stops_count: number;
  completed_stops: number;
  pending_stops: number;
  progress_percent: number;
}

export interface RouteGeoJSON {
  type: "FeatureCollection";
  features: {
    type: "Feature";
    geometry: { type: string; coordinates: unknown };
    properties: Record<string, unknown>;
  }[];
}

export interface MessageResponse {
  status: string;
  message: string;
}

export interface StopCompletedResult extends MessageResponse {
  route_status: string;
  completed_stops: number;
  pending_stops: number;
}

/** Datos de alta o edición de un contenedor (RF-021). */
export interface ContainerInput {
  name: string;
  address: string;
  latitude: number;
  longitude: number;
  capacity_kg: number;
}

export interface GoogleAuthorizeResponse {
  authorization_url: string;
  state: string;
}

/* ------------------------------- Integrante 2: planta y billetera */

export interface PackageLookup {
  package_code: string;
  citizen_id: number;
  citizen_name: string;
  material_type_declared: string;
  weight_range_declared: string;
  container_code: string;
  zone_sector: string;
  status: string;
  created_at: string;
  available_materials: string[];
  can_be_validated: boolean;
}

export interface PackageValidationPayload {
  rejected: boolean;
  weight_kg: number | null;
  material_type: string | null;
  rejection_reason: string | null;
}

export interface PackageValidationResult {
  package_code: string;
  citizen_id: number;
  status: string;
  weight_kg_real: number | null;
  material_type_confirmed: string | null;
  points_awarded: number;
  co2_saved_kg: number;
  new_balance: number;
  rejection_reason: string | null;
  processed_at: string;
}

export interface PointsQuote {
  material_type: string;
  weight_kg: number;
  points: number;
  co2_saved_kg: number;
}

export interface PointsTransaction {
  id: number;
  transaction_type: "ACREDITACION" | "CANJE";
  points: number;
  package_code: string | null;
  material_type: string | null;
  weight_kg: number | null;
  co2_saved_kg: number | null;
  description: string;
  created_at: string;
}

export interface Wallet {
  citizen_id: number;
  full_name: string;
  eco_points_balance: number;
  total_credited: number;
  total_redeemed: number;
  total_weight_kg: number;
  total_co2_saved_kg: number;
  transactions: PointsTransaction[];
}

/* ------------------------- Integrante 3: personal (RF-017, RF-022) */

export type Shift = "MANANA" | "TARDE" | "NOCHE";

export interface StaffAssignment {
  shift: Shift;
  zone_sector: string;
  assigned_by_id: number | null;
  updated_at: string;
}

export interface StaffCreatePayload {
  full_name: string;
  email: string;
  password: string;
  role: Role;
  zone_sector: string;
}

export interface StaffUpdatePayload {
  full_name: string;
  email: string;
  zone_sector: string;
  is_active?: boolean;
}

/* ---------------------- Integrante 3: catálogo y canje (RF-020, RF-006) */

export type RedemptionStatus = "SOLICITADO" | "ENTREGADO" | "ANULADO";

export interface Reward {
  id: number;
  name: string;
  description: string;
  category: string;
  points_cost: number;
  /** null = stock ilimitado. */
  stock: number | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface RewardCreatePayload {
  name: string;
  description: string;
  category: string;
  points_cost: number;
  stock: number | null;
}

export interface RewardUpdatePayload {
  description: string;
  category: string;
  points_cost: number;
  stock: number | null;
  is_active: boolean;
}

export interface CitizenRewardItem {
  id: number;
  name: string;
  description: string;
  category: string;
  points_cost: number;
  stock: number | null;
  affordable: boolean;
  available: boolean;
}

export interface CitizenCatalog {
  eco_points_balance: number;
  rewards: CitizenRewardItem[];
}

export interface Redemption {
  id: number;
  citizen_id: number;
  citizen_name: string | null;
  reward_id: number;
  reward_name: string;
  points_spent: number;
  status: RedemptionStatus;
  created_at: string;
  delivered_at: string | null;
  cancelled_at: string | null;
  handled_by_id: number | null;
}

export interface RedeemResult {
  redemption: Redemption;
  new_balance: number;
  message: string;
}

/* ------------------- Integrante 3: bandeja de alertas y panel (RF-012, RF-019) */

export interface NotificationItem {
  id: number;
  title: string;
  message: string;
  channel: string;
  created_at: string;
  read_at: string | null;
}

export interface Inbox {
  unread_count: number;
  notifications: NotificationItem[];
}

export interface MaterialMetric {
  material_type: string;
  weight_kg: number;
  points: number;
}

export interface DashboardMetrics {
  period_days: number;
  generated_at: string;
  containers: { active: number; available: number; full: number; inactive: number };
  routes: { active: number; completed_in_period: number; stops_completed_in_period: number };
  processing: {
    packages_processed: number;
    packages_rejected: number;
    total_weight_kg: number;
    total_co2_saved_kg: number;
  };
  points: { points_awarded: number; points_redeemed_net: number; redemptions_pending_delivery: number };
  waste: { pending_reports: number };
  materials: MaterialMetric[];
}
