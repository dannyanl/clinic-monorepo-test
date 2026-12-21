# Fase 25 — Auditoría funcional y visual de Clinix

**Repositorio:** `dannyanl/clinic-monorepo-test`  
**Rama:** `audit/medical-files-consents`  
**Commit de referencia auditado:** `1ea150f363029226e6d9e2834863d89df843acb8`  
**PR:** #1, abierta y en borrador  
**Fecha:** 2026-12-21  
**Tipo de trabajo:** auditoría estática de arquitectura, backend, frontend, rutas, permisos, modelos y pruebas. No se modifican datos ni infraestructura.

## 1. Resumen ejecutivo

Clinix dispone de una base funcional reutilizable: autenticación, multi-tenancy, usuarios y personal, pacientes, médicos, especialidades, citas, sala de espera, historia clínica básica, recetas simples, documentos, consentimientos, inventario básico, facturación clínica, seguros, pagos, informes y administración SaaS.

Sin embargo, el alcance actual no equivale todavía a un sistema integral de gestión clínica u hospitalaria. Las categorías de cirugía, urgencias y laboratorio existen principalmente como tipos de cita o referencias de catálogo; no tienen todavía los expedientes operativos especializados necesarios. La farmacia tiene algunas bases de inventario y autorización para el rol farmacéutico, pero no un POS ni un ciclo de dispensación completo.

**Conclusión:** conservar el monolito modular actual y evolucionar sobre él. No crear microservicios ni duplicar pacientes, historias clínicas, usuarios o facturación. Las nuevas áreas deben integrarse con un motor asistencial común y conservar separación de permisos, tenant y sede.

## 2. Inventario de capacidades verificadas

| Área | Evidencia actual | Estado observado |
|---|---|---|
| Identidad y acceso | Usuarios, autenticación, MFA/TOTP, sesiones, roles y permisos granulares | Base existente |
| Organizaciones | Tenants, membresías, redes, sedes, branding y onboarding | Existente, con decisiones de evolución pendientes |
| Personal | Alta y gestión de médicos, recepcionistas, enfermeros y farmacéuticos | Parcialmente existente |
| Pacientes | Registro, listado, ficha, documentos y portal | Existente |
| Médicos | Perfil, especialidad, licencia, sede, agenda y telemedicina | Existente |
| Citas | Consulta, seguimiento, telemedicina, cirugía, emergencia, procedimiento, laboratorio y otros como valores de tipo | Parcial |
| Sala de espera | Lista y estado de llegada/atención | Existente |
| Historia clínica | Motivo, diagnóstico, códigos ICD, signos vitales, plan, notas, recetas y adjuntos | Base clínica existente |
| Recetas | Medicamento, dosis, frecuencia, duración e instrucciones; PDF/verificación | Básica |
| Servicios clínicos | Catálogo configurable por tenant, duración, categoría y precio | Base existente |
| Facturación clínica | Facturas, líneas, pagos y reclamaciones de seguro | Base existente |
| Inventario | SKU, artículo, stock agregado, umbral mínimo, coste y movimientos | Básico |
| Farmacia | Tipos OTC/Rx/suministro y movimiento vinculado a receta | Parcial, insuficiente para operar una farmacia |
| Laboratorio | Tipo de cita y adjuntos/documentos de paciente | Sin flujo de laboratorio especializado verificado |
| Imagenología | Documentos/adjuntos generales | Sin órdenes, informes ni PACS/DICOM verificados |
| Cirugía | Tipo de cita y reserva de agenda médica | Sin expediente quirúrgico/quirófano verificado |
| Hospitalización | No se identificó modelo o endpoint dedicado | Ausente |
| Urgencias | Tipo de cita | Sin triaje ni flujo de urgencias verificado |
| Rehabilitación/odontología/maternidad | Posibles categorías de servicio y especialidades | Sin módulos especializados verificados |
| SaaS | Planes, suscripciones, facturas SaaS y administración | Base existente; gates comerciales pendientes |
| Internacionalización | Español, inglés, portugués y francés en frontend | Base existente, cobertura por verificar |

## 3. Hallazgos prioritarios

### P0 — Farmacia no constituye todavía un flujo de dispensación y venta completo

**Evidencia:** `InventoryItem` almacena stock agregado, tipo de producto, coste y una fecha de vencimiento única. `InventoryMovement` registra movimientos y puede referenciar una receta. El endpoint de inventario permite el rol `pharmacist`, y el endpoint de personal admite su creación.

