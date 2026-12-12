# Fase 1 — Auditoría de arquitectura SaaS

**Proyecto:** Clinic / Clinix Health Suite  
**Objetivo comercial:** SaaS B2B global, con suscripciones mensuales y anuales por clínica.  
**Repositorio:** `dannyanl/clinic-monorepo-test`  
**Rama auditada:** `audit/medical-files-consents`  
**Commit auditado:** `8b6459db1bec5f5100da10809801d448e3f76c3f`  
**PR de referencia:** #1 (permanece abierto y en borrador).  
**Alcance:** análisis de arquitectura, inventario, brechas y decisiones de diseño. Esta fase no cambia código de producción, no fusiona el PR y no despliega.

---

## 1. Resumen ejecutivo

El repositorio contiene una aplicación clínica funcional con una base multi-tenant parcial y controles de seguridad ya trabajados. No es necesario reconstruirla desde cero. Sí es necesario separar claramente tres dominios que hoy están mezclados o incompletos:

1. **Operación clínica:** pacientes, profesionales, citas, historias, documentos y pagos por servicios médicos.
2. **Plataforma SaaS:** organizaciones, sedes, membresías, planes, suscripciones, facturas, cobros recurrentes, límites y ciclo de vida de clientes.
3. **Operación de plataforma:** administración global, soporte, métricas técnicas, auditoría, observabilidad y continuidad.

La arquitectura recomendada es inicialmente un **monolito modular multi-tenant**, no microservicios. Esto reduce coste operativo, complejidad de despliegue y riesgo de consistencia mientras el producto y su mercado se validan.

**Conclusión:** la base técnica es reutilizable, pero la arquitectura comercial SaaS todavía requiere trabajo sustancial antes de aceptar clientes de pago de forma autónoma.

## 2. Inventario técnico verificado

### Backend

- FastAPI.
- SQLAlchemy 2 y PostgreSQL.
- Alembic para migraciones.
- Pydantic Settings para configuración.
- JWT con access/refresh tokens.
- Redis configurado para rate limiting compartido en producción.
- Stripe, Mercado Pago y PayPal aparecen como integraciones de pagos clínicos.
- SMTP, Twilio, Sentry y almacenamiento de archivos.
- Separación por módulos en `app/api`, `app/core`, `app/models`, `app/schemas` y `app/services`.

### Frontend

- React 18, TypeScript y Vite.
- React Router.
- TanStack Query.
- Zustand.
- Axios.
- Vitest y Testing Library.
- Diccionarios de interfaz disponibles en inglés, español, portugués y francés.

### Persistencia y despliegue

- PostgreSQL como base principal.
- Migraciones Alembic hasta `0024_consent_signature_retention`.
- Configuración de Render para el backend.
- Dockerfile y Docker Compose para desarrollo.
- CI con pruebas backend, PostgreSQL, typecheck, pruebas frontend y build.

## 3. Capacidades SaaS existentes

| Capacidad | Evidencia encontrada | Evaluación |
|---|---|---|
| Organización/tenant | Modelo `Tenant` con slug, nombre, estado, plan, contacto y dominio | Existe |
| Contexto de tenant | Resolución por `X-Tenant-Slug`, subdominio y dominio personalizado | Parcial |
| Vinculación de identidad | `User.tenant_id` y claim `tid` en JWT | Una organización por usuario |
| Redes de clínicas | `TenantNetwork` y asociación `Tenant.network_id` | Existe parcialmente |
| Roles personalizados | `ClinicRole` y `RolePermission` | Existe |
| Suspensión y restauración | Estado de tenant, invalidación de sesiones y flujo de eliminación lógica | Existe |
| Alta pública de clínica | `/auth/register/admin`, controlado por `ALLOW_PUBLIC_CLINIC_REGISTRATION` | Parcial |
| Administración global | Endpoints y panel de superadministrador | Existe parcialmente |
| Límites por plan | Constantes en `core/plan_enforcement.py` | Básico y codificado |
| Configuración regional | Idioma, moneda y zona horaria en tenant | Parcial |
| Suscripción recurrente | No se encontró entidad ni flujo de suscripción SaaS | Ausente |
| Factura SaaS | No se encontró ciclo de facturación de plataforma | Ausente |
| Portal de facturación | No se encontró flujo de autoservicio para cambiar método de pago o plan | Ausente |
| Métricas SaaS | Estadísticas de plataforma limitadas | Parcial |

