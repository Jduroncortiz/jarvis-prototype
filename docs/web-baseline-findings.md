# Análisis del baseline físico y alcance de las correcciones

Evidencia privada aportada por el usuario el 23 de octubre de 2026: i7 ejecutando
#54 `bb0697ea9ced6dffcce2ad53bf8f9b1ec00ff66c`, perfil 4B, modo auto. El informe
original permanece fuera del repositorio y no se modifica. Este resumen no
publica conversaciones, identificadores privados ni exportaciones. No es una
validación física del head corregido de #57.

## Hechos e hipótesis

- `docs-es/2` y `read/1`: existe done(timeout, incomplete), después heartbeat
  y EOF completo. El runner de 5ca3f93 mira sólo el último evento y los etiqueta
  como error de protocolo genérico. No falta el done. Se corrige el evaluador,
  conservando timeout y anomalía por separado; nunca se convierte en éxito.
- Después de un timeout hay rechazos model_busy/model_unavailable. El informe
  no contiene ciclo de vida del hijo, cierre de sockets ni liberación de locks:
  no permite afirmar fuga. Un turno terminado, su limpieza y la nueva salud del
  modelo son tres hitos diferentes. El runner puede esperar readiness acotadamente
  sólo entre conversaciones independientes y sin reenviar mensajes.
- El poema registra un pase plan de 52,6713 s, 667 tokens de entrada y 75 de
  salida. Es coordinación, no tiempo de redacción. #55 añade métricas, #56
  reduce/extracta búsqueda y #57 recupera fallos técnicos y combina evaluación
  web/redacción; ninguno elimina por sí solo este pase inicial conversacional.
  No se añade una regla temática ni se aumenta el plazo para esconderlo.
- Artemis registra dos revisiones: 52,0141 + 56,9164 = 108,9305 s; tokens
  737/59 y 791/59. Dos búsquedas fallidas (CAPTCHA) duran 5,5237 s en total;
  se termina por ciclo. #57 ya incluye alternativa técnica autorizada sin pase
  revise y detección de acciones equivalentes. Eso debe medirse después de
  actualizar, no restarse retrospectivamente al baseline ni prometer rapidez.
- El primer turno local envía location="Leuven, BE" y day_offset=1. La
  herramienta devuelve aclaración sin opciones. El seguimiento conserva lugar
  y cambia offset=2, pero vuelve a fallar; el tercero consume contexto 71,6503 s
  y termina sin progreso. No es éxito ni se borra del corpus.
- Lectura fallida seguida de answer/compose permite hoy generación sin fuentes.
  Es un fallo reproducible del contrato, no evidencia de lectura ni una negativa
  del GGUF. Debe corregirse en un PR de producción separado, no en el evaluador.

## Repetición comparable con sesión persistente

Seguir la [guía única](web-physical-validation.md): extraer runner/corpus corregidos
sin cambiar checkout ni servicios; conservar intacto el JSON original. El runner
abre sesión una vez, mantiene cookies/CSRF, crea secuencias independientes y
conserva los seguimientos en cada conversación. Guardar un nuevo informe por
perfil/modo/revisión; no mezclar relojes servidor/cliente/audio ni sumar esperas
de readiness a la latencia de generación. Registrar por separado esperas agotadas,
rechazos, resultados del servidor, anomalías SSE, truncamientos y puntuación humana.

No reutilizar un informe antiguo como si lo hubiera producido el nuevo runner.
Repetir auto y manual 192, ambos perfiles, mismos parámetros y condiciones de
caché/carga. Para distinguir recuperación, conservar logs estructurados de runtime
sin prompts, salida bruta, cookies ni secretos, además de `/ready` antes/después y
estado privado de la operación. La ausencia de fuentes o cifras no autoriza a
inventarlas; la salida conversacional sin consultas innecesarias sigue vigente.

## Validación del evaluador (controlada, no GGUF)

Diez regresiones HTTPS/guía correctas, 63,470 s, incluyendo cierre normal,
timeout + heartbeat + EOF, terminales contradictorios/duplicados, EOF sin done,
interrupción de transporte, espera agotada y recuperación sin reenvíos. El primer
intento detectó que una interrupción se etiquetaba además como EOF sin terminal;
se corrigió esa clasificación y se repitió el conjunto, sin relajar controles.
La API, TLS, cookies y CSRF son reales de prueba; proveedor/herramientas controlados.
No es aceptación física ni una medición de calidad o velocidad del modelo.