**Brechas:**
- No se encontró modelo de lote con cantidades, número de lote, fabricante, fecha de fabricación y vencimiento por lote.
- No se encontró FEFO implementado por lote.
- No se encontró catálogo de proveedores, órdenes de compra ni recepción de mercancía.
- No se encontró entidad de venta POS, detalle de venta, pago, caja, apertura/cierre ni arqueo.
- No se encontró devolución de venta integrada con reembolso y reposición trazable.
- La receta no posee ciclo de dispensación parcial/total, cantidades dispensadas ni estado de surtido.
- El movimiento de inventario permite descontar una cantidad vinculada a receta, pero no acredita por sí solo la dispensación integral ni evita duplicaciones a nivel de cada línea de receta.
- El frontend de inventario es un control de stock/movimientos, no una interfaz de punto de venta.

**Tratamiento:** fase 31. Diseñar catálogo farmacéutico, lotes, movimientos por lote, compras, proveedores, ventas, pagos, caja, devoluciones, receta/dispensación y auditoría. Mantener la venta OTC condicionada a la legislación y bloquear venta sin receta para productos Rx.

### P0 — Cirugía está representada como una cita, no como un episodio quirúrgico

**Evidencia:** `AppointmentType.SURGERY` y duración genérica de agenda. No se encontraron entidades dedicadas a caso quirúrgico, quirófano, equipo, evaluación preoperatoria, anestesia, lista de verificación, registro intraoperatorio o recuperación.

**Tratamiento:** fase 28. Crear un episodio quirúrgico enlazado a paciente, encuentro, cirujano, anestesiólogo, equipo, sede y quirófano. Incluir solicitud, prioridad, programación, valoración preoperatoria, consentimiento versionado, checklist de seguridad, registro intraoperatorio, insumos/medicamentos, incidencias, recuperación y destino/alta. No inferir que una cita de tipo cirugía equivale a una cirugía realizada.

### P0 — Hospitalización y urgencias carecen de dominios operativos propios

**Evidencia:** la cita contempla `EMERGENCY`, pero no se identificó un modelo de triaje, episodio de urgencia, admisión, cama, habitación, traslado, observación o alta hospitalaria.

**Tratamiento:** fase 29. Añadir flujo de triaje y prioridad, episodios de urgencia, admisiones, unidades, habitaciones/camas, movimientos, plan de cuidados, observaciones de enfermería, órdenes y alta. El historial debe distinguir urgencia, observación y hospitalización.

### P0 — Laboratorio e imagenología no tienen ciclo de órdenes y resultados

**Evidencia:** existe `AppointmentType.LAB` y el sistema admite documentos/adjuntos generales; no se encontraron modelos de órdenes de laboratorio, muestras, estados de procesamiento, resultados validados, órdenes de imagen, modalidad, informe radiológico o integración PACS/DICOM.

**Tratamiento:** fase 30. Incorporar órdenes clínicas, catálogo de pruebas/estudios, prioridad, toma y trazabilidad de muestras, estados, resultados estructurados, validación profesional, informes, adjuntos e integración futura con estándares cuando proceda. Separar los resultados preliminares de los validados.

### P1 — Rol Farmacéutico parcialmente reconocido, pero sin experiencia de usuario propia

**Evidencia:** `staff.py` admite `pharmacist`; autenticación reconoce `pharmacist` como rol de sistema; inventario permite ese rol. Sin embargo, `Role` en `core/permissions.py` no declara FARMACÉUTICO como miembro explícito; la ruta y navegación frontend de inventario permiten admin, recepcionista y médico, pero no farmacéutico. No hay dashboard ni POS del farmacéutico.

**Tratamiento:** fase 31. Unificar catálogo de roles backend/frontend, permisos por recurso y acciones, rutas protegidas, navegación y dashboard. Aplicar mínimo privilegio: el farmacéutico no debe obtener acceso general a diagnósticos o historias clínicas; solo a los datos mínimos necesarios para dispensar una receta. Los permisos de inventario deben diferenciar consulta, dispensación, ajuste, compras, ventas y administración.

### P1 — Tipos de cita tienen una pantalla sin ruta ni API correspondiente

**Evidencia:** existe `AppointmentTypesPage.tsx`, y `navConfig.ts` contiene `/appointment-types`; `App.tsx` no registra esa ruta ni importa la página. La pantalla llama a `/appointments/types`, pero el endpoint backend `appointments.py` no contiene rutas `/types`.