## 4. Brechas y riesgos identificados

### P0 — Aislamiento estructural de sedes

**Hallazgo:** `Location` no contiene `tenant_id`; el nombre tiene unicidad global y los endpoints `/locations` consultan, crean, actualizan y eliminan registros sin filtrar por organización.

**Impacto:** una entidad que representa una sede no está modelada como recurso propiedad de una clínica. Además, agendas y citas referencian `location_id`. Esto puede producir exposición o asociación cruzada de sedes.

**Tratamiento:** resolver en Fase 2. Añadir propiedad de tenant, índices/constraints compuestos, backfill seguro, autorización en todos los endpoints y validación de que médico, cita, agenda y sede pertenecen a la misma organización. Antes de migrar, inventariar y asignar los registros históricos a su clínica correcta.

### P0 — Modelo de membresía insuficiente para grupos globales

**Hallazgo:** `User` tiene un único `tenant_id` y `email` globalmente único. No se encontró una entidad de membresía que permita a una identidad participar en varias clínicas con roles distintos.

**Impacto:** el mismo profesional no puede tener una identidad reutilizable con acceso a varias organizaciones mediante membresías independientes. La red de clínicas actual agrupa tenants, pero no sustituye el control de membresías.

**Tratamiento:** diseñar en Fase 2 un modelo de identidad y membresía explícito. Definir la estrategia de migración sin duplicar usuarios ni romper JWT, sesiones, historial clínico o auditoría. Las membresías deben ser revocables y tener rol/estado propio.

### P0 — Entidad de sede global

**Hallazgo relacionado:** `Specialty` también tiene nombre globalmente único y no tiene `tenant_id`. Puede ser un catálogo compartido intencional, pero no soporta especialidades personalizadas por clínica.

**Tratamiento:** decidir en Fase 2 si será catálogo global de referencia, catálogo tenant-scoped o modelo híbrido con especialidades globales y activación/configuración por clínica. No convertirlo automáticamente en tenant-scoped sin revisar datos y contratos de API.

### P0 — Pagos clínicos no son facturación SaaS

**Hallazgo:** `Payment` está vinculado a una cita y tiene unicidad por `appointment_id`. `payment_service.py` crea cobros por citas con proveedores externos. No se encontraron modelos `Subscription`, `Invoice`, `Plan`, `UsageCounter` ni un portal de facturación de la plataforma.

**Impacto:** no se puede cobrar, renovar, suspender por impago ni conciliar de forma fiable una suscripción de una clínica sin mezclarla con los cobros de sus pacientes.

**Tratamiento:** Fase 4. Crear un bounded context independiente de billing SaaS y mantener los pagos clínicos separados. Los webhooks deben ser idempotentes, verificarse criptográficamente y reconciliarse con el proveedor.

### P1 — Planes codificados y nomenclatura inconsistente

**Hallazgo:** `plan_enforcement.py` define `starter/pro/enterprise`, mientras que una pantalla administrativa antigua ofrece `free/basic/professional/enterprise`. Los límites están en constantes de código y `Tenant.plan` es un string.

**Impacto:** cambiar precios, límites o características requiere despliegue; distintas pantallas pueden asignar planes que el backend interpreta como Starter.

**Tratamiento:** Fase 4. Catálogo de planes versionado/configurable, claves estables, entitlements centralizados, historial de cambios y reglas de transición. La autorización de funciones debe consultar el entitlement efectivo, no confiar en el frontend.

### P1 — Onboarding no equivale a contratación

**Hallazgo:** existe registro de administrador de clínica, pero está desactivado por defecto y al habilitarse crea un tenant Starter y su administrador. No se encontró un proceso transaccional de checkout + alta + trial + verificación de dominio + activación de suscripción. El alta de superadministrador es otro flujo manual.

