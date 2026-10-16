# Progreso de aclaraciones

Base: `0b7e85f3d8534c6cee3752b17e993c2a22bbed69`, PR separado de #42.
Diseño previo a modificar producción. Sin merge, cierres ni cambios de modelos,
muestreo, cuentas, historial, voz, secretos u overlays.

## Hechos y evidencia

- El usuario confirma ese SHA desplegado en el i7, cinco archivos críticos
  coincidentes entre host/web/runtime y seis comprobaciones HTTP 200 de
  disponibilidad. No son aceptación semántica ni medidas de esta corrección.
- Según el usuario, respuestas 106/108/110: mismo hash, 240 caracteres, una
  inferencia de contexto de 60–67 s cada vez, cero pasos/consultas, pregunta
  incompleta pese a `truncated:false`. No se publica su transcripción privada.
- En la base, `clarify` retorna antes de `identity/self.seen`; `seen` se crea
  en cada Resolver. `task()` genera un UUID nuevo; `remember()` no conserva
  el anterior. JSON persistente guarda la pregunta, pero no intentos/cuotas
  de aclaración acumulados. La validación exige sólo longitud 1..240.
- Hipótesis: ese mecanismo permite la repetición física y el límite de cadena
  puede cortar una pregunta sin `finish_reason=length`. Sin la salida privada
  del modelo no se atribuye a una fase concreta de recorte ni a codificación.

## Contrato y compromisos CPU

- Identidad estable al continuar, vencimiento existente y progreso privado por
  conversación. Un cambio real de tarea o reinicio explícito empieza otra ID;
  nunca se deduplica el historial por texto ni se borra para detener un bucle.
- Aclaración: pregunta + identificador estructurado del dato solicitado
  (`field`). Reformular la pregunta no crea otro dato. Se guardan solicitudes,
  respuestas recibidas con procedencia e intentos. Recibir texto no demuestra
  que el dato sea verdadero o suficiente. Los identificadores no dan permisos.
- Una solicitud repetida tras recibir respuesta se detiene como `no_progress`,
  sin generación/búsqueda forzada. Reintentos ya demostrables y cuotas agotadas
  se paran antes de otra inferencia. Otra pregunta sobre un dato distinto puede
  continuar bajo cuota. Contratos antiguos sin field usan una clave conservadora
  no tipada: no se presume que una paráfrasis sea una pregunta nueva.
- Límites acumulados conservadores: tres aclaraciones, doce inferencias y 240 s
  de trabajo activo por tarea; se mantienen además los límites/deadline menores
  de cada petición. El tiempo de espera del usuario no consume trabajo activo.
  Doce inferencias permiten cuatro turnos de hasta tres inferencias, sin exigir
  un reinicio de tarea para cada restricción conversacional legítima por esa cuota;
  el tiempo activo puede agotarse antes. Una
  repetición demostrada se detiene antes, independientemente de esa cuota.
  Recarga, error o cancelación no reinician las cuotas. No es un timeout mayor.
- No se añade una inferencia para comparar preguntas. La identidad estructurada
  aporta equivalencia, no un juez de significado universal: un planificador que
  invente identidades diferentes sigue limitado por la cuota de tarea.
- Validar NFC/UTF-8, límite de caracteres y cierre estructural de pregunta sin
  recortarla. Un JSON válido o `truncated:false` no prueba corrección lingüística.
  No reparar texto del proveedor con sustituciones ni otra inferencia obligatoria.
- Separar estados de tarea de finalización de transporte: necesita aclaración,
  sin progreso, cancelado, error y resuelto. Diagnóstico de coordinación explícito;
  no etiquetar error técnico, evidencia ausente o falta de progreso como negativa
  del modelo. No modificar el contenido de respuestas conversacionales.

Reproducción controlada antes del arreglo, regresiones API/SQLite/aislamiento,
ambos GGUF cuando estén disponibles y aceptación física se documentarán por
separado. No se aceptan calidad, compatibilidad o rendimiento por simulaciones.
