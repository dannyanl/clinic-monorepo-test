import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Spinner } from "../components/ui/Spinner";
import { listPharmacyProducts } from "../services/pharmacy";
import { listPharmacyWarehouses, createPharmacyWarehouse, listPharmacySuppliers, createPharmacySupplier, listPharmacyBatches, listPharmacyExpiryAlerts, listPharmacyPurchaseOrders, createPharmacyPurchaseOrder, receivePharmacyPurchaseOrder, createPharmacyTransfer } from "../services/pharmacy";

export default function PharmacyInventory() {
  const qc = useQueryClient();
  const warehouses = useQuery({queryKey:["pharmacy-warehouses"],queryFn:listPharmacyWarehouses});
  const suppliers = useQuery({queryKey:["pharmacy-suppliers"],queryFn:listPharmacySuppliers});
  const products = useQuery({queryKey:["pharmacy-catalog"],queryFn:()=>listPharmacyProducts()});
  const batches = useQuery({queryKey:["pharmacy-batches"],queryFn:()=>listPharmacyBatches()});
  const alerts = useQuery({queryKey:["pharmacy-expiry-alerts"],queryFn:()=>listPharmacyExpiryAlerts(90)});
  const orders = useQuery({queryKey:["pharmacy-purchase-orders"],queryFn:listPharmacyPurchaseOrders});
  const [warehouse,setWarehouse]=useState({code:"",name:"",location:""});
  const [supplier,setSupplier]=useState({code:"",name:"",email:"",phone:""});
  const [order,setOrder]=useState({order_number:"",supplier_id:"",warehouse_id:"",product_id:"",quantity:"1",unit_cost:"0"});
  const [receive,setReceive]=useState({line_id:0,order_id:0,batch_number:"",quantity:"1",expires_on:""});
  const [transfer,setTransfer]=useState({transfer_number:"",source_warehouse_id:"",destination_warehouse_id:"",batch_id:"",quantity:"1"});
  const [error,setError]=useState("");
  const refresh=()=>{["pharmacy-warehouses","pharmacy-suppliers","pharmacy-batches","pharmacy-expiry-alerts","pharmacy-purchase-orders"].forEach(k=>qc.invalidateQueries({queryKey:[k]}));};
  const run=useMutation({mutationFn:(fn:()=>Promise<any>)=>fn(),onSuccess:()=>{setError("");refresh();},onError:(e:any)=>setError(e?.response?.data?.detail??"No se pudo completar la operación.")});
  if(warehouses.isLoading||suppliers.isLoading||products.isLoading||batches.isLoading||orders.isLoading)return <div className="page-shell"><Spinner/></div>;
  return <div className="page-shell space-y-6">
    <header><h1 className="text-3xl font-extrabold">Inventario farmacéutico</h1><p className="text-sm text-ink-500">Almacenes, proveedores, compras, lotes, transferencias y caducidades.</p></header>
    {error&&<p role="alert" className="rounded-xl bg-rose-50 text-rose-700 p-3">{error}</p>}
    <div className="grid md:grid-cols-3 gap-3">
      <div className="card p-4"><span className="text-xs text-ink-500">Lotes</span><div className="text-2xl font-bold">{batches.data?.length??0}</div></div>
      <div className="card p-4"><span className="text-xs text-ink-500">Órdenes de compra</span><div className="text-2xl font-bold">{orders.data?.length??0}</div></div>
      <div className="card p-4"><span className="text-xs text-ink-500">Alertas (90 días)</span><div className="text-2xl font-bold">{alerts.data?.length??0}</div></div>
    </div>
    <div className="grid lg:grid-cols-2 gap-4">
      <section className="card p-4 space-y-3"><h2 className="font-bold">Almacenes</h2>
        <form className="grid grid-cols-2 gap-2" onSubmit={e=>{e.preventDefault();run.mutate(()=>createPharmacyWarehouse(warehouse).then(()=>setWarehouse({code:"",name:"",location:""})));}}>
          <input className="input" placeholder="Código" required value={warehouse.code} onChange={e=>setWarehouse({...warehouse,code:e.target.value})}/>
          <input className="input" placeholder="Nombre" required value={warehouse.name} onChange={e=>setWarehouse({...warehouse,name:e.target.value})}/>
          <input className="input col-span-2" placeholder="Ubicación" value={warehouse.location} onChange={e=>setWarehouse({...warehouse,location:e.target.value})}/>
          <button className="btn-primary col-span-2">Crear almacén</button>
        </form>
        {(warehouses.data??[]).map(w=><p key={w.id} className="text-sm border-t py-2">{w.code} · {w.name}</p>)}
      </section>
      <section className="card p-4 space-y-3"><h2 className="font-bold">Proveedores</h2>
        <form className="grid grid-cols-2 gap-2" onSubmit={e=>{e.preventDefault();run.mutate(()=>createPharmacySupplier(supplier).then(()=>setSupplier({code:"",name:"",email:"",phone:""})));}}>
          <input className="input" placeholder="Código" required value={supplier.code} onChange={e=>setSupplier({...supplier,code:e.target.value})}/>
          <input className="input" placeholder="Nombre" required value={supplier.name} onChange={e=>setSupplier({...supplier,name:e.target.value})}/>
          <input className="input" placeholder="Correo" type="email" value={supplier.email} onChange={e=>setSupplier({...supplier,email:e.target.value})}/>
          <input className="input" placeholder="Teléfono" value={supplier.phone} onChange={e=>setSupplier({...supplier,phone:e.target.value})}/>
          <button className="btn-primary col-span-2">Registrar proveedor</button>
        </form>
        {(suppliers.data??[]).map(s=><p key={s.id} className="text-sm border-t py-2">{s.code} · {s.name}</p>)}
      </section>
    </div>
    <section className="card p-4 space-y-3"><h2 className="font-bold">Nueva orden de compra</h2>
      <form className="grid md:grid-cols-3 gap-2" onSubmit={e=>{e.preventDefault();run.mutate(()=>createPharmacyPurchaseOrder({order_number:order.order_number,supplier_id:Number(order.supplier_id),warehouse_id:Number(order.warehouse_id),lines:[{product_id:Number(order.product_id),quantity:order.quantity,unit_cost:order.unit_cost}]}).then(()=>setOrder({...order,order_number:""})));}}>
        <input className="input" required placeholder="Número" value={order.order_number} onChange={e=>setOrder({...order,order_number:e.target.value})}/>
        <select className="select" required value={order.supplier_id} onChange={e=>setOrder({...order,supplier_id:e.target.value})}><option value="">Proveedor</option>{(suppliers.data??[]).map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select>
        <select className="select" required value={order.warehouse_id} onChange={e=>setOrder({...order,warehouse_id:e.target.value})}><option value="">Almacén</option>{(warehouses.data??[]).map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select>
        <select className="select" required value={order.product_id} onChange={e=>setOrder({...order,product_id:e.target.value})}><option value="">Producto</option>{(products.data??[]).map(p=><option key={p.id} value={p.id}>{p.sku} · {p.name}</option>)}</select>
        <input className="input" type="number" min="0.001" step="0.001" required value={order.quantity} onChange={e=>setOrder({...order,quantity:e.target.value})}/>
        <input className="input" type="number" min="0" step="0.0001" required value={order.unit_cost} onChange={e=>setOrder({...order,unit_cost:e.target.value})}/>
        <button className="btn-primary md:col-span-3">Crear orden</button>
      </form>
      {(orders.data??[]).map(o=><div key={o.id} className="border rounded-xl p-3"><strong>{o.order_number}</strong> · {o.status}{o.lines.map(l=><div key={l.id} className="text-sm mt-2">Línea {l.id}: {l.received_quantity}/{l.ordered_quantity} recibidas
        {Number(l.received_quantity)<Number(l.ordered_quantity)&&<button className="btn-secondary ml-2" onClick={()=>{setReceive({line_id:l.id,order_id:o.id,batch_number:"",quantity:String(Number(l.ordered_quantity)-Number(l.received_quantity)),expires_on:""});}}>Preparar recepción</button>}</div>)}</div>)}
    </section>
    {receive.line_id>0&&<section className="card p-4 space-y-2"><h2 className="font-bold">Recibir lote para orden #{receive.order_id}</h2>
      <form className="grid md:grid-cols-4 gap-2" onSubmit={e=>{e.preventDefault();run.mutate(()=>receivePharmacyPurchaseOrder(receive.order_id,{lines:[{line_id:receive.line_id,batch_number:receive.batch_number,quantity:receive.quantity,expires_on:receive.expires_on}]}).then(()=>setReceive({line_id:0,order_id:0,batch_number:"",quantity:"1",expires_on:""})));}}>
        <input className="input" required placeholder="Número de lote" value={receive.batch_number} onChange={e=>setReceive({...receive,batch_number:e.target.value})}/>
        <input className="input" required type="number" min="0.001" step="0.001" value={receive.quantity} onChange={e=>setReceive({...receive,quantity:e.target.value})}/>
        <input className="input" required type="date" value={receive.expires_on} onChange={e=>setReceive({...receive,expires_on:e.target.value})}/>
        <button className="btn-primary">Confirmar recepción</button>
      </form>
    </section>}
    <section className="grid lg:grid-cols-2 gap-4">
      <div className="card p-4"><h2 className="font-bold mb-2">Lotes</h2>{(batches.data??[]).map(b=><p key={b.id} className="text-sm border-t py-2">{b.batch_number} · {products.data?.find(p=>p.id===b.product_id)?.name??b.product_id} · vence {b.expires_on} · {b.quantity}</p>)}</div>
      <div className="card p-4"><h2 className="font-bold mb-2">Alertas de caducidad</h2>{(alerts.data??[]).map(a=><p key={a.batch_id} className={a.expired?"text-sm text-rose-600 py-2":"text-sm text-amber-700 py-2"}>{a.product_name} · {a.batch_number} · {a.expired?"Vencido":String(a.days_to_expiry)+" días"}</p>)}</div>
    </section>
    <section className="card p-4 space-y-3"><h2 className="font-bold">Transferencia entre almacenes</h2>
      <form className="grid md:grid-cols-3 gap-2" onSubmit={e=>{e.preventDefault();run.mutate(()=>createPharmacyTransfer({transfer_number:transfer.transfer_number,source_warehouse_id:Number(transfer.source_warehouse_id),destination_warehouse_id:Number(transfer.destination_warehouse_id),lines:[{batch_id:Number(transfer.batch_id),quantity:transfer.quantity}]}).then(()=>setTransfer({...transfer,transfer_number:""})));}}>
        <input className="input" required placeholder="Número de transferencia" value={transfer.transfer_number} onChange={e=>setTransfer({...transfer,transfer_number:e.target.value})}/>
        <select className="select" required value={transfer.source_warehouse_id} onChange={e=>setTransfer({...transfer,source_warehouse_id:e.target.value})}><option value="">Origen</option>{(warehouses.data??[]).map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select>
        <select className="select" required value={transfer.destination_warehouse_id} onChange={e=>setTransfer({...transfer,destination_warehouse_id:e.target.value})}><option value="">Destino</option>{(warehouses.data??[]).map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select>
        <select className="select" required value={transfer.batch_id} onChange={e=>setTransfer({...transfer,batch_id:e.target.value})}><option value="">Lote</option>{(batches.data??[]).filter(b=>Number(b.quantity)>0&&!b.expired).map(b=><option key={b.id} value={b.id}>{b.batch_number}</option>)}</select>
        <input className="input" type="number" min="0.001" step="0.001" required value={transfer.quantity} onChange={e=>setTransfer({...transfer,quantity:e.target.value})}/>
        <button className="btn-primary">Completar transferencia</button>
      </form>
    </section>
  </div>;
}
