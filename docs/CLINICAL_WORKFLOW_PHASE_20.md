# Fase 20 — Privacidad y gestión integral de datos

**Estado:** CERRADA TÉCNICAMENTE tras CI completo satisfactorio. La validación manual visual, revisión legal/operativa y comprobaciones previas al uso de datos reales siguen siendo requisitos de lanzamiento.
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

## Validación CI final

- Commit de código validado: `d0e1c7e93c19bcf16b7334b8cd2bee90fc5e7b31`.
- GitHub Actions push run #988 (`50380558933`): **7/7 jobs correctos**.
- `backend-tests`: **308 passed, 7 skipped**, sin fallos.
- `frontend-checks`: TypeScript, tests y build satisfactorios.
- `clinical-workflow-postgres`: migraciones y aceptación clínica sobre PostgreSQL satisfactorias.
- `postgres-2fa-integration`: satisfactorio.
- `browser-smoke`: satisfactorio.
- `docker-build`: build y smoke del stack completos satisfactorios.
- `backup-restore-drill`: backup cifrado, restauración aislada, integridad y protección de destino no vacío satisfactorios.
- Corrección que permitió el pase: el fixture del segundo administrador de privacidad ahora lo desactiva al terminar, evitando contaminar la base compartida de pruebas y preservar el test de último administrador activo.
- No se ha realizado merge ni despliegue; Render y Neon permanecen sin cambios.

## Limitaciones y requisitos antes del lanzamiento

- Las pruebas de retención comprueban aislamiento entre dos clínicas; se requiere ampliar pruebas de aislamiento cruzado para cada operación de solicitudes, exportación y revisión.
- Los documentos legacy almacenados fuera de PostgreSQL se exportan como metadatos, no como binarios. Deben migrarse o re-subirse antes de prometer portabilidad binaria completa.
- La inspección visual manual de todas las pantallas, roles, dispositivos y navegadores sigue pendiente.
- Deben definirse y validar con asesoría competente las políticas de conservación, supresión, contratos y requisitos de privacidad por jurisdicción.
- Antes de datos reales: revisar y aplicar migraciones de forma controlada, verificar backups y recuperación, almacenamiento, límites de tamaño, retención y procedimientos de incidentes.
- Esta fase no acredita cumplimiento HIPAA, GDPR ni certificación legal.

## Restricciones de lanzamiento

No se ha hecho merge a `main`, no se han modificado Render ni Neon y no se ha desplegado. Esta fase no acredita cumplimiento HIPAA, GDPR ni certificación legal.
