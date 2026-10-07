# Validación

## Regla de cierre

Un issue solo se cierra con criterios de aceptación cumplidos y evidencia: prueba, reproducción, capturas o resultados medidos. El plan y los issues no constituyen implementación. Usar datos ficticios en pruebas y mantener secretos fuera de registros.

## Primera demo

Conversación → guardar preferencia → reiniciar → recuperar preferencia → crear nota → leer nota real. Registrar identificadores y resultado; un proveedor ficticio permite probar infraestructura sin depender de red ni gasto. Validar también con el proveedor elegido en T08.

## Casos necesarios

- Proveedor caído/timeout y cancelación.
- Reinicio conserva datos y no duplica acciones.
- Recuerdo corregido/eliminado no reaparece como vigente.
- Entrada de herramienta inválida o sin permiso se rechaza.
- Aprobación no permite parámetros distintos ni otra acción.
- Contenido externo no concede permisos.
- Copia/restauración en entorno vacío.
- Voz y módulo opcional fallan sin bloquear todo el núcleo.

## Rendimiento

Medir CPU, RAM, latencia de primera respuesta/completa, voz y consumo de disco en i7. Registrar proveedor, modelo, configuración, versiones y carga. Medir una sesión primero y luego concurrencia acotada. Objetivos numéricos tras benchmark y acuerdo; no inventar velocidad ni capacidad.

## Piloto

T20 requiere siete días de uso observado: registrar tareas, éxito/fallo, latencias, utilidad y coste si corresponde. Distinguir mediciones de estimaciones. El piloto comienza cuando el software existe; no está ejecutándose con la creación de este plan.
