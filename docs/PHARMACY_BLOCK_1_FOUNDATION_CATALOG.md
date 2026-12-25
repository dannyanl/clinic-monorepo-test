# Bloque 1 — Fundamentos y catálogo de Farmacia Clínica

## Auditoría inicial
El inventario anterior mezclaba artículos, medicamentos OTC/Rx y suministros en `InventoryItem`, con existencias agregadas y movimientos. No tenía un catálogo farmacéutico independiente: faltaban principio activo, concentración, forma farmacéutica, vía, presentación, fabricante, titular de autorización, jurisdicción y atributos regulatorios. La prescripción heredada conserva un texto libre para el fármaco.

## Decisiones de arquitectura
- `PharmacyProduct` representa la ficha maestra por clínica; no representa stock, lote, compra, dispensación ni venta.
- Inventario, existencias y movimientos siguen siendo el sistema legado durante la transición. Los bloques 2–5 añadirán almacenes, lotes, abastecimiento, dispensación y POS sin reutilizar la ficha maestra como saldo.
- SKU y código de barras son únicos dentro de una clínica; el código de barras puede ser nulo.
- Los registros se archivan lógicamente. No se borra el historial por eliminación de productos.
- Cada producto se clasifica por tipo, condición de venta y jurisdicción. OTC no puede exigir receta; los controlados deben quedar clasificados como controlados.
- La clasificación es informativa/configurable; no sustituye la validación regulatoria local. El valor GLOBAL no implica autorización para comercializar en todos los países.
- El catálogo se aísla por tenant. Los movimientos y ubicaciones siguen sujetos a los guards existentes.

## Alcance entregado
- Modelo y migración aditiva `0050_pharmacy_product_catalog`.
- API de lectura, alta, edición y archivo lógico del catálogo.
- Búsqueda por SKU, código de barras, nombre comercial/genérico y principio activo.
- Permisos granulares `pharmacy_catalog` para administrador, farmacéutico y lectura clínica.
- Nueva pantalla de Farmacia Clínica, separada del inventario.
- Navegación para el rol Farmacéutico.

## Límites intencionales
No se han implementado en este bloque lotes, caducidades, precios, ventas, recetas electrónicas ni dispensación. Se entregan en los bloques posteriores. No activar datos reales de pacientes ni hacer afirmaciones de cumplimiento regulatorio.
