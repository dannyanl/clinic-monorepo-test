# Fase 27 — Motor asistencial común

**Rama:** feature/phase-27-clinical-core  
**Base de trabajo:** audit/medical-files-consents  
**Objetivo:** ofrecer un núcleo asistencial común para registrar episodios de atención y coordinar diagnósticos, órdenes, procedimientos y derivaciones sin crear un flujo aislado para cada especialidad.

## Alcance funcional

- Encuentros de consulta externa, seguimiento, telemedicina, urgencias, hospitalización, cirugía, procedimientos, laboratorio e imagen.
- Diagnósticos codificados con sistema y código explícitos (por ejemplo, ICD-10/ICD-11).
- Órdenes clínicas tipadas para laboratorio, imagen, medicación, procedimientos y derivaciones.
- Procedimientos planificados o realizados y vinculables a una orden del mismo encuentro.
- Derivaciones por especialidad, profesional o destino externo, con prioridad y estado.
- Seguimiento mediante fecha prevista y plan de tratamiento.
- Vínculo opcional con cita, paciente, profesional y sede, con aislamiento por tenant.

## Implementación inicial

1. Modelo relacional y migración Alembic 0041_clinical_encounter_core.
2. API /api/v1/encounters para crear y consultar encuentros con recursos clínicos asociados.
3. Validación de tenant/paciente/profesional/cita; la cita no puede estar cancelada ni marcada como inasistencia y no admite dos encuentros.
4. Registro de acceso PHI en la misma transacción de escritura/lectura sensible.
5. Pantalla de encuentros con listado y formulario protegido para administración y médicos; recepción queda en modo consulta.
6. Pruebas sintéticas de creación, lectura, recursos asociados, duplicados y restricción de pacientes no asignados; no se incorporan datos reales.

## Reglas de seguridad

- El servidor valida tenant y pertenencia de cada referencia; el cliente no determina el ámbito de acceso.
- Un médico solo puede abrir un encuentro para un paciente con una cita previa asignada y válida (confirmada, registrada o completada); una cita explícita debe pertenecer al mismo paciente y médico y no estar cancelada ni marcada como inasistencia.
- La recepción puede consultar encuentros según permisos, pero no crear ni modificar contenido clínico.
- El superadministrador de plataforma no obtiene acceso implícito a PHI.
- No se eliminan registros clínicos por cascada desde paciente/cita; se preserva la integridad referencial.
- Los nuevos encuentros comienzan en draft o in_progress; el cierre clínico y las transiciones controladas requieren una subfase de ciclo de vida con auditoría inmutable.

## Integraciones previstas

- **Consulta externa:** historia clínica, diagnósticos, tratamiento y seguimiento.
- **Urgencias:** clasificación/triage, prioridad y episodios de atención urgentes.
- **Hospitalización:** admisión, ubicación/cama, evolución y alta.
- **Cirugía:** evaluación preoperatoria, consentimiento específico, lista de verificación, procedimiento, anestesia y recuperación.
- **Laboratorio e imagen:** órdenes, toma/realización, resultados y validación.
- **Farmacia:** órdenes de medicación conectadas a prescripción, dispensación e inventario; el rol farmacéutico y su autorización granular se implementan en la fase específica de farmacia, no mediante permisos amplios en esta fase.

## Límites de esta entrega inicial

Esta fase entrega el núcleo común de datos y API y una primera pantalla de registro/consulta. Quedan para las siguientes fases: transiciones controladas de estado y cierre, firma y bloqueo de notas, órdenes/resultados de laboratorio e imagen, flujos operativos de cirugía/urgencias/hospitalización, conciliación de medicación y conexión transaccional con farmacia. La pantalla actual no sustituye esos módulos especializados ni protocolos clínicos y no debe usarse todavía para operar atención real.

## Seguridad operativa

No se modifica main, no se fusiona la PR anterior, no se despliega a Render/Neon y no se contratan servicios. Las pruebas usan únicamente datos sintéticos.


## Validación CI

La revisión de código en el commit c8b2d07f7ba1391fe890c81c7ab00f3edc8523de quedó validada por la ejecución 1279 de GitHub Actions: 7/7 jobs aprobados (backend, MFA PostgreSQL, frontend, flujos clínicos PostgreSQL, smoke de navegador, Docker y backup/restore). La prueba PostgreSQL también valida que un médico no pueda abrir un encuentro para un paciente sin una cita asignada válida.
