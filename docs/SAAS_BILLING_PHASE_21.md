# Fase 21 — Facturación SaaS y suscripciones

## Estado
CERRADA TÉCNICAMENTE en la rama de auditoría, sujeta a CI verde sobre el SHA final. No se ha ejecutado una transacción real ni una sesión Stripe live; la verificación externa en Stripe test mode sigue siendo un gate previo a cualquier piloto comercial.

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
- La marca temporal de Stripe tiene resolución de segundos. Para evitar que dos eventos del mismo segundo se sobrescriban en orden ambiguo, solo se aceptan marcas estrictamente mayores; los empates se ignoran y requieren reconciliación con el objeto actual de Stripe antes de considerarlos resueltos.

## Cambios de plan y prorrateo
- Nuevo endpoint de administrador de clínica `POST /billing/change-plan` para upgrade, downgrade y cambio mensual/anual de una suscripción Stripe activa.
- El endpoint bloquea filas de suscripción durante el cambio, valida plan/intervalo/moneda, recupera el item vigente desde Stripe y crea un Price recurrente para el producto existente.
- Stripe aplica `proration_behavior=create_prorations`; las claves de idempotencia hacen reintentable el cambio y evitan duplicar modificaciones por reintentos concurrentes.
- El snapshot económico y el plan local se actualizan tras una respuesta satisfactoria del proveedor. El webhook `customer.subscription.updated` reconcilia plan, moneda, importe e intervalo a partir de los metadatos del Price.
- Se rechaza el cambio si el consumo actual excede cualquiera de los límites del plan destino. El error devuelve las métricas en conflicto para que la clínica pueda reducir uso antes del downgrade.
- La interfaz `frontend/src/pages/Clinic/Billing.tsx` conecta el selector con el endpoint y muestra errores de conflicto; para clínicas sin suscripción de pago conserva el checkout inicial.
- Cambios de moneda y paso directo a un plan gratuito no se realizan por este endpoint; requieren un flujo de checkout/cancelación separado.

## Webhooks, checkout y recuperación
- El error de red al crear Checkout ya no consulta una variable de webhook fuera de alcance ni convierte automáticamente la suscripción en expirada. El estado `incomplete` se conserva para reintentar con la misma clave de idempotencia.
- `checkout.session.expired` respeta el orden temporal.
- Los eventos con timestamp estrictamente más reciente pueden cambiar el estado; eventos antiguos y eventos empatados al segundo se ignoran para impedir reversiones ambiguas.
- Se añaden pruebas de handler con Stripe simulado para fallo de Checkout, expiración fuera de orden, fallo de pago, recuperación mediante pago exitoso, evento duplicado, evento antiguo y cancelación.
- Se cubre el cambio de plan con prorrateo y se verifica que se rechace un plan destino cuyos límites son inferiores al uso actual.

## Validación CI de cierre
- SHA de código probado: `8445664571da46576bc32a79417bec30972a7484`.
- GitHub Actions push run #1043 (`50417273134`): 7/7 jobs correctos.
- GitHub Actions pull request run #1044 (`50417280875`): 7/7 jobs correctos.
- Backend: 315 passed, 7 skipped.
- Frontend TypeScript/tests/build, integración clínica PostgreSQL, PostgreSQL + 2FA, browser smoke, Docker build + stack smoke y backup/restore cifrado: correctos.
- La primera ejecución de revisión detectó dos fallos de prueba en el mock Stripe y el orden de validación de límites; ambos se corrigieron antes de las ejecuciones verdes finales.
- La rama sigue aislada; no se fusionó a `main`, no se desplegó y Render/Neon no fueron modificados.

## Validación externa pendiente (gate de lanzamiento)
- Ejecutar en Stripe test mode con credenciales de prueba administradas fuera del repositorio: alta, cambio de plan mensual/anual, prorrateo, fallo/reintento, cancelación, portal y reintentos de webhook.
- Verificar configuración de portal, métodos de pago, impuestos, facturación y reglas comerciales por país.
- Configurar y validar secretos/webhooks en el entorno de staging antes de cualquier piloto. Esta fase no añade ni modifica secretos.
- Configurar reconciliación periódica con Stripe para los eventos ignorados por empate de timestamp y para recuperarse de entregas perdidas.
- Confirmar legalmente precios, impuestos, facturas y términos comerciales por jurisdicción.

## Restricciones
- No realizar pagos reales ni contratar servicios.
- No configurar secretos de Stripe ni cambiar Render/Neon en esta fase.
- No desplegar ni fusionar a `main`.
- Los tests usan datos sintéticos. No se afirma cumplimiento legal o certificación.
