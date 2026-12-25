# Fase 22 — Seguridad y operaciones de producción

## Estado
Implementación en la rama aislada `audit/medical-files-consents`. El cierre depende de CI verde sobre el SHA final y de resolver las comprobaciones operativas documentadas. No se autoriza despliegue ni merge.

## Hallazgos y cambios de esta fase

### 1. Persistencia de archivos médicos
- El almacenamiento de adjuntos usa el filesystem local mediante `UPLOAD_DIR`; un contenedor o disco efímero no garantiza conservar documentos médicos tras reinicios, reemplazos o despliegues.
- Se añade `UPLOAD_STORAGE_DURABLE`, desactivado por defecto.
- En `production`, `staging` y `prod`, el backend ahora aborta el arranque si no se confirma explícitamente almacenamiento privado persistente y restaurable.
- También exige que `UPLOAD_DIR` sea una ruta absoluta y que `MAX_UPLOAD_MB` sea positivo.
- La variable solo debe activarse después de montar el almacenamiento durable y completar una prueba independiente de restauración de archivos. No basta con marcarla como true.

### 2. Validación de Redis
- La comprobación de arranque ya no acepta una cadena Redis vacía o sin hostname.
- Redis compartido sigue siendo obligatorio en producción para que los límites de abuso sean coherentes entre workers.
- La aplicación no cambia a almacenamiento de rate limits en memoria como fallback de producción.

### 3. Redacción de logs
- Se conserva la redacción recursiva por nombre de campo para credenciales y datos clínicos.
- Se amplía la sanitización de texto libre para ocultar bearer credentials, JWT, contraseñas/tokens en formato clave-valor, emails y parámetros sensibles de URL.
- La redacción es una defensa adicional, no permiso para registrar datos clínicos. Los logs generales deben seguir usando eventos estructurados y nunca incluir notas, diagnósticos, documentos, identificadores de pacientes ni cuerpos de peticiones.

### 4. Operaciones de recuperación
- Se mantienen los scripts de backup PostgreSQL cifrado con age y restauración explícita a una base vacía.
- El respaldo de base de datos y el de archivos médicos son responsabilidades separadas; ambos necesitan retención, acceso restringido y simulacros de restauración.
- La restauración debe probarse en un entorno aislado y con datos sintéticos antes de considerar recuperable el servicio.

## Pruebas añadidas
- Arranque de producción con almacenamiento persistente explícitamente declarado.
- Rechazo de Redis ausente o sin endpoint.
- Rechazo de almacenamiento no durable, ruta relativa y límite de subida inválido.
- Redacción de tokens, bearer credentials, emails y valores sensibles en texto libre.

## Bloqueos que deben permanecer cerrados
- No se ha configurado un proveedor Redis real ni un almacenamiento privado persistente en Render.
- No se ha realizado una restauración de archivos médicos desde el proveedor de almacenamiento de producción.
- Por tanto, no se debe activar `UPLOAD_STORAGE_DURABLE=true` ni desplegar el backend como producción hasta resolver esas dependencias.
- No se han configurado secretos, servicios de pago, Render ni Neon desde esta fase.
- No se ha hecho merge a `main` ni se ha desplegado.

## Criterios de cierre técnico
1. CI completo verde sobre el último commit de esta fase.
2. Pruebas backend, frontend, PostgreSQL, navegador, Docker y backup/restore sin regresiones.
3. Confirmar que el arranque productivo falla de forma segura cuando falta almacenamiento durable.
4. Mantener documentados los bloqueos de infraestructura externa; no declarar lanzamiento comercial ni cumplimiento normativo por pasar CI.
