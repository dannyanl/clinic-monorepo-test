import { api } from "./api";
export interface PharmacyProduct {
 id:number; sku:string; barcode?:string|null; name:string; generic_name?:string|null;
 active_ingredient?:string|null; strength?:string|null; dosage_form?:string|null; route?:string|null;
 presentation?:string|null; unit_of_measure:string; manufacturer?:string|null;
 marketing_authorization_holder?:string|null; therapeutic_class?:string|null; product_kind:string;
 sale_condition:string; jurisdiction_code:string; regulatory_code?:string|null;
 storage_conditions?:string|null; requires_prescription:boolean; controlled_substance:boolean;
 antibiotic:boolean; biologic:boolean; medical_device_class?:string|null; is_active:boolean;
}
export type PharmacyProductInput = Omit<PharmacyProduct,"id"|"is_active">;
export const listPharmacyProducts=(q?:string)=>api.get<PharmacyProduct[]>("/pharmacy/catalog",{params:q?{q}:{}}).then(r=>r.data);
export const createPharmacyProduct=(data:PharmacyProductInput)=>api.post<PharmacyProduct>("/pharmacy/catalog",data).then(r=>r.data);
\nexport const updatePharmacyProduct=(id:number,data:Partial<PharmacyProductInput>)=>api.patch<PharmacyProduct>(`/pharmacy/catalog/${id}`,data).then(r=>r.data);