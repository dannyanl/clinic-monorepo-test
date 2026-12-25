# Fase 26 — Rediseño profesional de interfaz Clinix

**Repositorio:** `dannyanl/clinic-monorepo-test`  
**Rama:** `audit/medical-files-consents`  
**Fase anterior:** 25 — auditoría funcional y visual  
**Alcance:** experiencia visual compartida, navegación contextual, jerarquía de dashboards y consistencia responsive.  
**Restricción:** no cambiar backend, datos, permisos de servidor, infraestructura, despliegues ni `main`.

## 1. Cambios implementados

### 1.1 Navegación y contexto de página
- Se añadió un encabezado de contexto para escritorio con ruta visual «Clinix / página actual».
- Se muestra el rol activo como etiqueta discreta.
- En móvil, el encabezado identifica la página actual en lugar de repetir únicamente el nombre de producto.
- La página activa se resuelve usando la ruta más específica para evitar que rutas anidadas se etiqueten con una sección padre.
- Se conserva la navegación existente, el filtrado por rol/permisos, el menú móvil, el control de foco y la navegación por teclado.

### 1.2 Sistema visual compartido
- Se refinó el estado activo de la navegación lateral con contraste, borde y fondo sutil.
- Se ajustó la elevación de superficies y tarjetas para una jerarquía más consistente.
- Se unificaron alturas mínimas de controles de acción y formularios.
- Se respetó la preferencia de movimiento reducido.
- Se mantuvieron los breakpoints y reglas responsive existentes.

### 1.3 Dashboards
- Se reorganizaron las tarjetas de métricas: etiqueta e icono en la cabecera, valor con jerarquía tipográfica y nota secundaria.
- Se reforzó la separación visual entre cabecera y contenido de cada dashboard.
- Se ajustaron las cuadrículas de métricas para evitar tarjetas demasiado estrechas en móviles pequeños.
- Se preservaron las consultas, métricas, enlaces y lógica de negocio existentes para cada rol.

## 2. Archivos modificados
- `frontend/src/components/layout/AppLayout.tsx`
- `frontend/src/styles/index.css`
- `frontend/src/pages/Dashboard/Dashboard.tsx`

## 3. Compatibilidad y seguridad
- No se añadieron rutas clínicas nuevas.
- No se amplió el acceso de farmacéuticos o enfermeros a endpoints ni páginas. La divergencia de acceso detectada en fase 25 queda para su corrección coordinada con permisos y el módulo de farmacia en fase 31.
- No se cambió la autorización backend ni se utilizó la interfaz como sustituto de controles de servidor.
- No se modificaron contratos API, modelos de datos ni migraciones.
- No se modificaron Render, Neon ni almacenamiento externo.

## 4. Validación
- [x] Cambios limitados a la capa frontend de presentación.
- [x] Se mantiene el componente de navegación móvil existente y sus controles de accesibilidad.
- [x] Se mantiene el uso de etiquetas traducidas existentes y no se introducen claves de traducción nuevas.
- [x] Se conserva la lógica de consultas y enlaces de los dashboards.
- [x] CI del commit de implementación `e103bef39264aa3b79d23dbd53831a3b4371705c`: 7/7 jobs aprobados (backend, frontend, browser smoke/Playwright, PostgreSQL 2FA, flujos clínicos PostgreSQL, backup/restore y Docker). Ejecución: `50810050348`.
- [ ] Inspección visual manual con capturas reales en escritorio, tablet y móvil: pendiente de aceptación externa; no se simula ni se declara completada por el mero hecho de que Playwright pase.

## 5. Criterio de cierre y estado
La implementación y validación automatizada de la fase 26 están completas. La inspección visual manual queda registrada como pendiente externa porque no se ha realizado una sesión visual autenticada en los tres tamaños de pantalla. No se bloquea el cierre técnico de la implementación por una comprobación que requiere acceso visual externo.

Los módulos y dashboards operativos específicos de farmacia, laboratorio, quirófano, enfermería y otros perfiles se implementarán en sus fases funcionales, no como enlaces simulados en esta fase.