**Tratamiento:** fase 27 o fase 25 si se confirma como defecto vigente en la prueba runtime. Decidir si se elimina la pantalla huérfana o se implementa el CRUD completo. Preferencia: catálogo de servicios/encuentros configurable por tenant, sin mantener dos catálogos que se contradigan (`ClinicService` y tipos de cita).

### P1 — Catálogo de servicios y tipo de cita no están suficientemente diferenciados

**Evidencia:** `ClinicService` ya permite categoría, duración y precio por tenant; `AppointmentType` es un enum fijo. Ambos conceptos pueden representar partes diferentes del flujo, pero la frontera no está documentada.

**Tratamiento:** fase 27. Definir:
- Tipo de encuentro: consulta inicial, seguimiento, teleconsulta, urgencia, procedimiento, cirugía, etc.
- Servicio facturable: consulta de especialidad, análisis, estudio, procedimiento, terapia, etc.
- Recurso: profesional, sala, equipo, quirófano o cama.
- Episodio asistencial: conjunto de actos clínicos que forman una atención.

Evitar usar una única etiqueta para resolver agenda, documentación clínica, recursos y facturación.

### P1 — Historia clínica no equivale todavía a un modelo completo de encuentros

**Evidencia:** `MedicalRecord` contiene motivo, diagnóstico, signos vitales, tratamiento, notas, recetas y adjuntos, y se relaciona uno-a-uno con una cita. No se verificó una entidad de encuentro con estados, autoría/versionado por sección, órdenes, problemas activos, alergias estructuradas y continuidad entre múltiples servicios.

**Tratamiento:** fase 27. Definir un encuentro clínico común con estados y trazabilidad, conservar el registro histórico y enlazar consulta, órdenes, resultados, recetas, cirugía, hospitalización y seguimiento. No sobrescribir notas firmadas; las correcciones deben ser adendas auditadas.

### P1 — Roles clínicos adicionales no están normalizados

**Evidencia:** el personal permite médico, recepcionista, enfermero y farmacéutico; no se identificaron roles de sistema explícitos para cirujano, anestesiólogo, instrumentista, técnico de laboratorio, radiología, fisioterapia u odontología.

**Tratamiento:** usar perfiles profesionales y permisos configurables, no crear una proliferación rígida de roles si la misma persona puede desempeñar varias funciones. Registrar credenciales/licencias donde la jurisdicción lo exija y aplicar separación de funciones para firma y validación clínica.

### P1 — Especialidades y sedes necesitan política clara de alcance

**Evidencia:** las especialidades se consultan como catálogo global y tienen unicidad por nombre; las sedes sí contienen tenant_id. La arquitectura ya documenta esta decisión como pendiente.

**Tratamiento:** mantener un catálogo global de referencia con activación/configuración por tenant y permitir alias o especialidades personalizadas por clínica mediante una capa tenant-scoped. Validar que todas las relaciones de profesional, agenda, cita, servicio y sede pertenezcan al contexto autorizado.

### P1 — Paneles por rol no cubren aún los nuevos perfiles operativos

**Evidencia:** dashboard y navegación contemplan principalmente admin, médico, recepcionista, paciente y superadmin. El frontend no ofrece un workspace específico de farmacia, laboratorio, enfermería, cirugía o radiología.

**Tratamiento:** fase 26/31 y fases de cada módulo. Definir dashboard por rol con tareas pendientes, alertas y métricas mínimas, sin exponer PHI que no sea necesaria para el trabajo.

## 4. Arquitectura funcional recomendada

Mantener un **motor asistencial común** y añadir dominios especializados:

1. **Identidad y acceso:** usuarios, membresías, credenciales, roles y permisos.
2. **Organización:** tenant, sede, departamento, servicio, recursos y configuración regional.
3. **Paciente:** identidad, contactos, antecedentes, alergias, consentimientos y documentos.
4. **Encuentro asistencial:** motivo, evaluación, notas, diagnósticos, plan, órdenes, responsables y estados.
5. **Agenda y recursos:** citas, turnos, profesionales, salas, quirófanos, equipos y camas.
6. **Dominios especializados:** cirugía, urgencias, hospitalización, laboratorio, imagenología, farmacia y rehabilitación.
7. **Facturación clínica:** catálogo de servicios, facturas, cobros, aseguradoras y devoluciones.
8. **Auditoría y privacidad:** acceso a PHI, cambios, firmas, consentimientos, retención y exportación.

