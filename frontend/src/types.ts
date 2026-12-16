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