**Impacto:** el registro no lleva a un cliente desde la selección del plan hasta una cuenta comercial plenamente configurada.

**Tratamiento:** Fase 3 y Fase 4. Onboarding con estados explícitos, transacciones, idempotencia, verificación de correo, protección antiabuso y recuperación ante checkout interrumpido.

### P1 — Internacionalización incompleta

**Hallazgo:** el backend permite idiomas `es/en/pt/fr/de/it`; el frontend carga `en/es/pt/fr`. La lista de monedas es limitada. Tenant almacena idioma, moneda y zona horaria, pero la sede tiene una zona horaria fija por defecto y no pertenece a un tenant.

**Impacto:** las opciones configurables del backend no se corresponden con la experiencia real de interfaz y no hay una política regional completa.

**Tratamiento:** estandarizar locale BCP 47, moneda ISO 4217 y zonas IANA. Definir locale de usuario y tenant, moneda base y moneda de transacción, zona horaria por sede y formato de cantidades/fechas. No inferir país ni moneda desde IP.

### P1 — Configuración de despliegue incompleta para la arquitectura objetivo

**Hallazgo:** el Compose revisado define backend y PostgreSQL, pero no Redis, aunque el backend requiere Redis compartido en staging/producción. El arranque de la aplicación llama a `init_db()`/ `create_all` además de existir migraciones Alembic.

**Impacto:** el entorno local no reproduce todos los servicios compartidos y el ciclo de vida del esquema puede resultar ambiguo.

**Tratamiento:** definir perfiles de desarrollo, test y producción; incorporar Redis local; mantener Alembic como autoridad de esquema y evitar `create_all` en producción. La ejecución de migraciones debe ser un paso controlado de release, no un efecto lateral de cada worker.

### P2 — Observabilidad y operaciones SaaS

**Hallazgo:** hay Sentry, logs estructurados y scheduler, pero no se encontró una especificación de SLO, medición de uso por tenant, límites de almacenamiento, colas de trabajo durables, outbox de eventos ni flujo de soporte SaaS completo.

**Tratamiento:** Fases 5, 8 y 11. Añadir métricas operativas sin PHI, trazabilidad de trabajos, alertas, cuotas, exportaciones, backups y restauraciones verificadas.

## 5. Arquitectura objetivo

### 5.1 Monolito modular

Mantener una aplicación backend desplegable, separada por dominios:

- `identity_access`: identidad, autenticación, membresías y permisos.
- `organizations`: tenants, sedes, redes, dominios y onboarding.
- `clinical`: pacientes, profesionales, EHR, citas y documentos.
- `platform_billing`: planes, suscripciones, facturas y cobros SaaS.
- `clinical_billing`: cobros de pacientes por servicios médicos.
- `notifications`: correo, SMS y preferencias.
- `compliance_audit`: auditoría, privacidad, retención y exportaciones.
- `platform_admin`: operaciones globales, métricas y soporte.
- `analytics_ai`: informes y asistencia inteligente bajo autorización.

No extraer servicios a microservicios hasta que exista una necesidad operativa y de escala demostrable.

### 5.2 Modelo lógico de organización

```text
Platform
  └── Tenant (organización / cliente SaaS)
       ├── TenantMembership ── User
       ├── Subscription ── Plan / Entitlements
       ├── Location (una o varias sedes)
       │    ├── Schedules
       │    └── Appointments
       ├── Staff / Doctors
       ├── Patients
       └── TenantSettings / Branding
```

Las redes de clínicas deben tener reglas explícitas de administración compartida. Pertenecer a una red no debe conceder acceso implícito a datos médicos de otros tenants.

### 5.3 Billing SaaS separado del cobro clínico

Entidades objetivo a diseñar en Fase 4:

- `Plan` y `PlanVersion`.
- `PlanEntitlement` o catálogo de características y límites.
- `Subscription` con estado, período, trial y proveedor.
- `SubscriptionItem` si se necesitan cantidades o complementos.
- `Invoice` y líneas de factura.
- `BillingPayment` y referencias del proveedor.
- `BillingWebhookEvent` con unicidad proveedor/evento.
- `UsageRecord` o contadores por período.
- `BillingAccount` para datos fiscales y método de pago tokenizado.

