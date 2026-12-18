# Fase 21 — Facturación SaaS y suscripciones

## Estado
En desarrollo. Primera entrega técnica implementada; no cerrar hasta completar el ciclo de suscripción y validar CI.

## Auditoría inicial
El repositorio ya incluía catálogo de planes, checkout y portal Stripe, cancelación al final del periodo, webhooks con deduplicación por ID, facturas SaaS, contadores de uso y panel de métricas del superadmin. Esta fase amplía esa base; no duplica los módulos existentes.

## Entrega 1: snapshots de precio contratado
- Se añade la migración `0039_saas_price_snapshots`.
- Cada suscripción conserva código y nombre del plan, moneda e importe unitario contratado.
- Las suscripciones preexistentes reciben un backfill desde el catálogo y su intervalo mensual/anual.
- El checkout guarda los datos económicos del plan al iniciar una contratación.
- La vista de facturación de la clínica expone los datos contratados, no el precio actual del catálogo.
- El MRR y el listado del superadmin usan el importe contratado, evitando que una modificación posterior del precio del catálogo reescriba retrospectivamente los ingresos recurrentes.
- Se añade una prueba de regresión que cambia el precio y el nombre del catálogo y comprueba que la suscripción conserva su snapshot.

## Pendiente para cerrar la fase
1. Completar y probar cambios de plan (upgrade/downgrade), prorrateo y cambio mensual/anual.
2. Endurecer webhooks: eventos fuera de orden, conciliación de estados de facturas y recuperación ante fallos transitorios.
3. Verificar renovaciones, pagos fallidos, reintentos y cancelaciones al final del periodo con eventos Stripe simulados.
4. Completar auditoría de límites y permisos de administración SaaS, incluida la protección contra cambios de plan que dejen el uso por encima del límite.
5. Conectar y probar la interfaz de facturación para suscripción, facturas, cambio y cancelación.
6. Añadir pruebas de integración PostgreSQL y mocks deterministas del proveedor; ejecutar CI completa.
7. Documentar configuración de Stripe en modo test y pasos para activar webhooks. No introducir claves ni secretos en el repositorio.

## Restricciones
- No realizar pagos reales ni contratar servicios.
- No configurar secretos de Stripe ni cambiar Render/Neon en esta fase.
- No desplegar ni fusionar a `main`.
- Los tests usan datos sintéticos. No se afirma cumplimiento legal o certificación.