Todos los episodios deben enlazar al paciente y al tenant correspondiente. Las sedes, profesionales y recursos asociados deben validarse en el mismo ámbito de acceso.

## 5. Matriz de dependencias del roadmap

| Fase | Dependencia principal | Resultado esperado |
|---|---|---|
| 25 Auditoría | Rama actual y código existente | Inventario, defectos, arquitectura y criterios de aceptación |
| 26 UX | Hallazgos de fase 25 | Navegación y dashboards por rol |
| 27 Motor asistencial | Pacientes, citas, EHR y servicios | Encuentros y flujos clínicos configurables |
| 28 Cirugía | Motor asistencial + agenda/recursos + consentimientos | Ciclo quirúrgico completo |
| 29 Hospitalización/urgencias | Motor asistencial + sedes/recursos | Triaje, admisión, camas, evolución y alta |
| 30 Laboratorio/imagenología | Órdenes y documentos + motor asistencial | Muestras, resultados, estudios e informes |
| 31 Farmacia/POS | Inventario + recetas + facturación + permisos | Lotes, compras, dispensación, ventas, caja y devoluciones |
| 32 Especialidades/procedimientos | Motor asistencial + catálogo de servicios | Flujos específicos reutilizables |
| 33 SaaS | Tenancy y módulos estabilizados | Planes, límites y módulos contratables |
| 34 Seguridad | Todos los dominios y roles | Aislamiento, auditoría, consentimientos y protección de PHI |
| 35 IA | Datos clínicos gobernados y permisos | Asistencia supervisada y automatización segura |
| 36 Validación comercial | Fases anteriores + gates legales/operativos | Aceptación integral y demostración honesta |

## 6. Criterios de aceptación de la Fase 25

- [x] Revisado el árbol de backend y frontend de la rama auditada.
- [x] Revisados modelos centrales de usuario, roles, citas, historia clínica, inventario y servicios.
- [x] Revisados endpoints centrales de autenticación/permisos, personal, citas, EHR, inventario y servicios.
- [x] Revisados navegación y rutas frontend, incluyendo la discrepancia de tipos de cita.
- [x] Identificadas brechas de farmacia, cirugía, urgencias, hospitalización, laboratorio e imagenología.
- [x] Definidas dependencias de las fases 26–36.
- [x] Se solicitó revisión visual al usuario; indicó que hasta el momento no ha observado problemas. No se reportaron defectos visuales adicionales. Esto no equivale a una inspección visual independiente con capturas de todos los roles.
- [x] Se revisaron las pruebas automatizadas existentes y el resultado de CI para el commit documental; los flujos clínicos Postgres, browser smoke y backend están incluidos en los workflows. La validación de aceptación manual de cada módulo especializado se realizará al implementar sus fases correspondientes.
- [ ] Revisar el diff completo y la historia de la rama frente a main antes de cualquier fusión.

## 7. Estado de CI y repositorio

- Último run observado para el commit auditado: GitHub Actions run `50800263561`, resultado `completed/success`.
- Los 7 jobs reportados anteriormente finalizaron correctamente; esto no certifica integración real de almacenamiento, restauración de producción, correo ni cumplimiento legal.
- PR #1 continúa abierta y en borrador.
- No se ha fusionado la PR ni se ha modificado `main`.
- No se ha desplegado ni modificado Render.
- No se ha modificado Neon ni datos de clientes.
- El repositorio fue observado como público durante esta auditoría. Debe volver a privado manualmente cuando el usuario lo decida.
- La comparación actual indica que la rama de auditoría y `main` están divergidas: la rama auditada está 847 commits por delante y 1 por detrás en la comparación consultada. No se debe fusionar automáticamente; primero hay que revisar la historia y el diff acumulado.

## 8. Límites de esta auditoría

Esta entrega es una revisión estática del código y de la estructura disponible en GitHub. No equivale a:
- prueba manual de cada pantalla en navegador;
- prueba clínica con profesionales;
- prueba de aceptación de una clínica;
- auditoría de penetración independiente;
- revisión legal/regulatoria por país;
- certificación HIPAA, GDPR, SOC 2 o ISO 27001;
- validación de almacenamiento/restore real en proveedores externos.

La auditoría está cerrada como fase de diagnóstico y planificación. La inspección visual independiente y las pruebas de aceptación de los módulos especializados quedan asignadas a sus fases de implementación. La revisión de historia/diff frente a main sigue siendo obligatoria antes de cualquier fusión.
