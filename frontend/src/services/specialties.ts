import { api } from "./api";

export interface Specialty {
  id: number;
  name: string;
  description?: string;
}

export const listSpecialties = (): Promise<Specialty[]> =>
  api.get<Specialty[]>("/specialties").then((r) => r.data);
