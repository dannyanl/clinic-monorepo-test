# Farmacia Clínica — Bloque 4: MAR/eMAR y administración asistencial

Este bloque introduce el registro de administración de medicamentos para hospitalización, urgencias y cirugía (fases 13–16).

## Alcance implementado

- Registro cronológico e inmutable de dosis administradas, retenidas, rechazadas, omitidas o no administradas.
- Cada evento queda vinculado a una receta y línea de receta, a una línea de dispensación y al lote dispensado.
- Contexto clínico obligatorio y exclusivo: ingreso hospitalario, visita de urgencias o caso quirúrgico.
- Validación de que receta, paciente y contexto pertenecen a la misma clínica.
- Exige receta activa y revisión farmacéutica aprobada; vuelve a validar la huella del contexto de alergias y reglas de interacción para impedir usar una revisión obsoleta.
- Control de cantidad acumulada administrada frente a la cantidad realmente dispensada desde ese lote.
- Bloqueo de lotes vencidos.
- Fecha/hora con zona horaria obligatoria, fecha programada y fecha real de administración.
- Motivo obligatorio para dosis retenidas, rechazadas, omitidas o no administradas.
- Testigo adicional obligatorio para productos marcados como sustancias controladas; debe ser otro profesional activo de la misma clínica.
- Idempotencia opcional mediante identificador de solicitud del cliente.
- Auditoría PHI de consulta y escritura; sin endpoints de edición o borrado del registro.
- Pantalla MAR/eMAR y navegación para personal clínico autorizado.
- Rol de enfermería reconocido como rol interno del sistema.

## API

- `GET /api/v1/pharmacy/administrations`
- `POST /api/v1/pharmacy/administrations`

Filtros GET: `patient_id`, `inpatient_admission_id`, `emergency_visit_id`, `surgical_case_id`, `limit`.

## Migración

- `0053_pharmacy_medication_administration.py`
- Revisión Alembic: `0053_pharmacy_mar`
- Padre: `0052_pharm_rx_disp`
- Tabla nueva: `pharmacy_medication_administrations`
- No altera las tablas clínicas existentes.

## Límites y salvaguardas

- El módulo registra la ejecución clínica; no prescribe, recomienda ni calcula dosis.
- No reemplaza los cinco/correctos de administración, verificación de identidad, conciliación, monitorización ni juicio profesional.
- El lote ya fue descontado del inventario al dispensarse. El MAR no vuelve a descontar stock; registra la cantidad administrada contra la cantidad dispensada para evitar doble descuento.
- La administración requiere que el lote asociado no esté vencido al registrar el evento.
- La doble firma para sustancias controladas es una salvaguarda de producto configurable, no una declaración de cumplimiento legal. La política real depende de la jurisdicción.
- El registro aún depende de que el medicamento se haya dispensado previamente mediante el flujo de farmacia; no cubre inventario de carro de paro o stock de quirófano sin dispensación trazable.
- Las pruebas y la demo deben utilizar datos sintéticos. No habilitar datos clínicos reales hasta completar revisión de privacidad, seguridad, clínica y regulación.

## Validación pendiente

La implementación se somete a CI completo en la PR del bloque. Deben revisarse especialmente migración PostgreSQL, compatibilidad SQLite de tests, permisos por rol, aislamiento multi-tenant, idempotencia y concurrencia sobre una misma línea de dispensación.
