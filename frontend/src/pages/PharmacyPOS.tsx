import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Spinner } from "../components/ui/Spinner";
import { useAuth } from "../hooks/useAuth";
import {
  listPharmacyProducts, listPharmacyWarehouses, listPharmacyCashSessions, openPharmacyCashSession,
  closePharmacyCashSession, setPharmacyRetailPrice, listPharmacySales, createPharmacySale,
  returnPharmacySale, getPharmacyProfitability,
} from "../services/pharmacy";

export default function PharmacyPOS() {
  const qc=useQueryClient(); const {user}=useAuth();
  const allowed=["admin","pharmacist"].includes(user?.role??"");
  const products=useQuery({queryKey:["pharmacy-catalog"],queryFn:()=>listPharmacyProducts() ,enabled:allowed});
  const warehouses=useQuery({queryKey:["pharmacy-warehouses"],queryFn:listPharmacyWarehouses,enabled:allowed});
  const sessions=useQuery({queryKey:["pharmacy-cash-sessions"],queryFn:()=>listPharmacyCashSessions(),enabled:allowed});
  const sales=useQuery({queryKey:["pharmacy-pos-sales"],queryFn:listPharmacySales,enabled:allowed});
  const profitability=useQuery({queryKey:["pharmacy-pos-profitability"],queryFn:()=>getPharmacyProfitability(),enabled:allowed});
  const [warehouseId,setWarehouseId]=useState(""); const [currency,setCurrency]=useState("USD");
  const [sessionNumber,setSessionNumber]=useState(""); const [opening,setOpening]=useState("0");
  const [activeSession,setActiveSession]=useState(""); const [counted,setCounted]=useState("");
  const [productId,setProductId]=useState(""); const [qty,setQty]=useState("1");
  const [cart,setCart]=useState<Array<{product_id:number;quantity:string}>>([]);
  const [method,setMethod]=useState("cash"); const [customer,setCustomer]=useState("");
  const [error,setError]=useState(""); const [notice,setNotice]=useState("");
  const [priceDrafts,setPriceDrafts]=useState<Record<number,{price:string;currency:string;tax:string}>>({});
  const [returnDrafts,setReturnDrafts]=useState<Record<number,{quantity:string;reason:string;method:string}>>({});
  const refresh=()=>{qc.invalidateQueries({queryKey:["pharmacy-cash-sessions"]});qc.invalidateQueries({queryKey:["pharmacy-pos-sales"]});qc.invalidateQueries({queryKey:["pharmacy-batches"]});qc.invalidateQueries({queryKey:["pharmacy-catalog"]});};
  const mutation=useMutation({mutationFn:(fn:()=>Promise<any>)=>fn(),onSuccess:(data)=>{setError("");setNotice(data?.sale_number?("Venta registrada: "+data.sale_number):"Operación completada.");refresh();},onError:(e:any)=>{setNotice("");setError(e?.response?.data?.detail??e?.message??"No se pudo completar la operación.");}});
  const active=useMemo(()=>sessions.data?.find(x=>x.id===Number(activeSession))??sessions.data?.find(x=>x.status==="open"),[sessions.data,activeSession]);
  if(!allowed)return <div className="page-shell"><p role="alert">Acceso exclusivo para farmacia y administración.</p></div>;
  if(products.isLoading||warehouses.isLoading||sessions.isLoading||sales.isLoading||profitability.isLoading)return <div className="page-shell"><Spinner/></div>;
  const add=()=>{if(!productId||Number(qty)<=0)return;const p=products.data?.find(x=>x.id===Number(productId));if(!p)return;if(p.sale_condition!=="otc"||p.requires_prescription||p.controlled_substance){setError("Solo se pueden vender productos OTC habilitados en este punto de venta.");return;}setCart(prev=>{const found=prev.find(x=>x.product_id===p.id);return found?prev.map(x=>x.product_id===p.id?{...x,quantity:String(Number(x.quantity)+Number(qty))}:x):[...prev,{product_id:p.id,quantity:qty}];});setError("");};
  const estimate=cart.reduce((sum,line)=>{const p=products.data?.find(x=>x.id===line.product_id);if(!p)return sum;const sub=Math.round(Number(line.quantity)*Number(p.retail_price)*100)/100;const tax=Math.round(sub*Number(p.retail_tax_rate))/100;return sum+sub+tax;},0);
  const checkout=()=>{if(!active){setError("Abre una caja antes de cobrar.");return;}if(!cart.length){setError("Añade al menos un producto.");return;}mutation.mutate(()=>createPharmacySale({cash_session_id:active.id,customer_name:customer||undefined,client_request_id:"pos-"+Date.now()+"-"+Math.random().toString(36).slice(2,10),lines:cart,payments:[{amount:estimate.toFixed(2),method}]}).then(r=>{setCart([]);setCustomer("");return r;}));};
  return <div className="page-shell space-y-6">
    <header><h1 className="text-3xl font-extrabold">Farmacia Clínica · Punto de venta</h1><p className="text-sm text-ink-500">Ventas OTC independientes, control de caja, pagos, recibos y devoluciones.</p></header>
    <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">La venta directa está limitada a productos clasificados expresamente como OTC. Medicamentos sujetos a receta, controlados y de uso hospitalario no se venden desde este flujo. Los productos devueltos quedan fuera del inventario vendible; la devolución de dinero debe ejecutarse en el medio de pago correspondiente.</div>
    {error&&<p role="alert" className="rounded-xl bg-rose-50 text-rose-700 p-3">{error}</p>}{notice&&<p role="status" className="rounded-xl bg-emerald-50 text-emerald-800 p-3">{notice}</p>}
    <section className="card p-4 space-y-3"><h2 className="font-bold text-lg">Caja</h2>
      <div className="grid md:grid-cols-4 gap-2">
        <select className="select" value={warehouseId} onChange={e=>setWarehouseId(e.target.value)}><option value="">Almacén</option>{(warehouses.data??[]).map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select>
        <input className="input" placeholder="Número de caja/turno" value={sessionNumber} onChange={e=>setSessionNumber(e.target.value)}/>
        <select className="select" value={currency} onChange={e=>setCurrency(e.target.value)}><option>USD</option><option>EUR</option><option>GBP</option><option>CAD</option></select>
        <input className="input" type="number" min="0" step="0.01" placeholder="Fondo inicial" value={opening} onChange={e=>setOpening(e.target.value)}/>
      </div>
      <button className="btn-primary" disabled={mutation.isPending||!warehouseId||!sessionNumber.trim()} onClick={()=>mutation.mutate(()=>openPharmacyCashSession({session_number:sessionNumber,warehouse_id:Number(warehouseId),currency,opening_amount:opening}))}>Abrir caja</button>
      <div className="grid md:grid-cols-3 gap-2"><select className="select" value={activeSession?.id??""} onChange={e=>setActiveSession(e.target.value)}><option value="">Selecciona caja abierta</option>{(sessions.data??[]).filter(s=>s.status==="open").map(s=><option key={s.id} value={s.id}>{s.session_number} · {s.currency} · {s.expected_cash}</option>)}</select><input className="input" type="number" min="0" step="0.01" placeholder="Efectivo contado al cierre" value={counted} onChange={e=>setCounted(e.target.value)}/><button className="btn-secondary" disabled={!active||!counted||mutation.isPending} onClick={()=>mutation.mutate(()=>closePharmacyCashSession(active.id,{closing_amount:counted}))}>Cerrar caja</button></div>
      {(sessions.data??[]).slice(0,8).map(s=><p key={s.id} className="text-xs text-ink-500">{s.session_number} · {s.status} · efectivo esperado {s.expected_cash} {s.currency}</p>)}
    </section>
    <section className="card p-4 space-y-3"><h2 className="font-bold text-lg">Venta rápida OTC</h2>
      <div className="grid md:grid-cols-4 gap-2"><select className="select md:col-span-2" value={productId} onChange={e=>setProductId(e.target.value)}><option value="">Producto OTC</option>{(products.data??[]).filter(p=>p.is_active&&p.sale_condition==="otc"&&!p.requires_prescription&&!p.controlled_substance).map(p=><option key={p.id} value={p.id}>{p.name} · {p.sku} · {p.retail_price} {p.retail_currency}</option>)}</select><input className="input" type="number" min="0.001" step="0.001" value={qty} onChange={e=>setQty(e.target.value)}/><button className="btn-secondary" onClick={add}>Añadir</button></div>
      {cart.map(x=>{const p=products.data?.find(z=>z.id===x.product_id);return <div key={x.product_id} className="flex justify-between border-b py-2 text-sm"><span>{p?.name} × {x.quantity}</span><button className="text-rose-700" onClick={()=>setCart(prev=>prev.filter(z=>z.product_id!==x.product_id))}>Quitar</button></div>;})}
      <div className="grid md:grid-cols-3 gap-2"><input className="input" placeholder="Nombre del cliente (opcional)" value={customer} onChange={e=>setCustomer(e.target.value)}/><select className="select" value={method} onChange={e=>setMethod(e.target.value)}><option value="cash">Efectivo</option><option value="card">Tarjeta</option><option value="bank_transfer">Transferencia</option><option value="online">Online</option><option value="other">Otro</option></select><div className="font-bold self-center">Total estimado: {estimate.toFixed(2)} {active?.currency??currency}</div></div>
      <button className="btn-primary" disabled={!active||!cart.length||mutation.isPending} onClick={checkout}>Cobrar y emitir recibo</button>
    </section>
    <section className="card p-4 space-y-3"><h2 className="font-bold text-lg">Precios de venta</h2><p className="text-xs text-ink-500">Los precios y tasas son configurados por cada clínica; el sistema no asume impuestos legales.</p>
      {(products.data??[]).filter(p=>p.is_active).slice(0,100).map(p=>{const d=priceDrafts[p.id]??{price:p.retail_price,currency:p.retail_currency,tax:p.retail_tax_rate};return <div key={p.id} className="grid md:grid-cols-[1fr_130px_90px_90px_auto] gap-2 items-center border-b py-2"><span className="text-sm">{p.name} · {p.sku}</span><input className="input" aria-label="Precio" type="number" min="0" step="0.0001" value={d.price} onChange={e=>setPriceDrafts({...priceDrafts,[p.id]:{...d,price:e.target.value}})}/><input className="input" aria-label="Moneda" maxLength={3} value={d.currency} onChange={e=>setPriceDrafts({...priceDrafts,[p.id]:{...d,currency:e.target.value}})}/><input className="input" aria-label="Impuesto" type="number" min="0" max="100" step="0.01" value={d.tax} onChange={e=>setPriceDrafts({...priceDrafts,[p.id]:{...d,tax:e.target.value}})}/><button className="btn-secondary" disabled={mutation.isPending} onClick={()=>mutation.mutate(()=>setPharmacyRetailPrice(p.id,{retail_price:d.price,retail_currency:d.currency,retail_tax_rate:d.tax}))}>Guardar</button></div>;})}
    </section>
    <section className="card p-4 space-y-3"><h2 className="font-bold text-lg">Rentabilidad por producto</h2><p className="text-xs text-ink-500">Margen bruto antes de devoluciones, sin gastos operativos. Los totales se separan por moneda.</p>{Object.entries(profitability.data?.totals_by_currency??{}).map(([currency,v]:any)=><div key={currency} className="text-sm border-b py-2"><strong>{currency}</strong> · Ingresos {v.revenue_before_returns} · Coste {v.cost_of_goods_sold} · Margen {v.gross_profit_before_returns} · Devoluciones {v.refunds_recorded}</div>)}
    </section>
    <section className="card p-4 space-y-3"><h2 className="font-bold text-lg">Historial de ventas y devoluciones</h2>
      {(sales.data??[]).length===0?<p className="text-sm text-ink-500">No hay ventas todavía.</p>:(sales.data??[]).map(s=><article key={s.id} className="border rounded-lg p-3 space-y-2"><div className="flex justify-between gap-2"><strong>{s.sale_number}</strong><span>{s.total} {s.currency} · {s.status}</span></div><p className="text-xs text-ink-500">{new Date(s.created_at).toLocaleString()} · {s.customer_name??"Venta mostrador"}</p>{s.lines.map(l=><p key={l.id} className="text-sm">{l.product_name} · {l.quantity} × {l.unit_price} · devuelto {l.returned_quantity}</p>)}{s.status!=="refunded"&&<div className="grid md:grid-cols-3 gap-2"><input className="input" type="number" min="0.001" step="0.001" placeholder="Cantidad a devolver" value={returnDrafts[s.id]?.quantity??""} onChange={e=>setReturnDrafts({...returnDrafts,[s.id]:{quantity:e.target.value,reason:returnDrafts[s.id]?.reason??"Devolución solicitada",method:returnDrafts[s.id]?.method??"cash"}})}/><input className="input" placeholder="Motivo" value={returnDrafts[s.id]?.reason??""} onChange={e=>setReturnDrafts({...returnDrafts,[s.id]:{quantity:returnDrafts[s.id]?.quantity??"",reason:e.target.value,method:returnDrafts[s.id]?.method??"cash"}})}/><button className="btn-secondary" disabled={mutation.isPending||!s.lines.length||!returnDrafts[s.id]?.quantity} onClick={()=>mutation.mutate(()=>returnPharmacySale(s.id,{client_request_id:"return-"+Date.now()+"-"+Math.random().toString(36).slice(2,10),reason:returnDrafts[s.id].reason,refund_method:returnDrafts[s.id].method,lines:[{sale_line_id:s.lines[0].id,quantity:returnDrafts[s.id].quantity}]}))}>Registrar devolución de primera línea</button></div>}</article>)}
    </section>
  </div>;
}
