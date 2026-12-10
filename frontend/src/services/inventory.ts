import { api } from "./api";

export interface InventoryItem {
  id: number;
  sku: string;
  name: string;
  unit: string;
  stock: number;
  min_stock: number;
  cost: number;
  low: boolean;
  location_id?: number | null;
  medication_type: string;
}

export interface InventoryMovement {
  id: number;
  item_id: number;
  delta: number;
  reason?: string;
  movement_type: string;
  prescription_id?: number;
  user_id?: number;
  created_at: string;
}

export const listInventory = (
  low_only?: boolean,
  medication_type?: string,
): Promise<InventoryItem[]> =>
  api.get<InventoryItem[]>("/inventory", {
    params: {
      ...(low_only ? { low_only: true } : {}),
      ...(medication_type ? { medication_type } : {}),
    },
  }).then((r) => r.data);

export const createItem = (data: {
  sku: string;
  name: string;
  unit?: string;
  stock?: number;
  min_stock?: number;
  cost?: number;
  location_id?: number;
  medication_type?: string;
}): Promise<{ id: number }> =>
  api.post<{ id: number }>("/inventory", data).then((r) => r.data);

export const addMovement = (
  itemId: number,
  delta: number,
  reason?: string,
  movement_type?: string,
  prescription_id?: number,
): Promise<{ stock: number }> =>
  api
    .post<{ stock: number }>(`/inventory/${itemId}/movement`, {
      delta,
      reason,
      movement_type: movement_type ?? "manual",
      prescription_id,
    })
    .then((r) => r.data);

export const listMovements = (itemId: number): Promise<InventoryMovement[]> =>
  api.get<InventoryMovement[]>(`/inventory/${itemId}/movements`).then((r) => r.data);
