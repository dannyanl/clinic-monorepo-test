import { api } from "./api";
export interface PharmacyProduct {
 id:number; sku:string; barcode?:string|null; name:string; generic_name?:string|null;
 active_ingredient?:string|null; strength?:string|null; dosage_form?:string|null; route?:string|null;
 presentation?:string|null; unit_of_measure:string; manufacturer?:string|null;
 marketing_authorization_holder?:string|null; therapeutic_class?:string|null; product_kind:string;
 sale_condition:string; jurisdiction_code:string; regulatory_code?:string|null;
 storage_conditions?:string|null; requires_prescription:boolean; controlled_substance:boolean;
 antibiotic:boolean; biologic:boolean; medical_device_class?:string|null; retail_price:string; retail_currency:string; retail_tax_rate:string; is_active:boolean;
}
export type PharmacyProductInput = Omit<PharmacyProduct,"id"|"is_active"|"retail_price"|"retail_currency"|"retail_tax_rate">;
export const listPharmacyProducts=(q?:string)=>api.get<PharmacyProduct[]>("/pharmacy/catalog",{params:q?{q}:{}}).then(r=>r.data);
export const createPharmacyProduct=(data:PharmacyProductInput)=>api.post<PharmacyProduct>("/pharmacy/catalog",data).then(r=>r.data);

export const updatePharmacyProduct=(id:number,data:Partial<PharmacyProductInput>)=>api.patch<PharmacyProduct>(`/pharmacy/catalog/${id}`,data).then(r=>r.data);
export interface PharmacyWarehouse { id:number; code:string; name:string; location?:string|null }
export interface PharmacySupplier { id:number; code:string; name:string; email?:string|null; phone?:string|null }
export interface PharmacyBatch { id:number; product_id:number; warehouse_id:number; batch_number:string; expires_on:string; quantity:string; expired:boolean; days_to_expiry:number }
export interface PharmacyOrderLine { id:number; product_id:number; ordered_quantity:string; received_quantity:string; unit_cost:string }
export interface PharmacyPurchaseOrder { id:number; order_number:string; status:string; supplier_id:number; warehouse_id:number; lines:PharmacyOrderLine[] }
export const listPharmacyWarehouses=()=>api.get<PharmacyWarehouse[]>("/pharmacy/operations/warehouses").then(r=>r.data);
export const createPharmacyWarehouse=(data:{code:string;name:string;location?:string})=>api.post("/pharmacy/operations/warehouses",data).then(r=>r.data);
export const listPharmacySuppliers=()=>api.get<PharmacySupplier[]>("/pharmacy/operations/suppliers").then(r=>r.data);
export const createPharmacySupplier=(data:{code:string;name:string;email?:string;phone?:string})=>api.post("/pharmacy/operations/suppliers",data).then(r=>r.data);
export const listPharmacyBatches=()=>api.get<PharmacyBatch[]>("/pharmacy/operations/batches").then(r=>r.data);
export const listPharmacyExpiryAlerts=(days=90)=>api.get<any[]>("/pharmacy/operations/expiry-alerts",{params:{days}}).then(r=>r.data);
export const listPharmacyPurchaseOrders=()=>api.get<PharmacyPurchaseOrder[]>("/pharmacy/operations/purchase-orders").then(r=>r.data);
export const createPharmacyPurchaseOrder=(data:any)=>api.post("/pharmacy/operations/purchase-orders",data).then(r=>r.data);
export const receivePharmacyPurchaseOrder=(id:number,data:any)=>api.post("/pharmacy/operations/purchase-orders/"+id+"/receive",data).then(r=>r.data);
export const createPharmacyTransfer=(data:any)=>api.post("/pharmacy/operations/transfers",data).then(r=>r.data);

export interface PharmacyPrescriptionItem { id:number; product_id:number; dosage:string; route?:string|null; frequency:string; duration_days?:number|null; quantity_prescribed:string; quantity_dispensed:string; refills_allowed:number; refills_used:number; instructions?:string|null }
export interface PharmacyPrescription { id:number; prescription_number:string; patient_id:number; medical_record_id?:number|null; prescriber_id:number; status:string; valid_until?:string|null; latest_review?:{id:number;status:string;findings:any[];acknowledged_warnings:boolean;override_note?:string|null}|null; items:PharmacyPrescriptionItem[] }
export const listPharmacyPrescriptions=()=>api.get<PharmacyPrescription[]>("/pharmacy/prescriptions").then(r=>r.data);
export const createPharmacyPrescription=(data:any)=>api.post<PharmacyPrescription>("/pharmacy/prescriptions",data).then(r=>r.data);
export const reviewPharmacyPrescription=(id:number,data:{acknowledge_warnings?:boolean;override_note?:string})=>api.post("/pharmacy/prescriptions/"+id+"/review",data).then(r=>r.data);
export const listPharmacyPrescriptionReviews=(id:number)=>api.get<any[]>("/pharmacy/prescriptions/"+id+"/reviews").then(r=>r.data);
export const createPharmacyDispense=(data:any)=>api.post("/pharmacy/dispenses",data).then(r=>r.data);
export const listPharmacyInteractionRules=()=>api.get<any[]>("/pharmacy/interaction-rules").then(r=>r.data);
export const createPharmacyInteractionRule=(data:any)=>api.post("/pharmacy/interaction-rules",data).then(r=>r.data);

