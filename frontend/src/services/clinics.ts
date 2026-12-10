import { api } from "./api";

export interface ClinicLocation {
  id: number;
  name: string;
  slug: string;
  address_line?: string;
  city?: string;
  country?: string;
  latitude?: number;
  longitude?: number;
  phone?: string;
  status: string;
  distance_km?: number;
}

export interface ClinicNetwork {
  id: number;
  name: string;
  description?: string;
  owner_email?: string;
  tenant_count: number;
}

export async function getAllClinics(): Promise<ClinicLocation[]> {
  const { data } = await api.get<ClinicLocation[]>("/clinics/all-clinics");
  return data;
}

export async function getNearbyClinics(
  lat: number,
  lng: number,
  radius_km = 50
): Promise<ClinicLocation[]> {
  const { data } = await api.get<ClinicLocation[]>("/clinics/nearby", {
    params: { lat, lng, radius_km },
  });
  return data;
}

export async function getNetworks(): Promise<ClinicNetwork[]> {
  const { data } = await api.get<ClinicNetwork[]>("/clinics/networks");
  return data;
}

export async function createNetwork(payload: {
  name: string;
  description?: string;
  owner_email?: string;
}): Promise<ClinicNetwork> {
  const { data } = await api.post<ClinicNetwork>("/clinics/networks", payload);
  return data;
}

export async function updateNetwork(
  id: number,
  payload: { name: string; description?: string; owner_email?: string }
): Promise<ClinicNetwork> {
  const { data } = await api.patch<ClinicNetwork>(`/clinics/networks/${id}`, payload);
  return data;
}

export async function assignToNetwork(networkId: number, tenantId: number): Promise<void> {
  await api.post(`/clinics/networks/${networkId}/assign/${tenantId}`);
}
