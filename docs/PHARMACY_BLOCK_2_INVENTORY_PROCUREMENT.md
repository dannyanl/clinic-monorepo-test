# Bloque 2 — Inventario avanzado, lotes, compras y distribución

## Entregado en esta rama
- Almacenes y proveedores aislados por clínica, con códigos únicos.
- Lotes por producto y almacén, con número, fabricación, vencimiento, cantidad decimal, coste y proveedor.
- Libro de movimientos con referencias de compra y transferencia; no hay endpoints para editar o borrar movimientos.
- Órdenes de compra con líneas, recepción parcial/completa, validación de vencimientos y límite de unidades recibidas.
- Transferencias atómicas entre almacenes, con movimientos pareados y validación de saldo y caducidad.
- Resumen de stock y alertas de vencimiento.
- Permiso específico pharmacy_inventory, distinto del catálogo.
- Migración aditiva 0051; el inventario legado permanece intacto.

## Endpoints
- GET/POST /api/v1/pharmacy/operations/warehouses
- GET/POST /api/v1/pharmacy/operations/suppliers
- GET /api/v1/pharmacy/operations/batches
- GET /api/v1/pharmacy/operations/stock-summary
- GET /api/v1/pharmacy/operations/expiry-alerts
- POST /api/v1/pharmacy/operations/purchase-orders
- POST /api/v1/pharmacy/operations/purchase-orders/{id}/receive
- POST /api/v1/pharmacy/operations/transfers

## Reglas de control
- Las referencias de producto, proveedor, almacén, lote y orden se validan dentro del tenant efectivo.
- No se aceptan lotes vencidos al recibir ni cantidades superiores a las pendientes.
- El lote conserva su fecha de vencimiento; no se puede reutilizar el mismo identificador con otra fecha.
- Las transferencias se registran con salida y entrada en una misma transacción.
- Se conservan registros y trazabilidad; los movimientos son de solo inserción.
- No se ha realizado migración automática del stock legado porque no contiene trazabilidad de lote suficiente.

## Pendiente para siguientes fases
Devoluciones, ajustes supervisados, inventario cíclico, FEFO en dispensación, integración con prescripción y POS, costes contables y reportes avanzados. El estado de este bloque depende de CI verde y revisión de seguridad; no constituye autorización regulatoria.
