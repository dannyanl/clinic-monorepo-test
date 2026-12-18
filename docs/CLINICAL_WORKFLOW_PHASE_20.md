# Fase 20 — Privacidad y gestión integral de datos

**Estado:** implementación terminada; validación CI pendiente (no cerrada).
**Rama:** `audit/medical-files-consents`
**Entorno:** datos sintéticos y CI aislado. No desplegado.

## Alcance

- Portabilidad de datos personales y clínicos del titular autenticado.
- Solicitudes de exportación, rectificación y supresión/cierre.
- Revisión por personal administrador de la misma clínica.
- Rectificación limitada a identidad/contacto; no se alteran diagnósticos ni notas clínicas.
- Revocación de acceso y ocultación del perfil al aprobar supresión, preservando registros clínicos, financieros, consentimientos firmados y auditoría que puedan estar sujetos a conservación.
- Políticas de retención por clínica y categoría, con vista previa y bloqueo legal.
- Auditoría de accesos PHI y de operaciones administrativas.

## Implementación verificada en código

La rama ya contenía el módulo `/api/v1/compliance`, el modelo `DataExportRequest`, `DataRetentionPolicy`, `PHIAccessLog`, la interfaz de autoservicio y la pestaña administrativa GDPR. Se revisaron los contratos frontend/backend y los límites de acceso por tenant.

Cambios añadidos en esta fase:
- Endpoint `POST /compliance/data-requests/{id}/start-review` para reclamar una solicitud pendiente y moverla a `in_review`.
- Bloqueo de la solicitud durante la transición con `SELECT FOR UPDATE`, impidiendo que dos administradores reclamen simultáneamente la misma solicitud.
- La pestaña administrativa inicia la transición a revisión antes de abrir el diálogo de decisión.
- La decisión final también bloquea la fila para serializar revisiones concurrentes.
- Una solicitud en revisión queda asignada al administrador que la reclamó; otro administrador no puede apropiarse ni resolverla.
- El titular puede consultar las notas de decisión de sus propias solicitudes.
- La descarga aprobada marca la solicitud como completada y refleja ese estado en el JSON entregado.
- La exportación explicita que los adjuntos clínicos legacy alojados fuera de PostgreSQL se entregan como metadatos, no como contenido binario.
- Pruebas añadidas para rechazar campos de rectificación no permitidos y cambios vacíos, validar la vista previa de retención con legal hold y comprobar que la exportación no expone secretos de autenticación.

## Contratos principales

- `POST /compliance/data-requests`
- `GET /compliance/me/data-requests`
- `GET /compliance/data-requests`
- `POST /compliance/data-requests/{id}/start-review`
- `POST /compliance/data-requests/{id}/review`
- `GET /compliance/me/data-export.json`
- `GET /compliance/retention-policies`
- `PUT /compliance/retention-policies/{category}`
- `POST /compliance/retention-policies/{category}/preview`

## Seguridad y conservación

- Las solicitudes y exportaciones se limitan al usuario autenticado y a su clínica.
- Las decisiones requieren permiso administrativo; el solicitante no puede revisar su propia solicitud.
- Las rectificaciones aceptan únicamente campos de identidad/contacto permitidos.
- Una solicitud de supresión no ejecuta borrado físico automático.
- Las políticas de retención son exclusivamente de revisión manual: ninguna vista previa borra datos.
- Los logs PHI y de actividad son inmutables mediante eventos del modelo.
- La exportación no contiene hashes de contraseña ni versiones de token.
- Los adjuntos legacy y los documentos cuyo binario reside fuera de PostgreSQL se identifican como metadatos; no se declara una exportación binaria completa.

## Validación pendiente

- Ejecutar y revisar la suite completa de backend, frontend, integración PostgreSQL, navegador, Docker y backup/restore en CI.
- Confirmar los resultados sobre el SHA final, no sobre commits anteriores. El último commit de código de esta fase es `a6a6a2c5d43f5984af313072dd2ec5411b7496a9`; la ejecución de Actions de push #979 (`50202918817`) aparece en estado `pending` y todavía no publica jobs; la ejecución de PR #980 (`50202924207`) fue cancelada por la concurrencia del workflow antes de iniciar las pruebas.
- Si hay fallos, corregirlos y repetir CI.
- Revisar aislamiento multi-tenant en escenarios con dos clínicas y dos administradores.
- Prueba visual manual y revisión legal/operativa por jurisdicción antes de usar datos reales.

## Restricciones de lanzamiento

No se ha hecho merge a `main`, no se han modificado Render ni Neon y no se ha desplegado. Esta fase no acredita cumplimiento HIPAA, GDPR ni certificación legal.
