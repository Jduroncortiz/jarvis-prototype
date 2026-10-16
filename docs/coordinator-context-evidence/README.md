# Evidencias de contexto y suficiencia

Tanda inicial común: `2644736952abff4aaba19041842568c76543c667`.
Un único GGUF a la vez, CPU4, contexto2048, i9-12900H/WSL, no i7/Docker.
Los informes conservan revisión/SHA-256 del GGUF, plantilla, muestreo, entradas
efectivas, respuestas sintéticas, tokens, truncamientos, consultas y tiempos.
El binario es el mismo verificado de [la entrega anterior](../coordinator-p0-evidence/README.md).

Los casos/formato y su rúbrica se fijaron antes de inferir; no se sustituyen
fallos por resultados de una repetición mejor. No se publica la exportación
ni los mensajes/respuestas privados de los incidentes: sólo hashes/métricas.
Los datos meteorológicos del corpus son controlados, no previsiones reales.

## Comparaciones

- [Formatos 1,5B](formats-15b.json) y [4B](formats-4b.json): cinco casos,
  dos formatos, límite192 y plazo120 s nuevo por generación. El formato antiguo
  se reproduce con semillas sintéticas comunes, no es ejecutar todo f0ce198.
- [Corpus 1,5B manual192](corpus-15b-manual.json) y
  [automático](corpus-15b-auto.json): 18 turnos, SQLite recargado entre ellos.
- [Corpus 4B manual192](corpus-4b-manual.json) y
  [automático](corpus-4b-auto.json): mismo corpus y revisión.
- [Incidentes privados 1,5B](content-15b.json) y [4B](content-4b.json):
  directo, navegación desactivada, automática y replay exacto de generación.
- [Aclaración con secuencia conocida completa, 1,5B](full87-15b.json) y
  [4B](full87-4b.json): semilla de tarea sintética, no reconstrucción del SQLite
  histórico ni de las decisiones rechazadas que no se conservaron.

## Recuperación posterior

Núcleo `c3aaf2beaaa731b464dcf0a0bf9e4eab278c274a`: conserva posiciones de
respuestas omitidas, explicita calendario local y comprueba la obligación de
datos también frente a propuestas válidas de otra herramienta. Esta revisión
no se atribuye a los informes iniciales. Las repeticiones posteriores incluyen
caducidad, corrección a hoy, pasado mañana, cambio de tarea y los incidentes P0.
Los informes finales se publican separados, con sus propias entradas efectivas.

- [Recuperación 1,5B](recovery-final-15b.json) y [4B](recovery-final-4b.json):
  cuatro casos, manual192 y automático, ocho turnos por modelo. Estado propio
  temporal recargado y herramientas controladas; no consultas meteorológicas reales.
- [Replay 1,5B](replay-final-15b.json) y [4B](replay-final-4b.json): el mismo
  W6 sintético capturado, usuarios solos frente a posiciones de respuestas
  preservadas. No hay planificador y cada generación dispone de120 s nuevos.
- [Incidentes P0 finales 1,5B](content-final-15b.json) y
  [4B](content-final-4b.json): directo, desactivado, automático y replay.
- [Secuencia privada completa final 1,5B](full87-final-15b.json) y
  [4B](full87-final-4b.json): sólo hashes/métricas, nunca los textos privados.
- [Equivalencia de los cuerpos](equivalence-final.json): seis combinaciones de caso y perfil,
  cuatro rutas cada uno; elimina únicamente cabecera y espacios extremos.
  No puntúa calidad ni decide si hay negativa temática.

Interfaz controlada: [390×844](ui-390.png) y [1280×900](ui-1280.png),
Playwright/Edge con cuentas/estado temporales y voz sintética. No son pruebas de
calidad del GGUF ni de audio Piper. La respuesta repetida del proveedor fixture
no se presenta como evaluación semántica de «Gracias».
Comprobaciones sin inferencia: [suites, Compose, interfaz y pendientes](checks.json).

Probe descartado, **sólo 1,5B**: [anotación frente a rol vacío](omission-probe-15b.json),
tres semillas sintéticas y seis generaciones. No cambia producción ni demuestra
calidad con 4B. El script nuevo `scripts/compare_omitted_replies.py` acompaña estos
artefactos; `code_sha` fija el núcleo probado, no la fecha de incorporación del arnés.

La [validación](../coordinator-context-validation.md) mantiene dos aceptaciones
separadas: bloqueo conversacional y calidad/continuidad/suficiencia/rendimiento.
Los resultados anteriores siguen en [su índice histórico](../coordinator-p0-evidence/README.md).
No se reetiquetan con el SHA nuevo ni se exige aceptar toda calidad para comprobar
físicamente la desaparición del bloqueo del coordinador.