No reutilizar `Payment` de citas como entidad de suscripciones.

Estados mínimos a evaluar: `trialing`, `active`, `past_due`, `canceled`, `unpaid`, `suspended` y `pending_deletion`. El acceso a los datos clínicos debe preservarse durante disputas comerciales y períodos de gracia conforme a contrato y ley; una suspensión de suscripción no debe borrar historias clínicas.

### 5.4 Tenancy y autorización

- Resolver el tenant desde una fuente confiable y validar siempre la pertenencia contra la identidad autenticada.
- No confiar en un header enviado por el cliente como prueba de autorización.
- Toda entidad propiedad de una clínica debe tener tenant scope directo o una ruta de propiedad verificable y probada.
- Las operaciones sobre relaciones deben validar ambos extremos: por ejemplo, appointment, doctor, patient y location deben pertenecer al mismo tenant permitido.
- Aplicar restricciones únicas compuestas donde la unicidad sea por organización.
- Considerar Row-Level Security de PostgreSQL como defensa adicional futura, no como sustituto de autorización de aplicación.
- Superadmin debe administrar metadatos de plataforma y métricas agregadas; no debe tener acceso rutinario a PHI.

## 6. Estrategia de migración y compatibilidad

1. No alterar registros históricos por suposición. Inventariar y clasificar datos huérfanos o globales.
2. Añadir nuevas columnas nullable y tablas de membresía/ubicación primero.
3. Ejecutar backfills auditables, con conteos antes/después y reporte de excepciones.
4. Añadir índices y constraints después de verificar los datos.
5. Actualizar endpoints para leer y escribir el modelo nuevo.
6. Mantener compatibilidad temporal de API donde sea necesario.
7. Ejecutar pruebas de aislamiento entre dos tenants, dos sedes, usuarios multi-clínica y relaciones cruzadas.
8. Activar restricciones estrictas y retirar rutas antiguas solo después de comprobar tráfico y migración.
9. Probar downgrade cuando sea seguro; para datos de negocio, preferir migración correctiva hacia delante y backups restaurables.
10. Nunca ejecutar migraciones SaaS contra producción sin backup y autorización.

## 7. Dependencias entre fases

| Fase | Depende de | Resultado habilitador |
|---|---|---|
| 1. Arquitectura | Auditoría actual | Decisiones y brechas verificadas |
| 2. Multi-tenancy | Fase 1 | Base organizativa segura |
| 3. Onboarding | Fases 2 y 4 (contrato de estados) | Alta autónoma |
| 4. Billing SaaS | Fases 1 y 2 | Ingresos recurrentes |
| 5. Administración SaaS | Fases 2 y 4 | Operación comercial |
| 6. Módulos médicos | Fase 2 | Experiencia clínica multi-sede |
| 7. Portal paciente | Fases 2 y 6 | Autoservicio seguro |
| 8. Automatizaciones | Fases 3, 4, 6 y 7 | Flujos fiables |
| 9. Facturación e integraciones | Fases 2, 4 y 6 | Procesos integrados |
| 10. Analítica e IA | Fases 2, 6 y 9 | Datos gobernados |
| 11. Operación empresarial | Transversal; consolidación final | Continuidad y cumplimiento |
| 12. Lanzamiento | Fases 3–11 | Venta y activación de clientes |

La ejecución seguirá el orden aprobado en el roadmap. Si una dependencia técnica obliga a adelantar una decisión, se documentará sin declarar completada una fase futura.

## 8. Decisiones que deben quedar fijadas antes de implementar Fase 2

