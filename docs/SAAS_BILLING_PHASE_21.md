# Fase 21 — Facturación SaaS y suscripciones

## Estado
En desarrollo. Entregas técnicas 1 y 2 implementadas; la fase sigue abierta hasta completar los cambios de plan, pruebas de proveedor y validación integral.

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

## Entrega 2: orden y conciliación de webhooks
- Se añade la migración `0040_saas_webhook_ordering` con marcas `last_event_created` en suscripciones y facturas.
- Los eventos Stripe antiguos no pueden revertir el estado de suscripción o factura guardado por un evento posterior.
- Se manejan explícitamente `invoice.voided` y `invoice.marked_uncollectible`, además de finalización, pago, fallo y acción requerida.
- Se amplía la integración PostgreSQL para verificar que ambas columnas existen en el head de Alembic.
- Se añade una prueba unitaria del comparador de orden temporal.
- La marca temporal de Stripe tiene resolución de segundos; eventos distintos con el mismo segundo no tienen orden total deducible solo del campo `created`. Para conciliación fuerte de esos casos se debe recuperar el objeto actual desde Stripe.

## Estado de la interfaz
- Existe una pantalla de facturación con catálogo, selector mensual/anual, estado actual, uso, facturas, portal de pago y cancelación al final del periodo.
- El cambio de plan de una suscripción de pago no se ejecuta directamente en la aplicación; depende de las capacidades habilitadas en el portal de Stripe. No se ha verificado esa configuración ni un cambio real en modo test.

## Correcciones de revisión adicional
- El fallo al crear una sesión de Checkout ya no consulta una variable de webhook fuera de alcance.
- Si la llamada a Stripe falla, la suscripción local permanece `incomplete`: un error de red no demuestra que Stripe no haya creado la sesión, y conservar el estado permite reintentar con la misma clave de idempotencia.
- `checkout.session.expired` ahora respeta `last_event_created` y no puede hacer retroceder el estado por un evento antiguo.
- Se añadieron pruebas para el fallo simulado del proveedor y para eventos de expiración antiguos y recientes.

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