export const listPharmacyDispenses=()=>api.get<any[]>("/pharmacy/dispenses").then(r=>r.data);

export interface PharmacyAdministration {
 id:number; prescription_id:number; prescription_item_id:number; patient_id:number;
 product_id?:number|null; product_name?:string|null; dispense_line_id:number; batch_id?:number|null;
 inpatient_admission_id?:number|null; emergency_visit_id?:number|null; surgical_case_id?:number|null;
 scheduled_for:string; administered_at?:string|null; status:string; dose:string; quantity:string;
 route?:string|null; administration_site?:string|null; reason?:string|null; notes?:string|null;
 recorded_by_id:number; witness_id?:number|null; created_at:string;
}
export const listPharmacyAdministrations=(params?:Record<string,number>)=>
 api.get<PharmacyAdministration[]>("/pharmacy/administrations",{params}).then(r=>r.data);
export const createPharmacyAdministration=(data:{
 prescription_item_id:number; dispense_line_id:number; quantity:string; scheduled_for:string;
 status:string; dose:string; route?:string; administration_site?:string; administered_at?:string;
 reason?:string; notes?:string; inpatient_admission_id?:number; emergency_visit_id?:number;
 surgical_case_id?:number; witness_id?:number; client_request_id?:string;
})=>api.post<PharmacyAdministration>("/pharmacy/administrations",data).then(r=>r.data);

export interface PharmacyCashSession {
 id:number; session_number:string; warehouse_id:number; currency:string; status:string;
 opening_amount:string; closing_amount:string; expected_cash:string; cash_received:string;
 cash_refunded:string; opened_at:string; closed_at?:string|null;
}
export interface PharmacySaleLine {
 id:number; product_id:number; product_name:string; sku:string; batch_id:number;
 quantity:string; returned_quantity:string; unit_price:string; tax_rate:string; line_total:string;
}
export interface PharmacySale {
 id:number; sale_number:string; status:string; currency:string; patient_id?:number|null;
 customer_name?:string|null; subtotal:string; tax_total:string; total:string; amount_paid:string;
 created_at:string; lines:PharmacySaleLine[]; payments:any[]; returns:any[];
}
export const listPharmacyCashSessions=(status?:string)=>
 api.get<PharmacyCashSession[]>("/pharmacy/pos/cash-sessions",{params:status?{status}:{}}).then(r=>r.data);
export const openPharmacyCashSession=(data:{session_number:string;warehouse_id:number;currency:string;opening_amount:string})=>
 api.post<PharmacyCashSession>("/pharmacy/pos/cash-sessions",data).then(r=>r.data);
export const closePharmacyCashSession=(id:number,data:{closing_amount:string;closing_notes?:string})=>
 api.post<PharmacyCashSession>("/pharmacy/pos/cash-sessions/"+id+"/close",data).then(r=>r.data);
export const setPharmacyRetailPrice=(id:number,data:{retail_price:string;retail_currency:string;retail_tax_rate:string})=>
 api.post("/pharmacy/pos/prices/"+id,data).then(r=>r.data);
export const listPharmacySales=()=>api.get<PharmacySale[]>("/pharmacy/pos/sales").then(r=>r.data);
export const createPharmacySale=(data:any)=>api.post<PharmacySale>("/pharmacy/pos/sales",data).then(r=>r.data);
export const returnPharmacySale=(id:number,data:any)=>api.post("/pharmacy/pos/sales/"+id+"/returns",data).then(r=>r.data);

export const getPharmacyProfitability=(params?:{date_from?:string;date_to?:string})=>api.get<any>("/pharmacy/pos/reports/profitability",{params}).then(r=>r.data);

export const getPharmacyJurisdiction=()=>api.get<{jurisdiction_code:string|null}>("/pharmacy/pos/jurisdiction").then(r=>r.data);
export const setPharmacyJurisdiction=(jurisdiction_code:string)=>api.put("/pharmacy/pos/jurisdiction",{jurisdiction_code}).then(r=>r.data);
