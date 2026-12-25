# Fase 28 — Gestión completa de consultas médicas

## Objetivo

Completar el flujo operativo de consulta médica sobre el núcleo común de encuentros de la Fase 27, manteniendo separación por clínica, control de permisos y auditoría de acceso a información clínica.

## Incluido

1. **Admisión:** se reutiliza el flujo de citas existente: confirmación, llegada/check-in y vinculación de la consulta a la cita correcta.
2. **Apertura clínica:** el médico asignado crea el encuentro; se conserva la relación paciente, profesional, clínica, sede y cita.
3. **Historia clínica de la consulta:** motivo, resumen, historia de la enfermedad actual, antecedentes médicos/quirúrgicos/familiares, medicación actual y examen físico.
4. **Evaluación y tratamiento:** evaluación clínica, plan terapéutico, indicaciones al paciente y plan/fecha de seguimiento.
5. **Signos vitales:** presión arterial (sistólica/diastólica como pareja), pulso, frecuencia respiratoria, temperatura, saturación, peso, talla y escala de dolor; se almacenan como observaciones fechadas y atribuibles al usuario que las registró.
6. **Cierre:** requiere motivo, evaluación y plan terapéutico documentados. La consulta pasa a completada, se registra quién/cuándo cerró y, si está asociada a una cita en check-in, esta pasa a completada dentro de la misma transacción.
7. **Bloqueo:** una consulta cerrada no admite edición, nuevos signos vitales ni un segundo cierre.
8. **Interfaz:** espacio de trabajo de consulta, edición de nota, captura de signos vitales, seguimiento y cierre; traducciones ES/EN/PT/FR.
9. **Auditoría:** las lecturas y cambios clínicos usan el registro de acceso PHI existente.

## Permisos y seguridad

- Médico: puede trabajar únicamente sobre encuentros asignados a su perfil profesional.
- Administrador clínico: puede gestionar encuentros de su propia clínica.
- Recepción: puede consultar el estado/listado, pero no editar notas, registrar signos vitales ni cerrar consultas.
- Superadmin de plataforma: no obtiene acceso implícito a PHI.
- Se mantienen validaciones de tenant, paciente, médico y cita.
- Los signos vitales tienen validaciones de rango; la presión sistólica y diastólica deben venir juntas.
- La migración añade únicamente campos/tablas; no borra datos existentes.

## Pruebas

- Flujo con cita confirmada, check-in, apertura por médico, registro de signos vitales, actualización de historia clínica y cierre.
- Rechazo de signos vitales inválidos o vacíos.
- Rechazo de cierre con documentación incompleta.
- Bloqueo de cambios y nuevos signos vitales tras cierre.
- Restricción de recepción para escritura clínica.
- Validación de migración en PostgreSQL y regresión de la batería completa.

## Límites deliberados

- No incluye todavía firma electrónica avanzada, enmiendas/versionado de notas cerradas, órdenes/resultados operativos de laboratorio e imagen, protocolos de cirugía, urgencias u hospitalización, ni dispensación de farmacia. Se desarrollan en fases especializadas.
- No se usa para atención real ni para datos reales durante CI; todas las pruebas usan datos sintéticos.
- No se despliega, no se modifica infraestructura y no se activan servicios de pago.

## Migración

- Revision: `0042_consultation_workflow`
- Previous: `0041_clinical_encounter_core`