1. **Tenant:** representa la entidad legal/cliente que contrata el SaaS, no una sede física individual.
2. **Location:** representa una sede física perteneciente a un tenant.
3. **Network:** agrupa tenants solo para administración autorizada; no elimina el aislamiento.
4. **User:** identidad global; los accesos a organizaciones se expresan mediante membresías explícitas.
5. **Patient:** debe tener una relación de atención y visibilidad definida por clínica, sin compartir historias entre tenants por defecto.
6. **Plan:** producto comercial con catálogo y entitlements configurables; no un string libre.
7. **Subscription:** contrato de SaaS independiente de pagos por citas.
8. **Locale:** idioma, moneda y zona horaria son configuraciones explícitas y separadas.
9. **Platform admin:** administra el servicio, no historias clínicas de clientes.
10. **Datos:** ninguna migración destructiva sin inventario, backup y prueba de restauración.

## 9. Evidencia y límites de esta auditoría

- Revisión directa del árbol de archivos y del contenido de backend, frontend, modelos, endpoints, configuración, migraciones y CI en el commit auditado `8b6459db1bec5f5100da10809801d448e3f76c3f`.
- El commit auditado de seguridad tuvo CI exitoso en el run #48993077192.
- El commit que incorpora este documento (`163c50a6e6b7fade50dd3ba1591d0c604da065c6`) tuvo CI exitoso en el run #49002968937: backend, integración PostgreSQL y frontend/build.
- La auditoría estática identifica diseño y brechas; no sustituye una prueba dinámica de todos los endpoints ni una revisión de datos reales.
- No se accedió a secretos, base de datos de producción, cuentas de proveedores ni infraestructura productiva.
- No se fusionó ni desplegó ningún cambio.

## 10. Criterios de cierre de Fase 1

- [x] Stack y estructura técnica inventariados.
- [x] Capacidades multi-tenant existentes identificadas.
- [x] Brechas de identidad, sedes, planes y billing identificadas.
- [x] Arquitectura objetivo documentada.
- [x] Estrategia de migración compatible definida.
- [x] Dependencias de fases documentadas.
- [x] Riesgos priorizados para la Fase 2.
- [x] No se alteraron datos ni repositorios originales.

## 11. Revisión independiente y cierre

**Revisión realizada:** 2026-12-12.

- [x] Se releyó el documento publicado y se comprobó que el archivo existe en la rama acordada.
- [x] Se contrastaron los hallazgos principales con los modelos `Tenant`, `User`, `Location`, `Specialty` y `Payment`, el servicio de pagos, `plan_enforcement.py`, los endpoints de sedes y el módulo i18n.
- [x] Se confirmó que `Location` carece de `tenant_id` y que sus operaciones consultadas no aplican filtro de tenant.
- [x] Se confirmó que `User` tiene `tenant_id` singular y correo globalmente único.
- [x] Se confirmó que `Payment` está vinculado de forma única a una cita y que `payment_service.py` procesa pagos de citas, no suscripciones SaaS.
- [x] Se confirmó que los límites de planes se mantienen en constantes y que los identificadores de plan existentes requieren normalización.
- [x] Se confirmó que el frontend carga actualmente cuatro diccionarios (inglés, español, portugués y francés); la compatibilidad adicional anunciada por backend no equivale a una interfaz traducida.
- [x] CI del commit de documentación #49002968937 completado con conclusión `success`: backend, integración PostgreSQL y frontend/build.
- [x] El PR #1 sigue abierto, en borrador, sin conflictos reportados y sin fusionarse.
- [x] No se realizaron cambios de código de aplicación, migraciones de base de datos ni despliegues durante esta fase.

**Observaciones de precisión:** los hallazgos P0/P1 representan bloqueos para la arquitectura SaaS objetivo, no una afirmación de que la aplicación clínica actual esté inoperativa. El análisis es estático y no certifica cumplimiento regulatorio ni sustituye pruebas dinámicas sobre datos productivos. La integración de especialidades debe decidirse explícitamente en Fase 2, dado que puede ser un catálogo global intencional.

**Resultado final: FASE 1 CERRADA.** La arquitectura existente, las brechas, las decisiones de diseño, las dependencias y la estrategia de migración están documentadas y revisadas. El siguiente trabajo autorizado por el roadmap es la Fase 2: Multi-tenancy avanzado. El PR continúa en borrador; no se ha fusionado ni desplegado.
