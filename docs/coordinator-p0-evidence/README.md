# Evidencia P0 de #42

No contiene la exportación ni textos/respuestas de los incidentes privados.
Esos casos se identifican por ID/hash y métricas; los originales quedan en
`.validation`, ignorado por Git. Los corpus de coordinación son sintéticos y
pueden publicar sus entradas efectivas. Las herramientas son controladas, no
previsiones reales ni búsquedas externas verificadas.

Núcleo común de las comparaciones GGUF: `ceb5f42ad8e66a3f457aa87207795b299566f4df`.
Posterior `671b2ca41051500e7482ad0537617a4b02f5a11e`: sólo clasificación de
timeout del lector de red y dos regresiones; no cambia entrada/coordinador/LLM.
No se reasignan los corpus a esa revisión ni se declara que se repitieron allí.
Equipo local i9-12900H/WSL, no i7/Docker. Un solo modelo, CPU, cuatro hilos,
contexto 2048. Cada informe identifica revisión de GGUF, SHA-256, plantilla y
muestreo. Binario real llama.cpp `8bb3cf0d216a5ae48360179f2931daf284be4d01`;
SHA-256 del binario Linux:
`b38861840476e1985f32faee45790e6ad393f9f761d78aca57d97ce1009ede64`.

## Ensayos conservados, no reemplazados por un resultado mejor

- [Primer smoke 1,5B](exploratory-routing-block-15b.json), `89e8851` limpio:
  directo/desactivado generan, automático busca innecesariamente y termina en
  ciclo. Bloqueo de coordinador con búsqueda controlada vacía, no SafeSearch.
- [Smoke request_kind 1,5B](exploratory-kind-15b.json): informa `89e8851` con
  `worktree_dirty=true`; incluye cambios de request_kind aún sin commit. No se
  atribuye a `89e8851` limpio. Automático ya genera, sin consultas.
- [Matriz exploratoria 1,5B](exploratory-content-15b.json), `835928b` limpio:
  anterior a la corrección del contrato del sistema; conserva truncamientos.
- [Corpus auto exploratorio 1,5B](exploratory-corpus-15b-auto.json), `835928b`
  con cambios locales: no se usa como corpus final de revisión común. Conserva
  cuentos repetitivos, fecha incorrecta y consejo inadecuado.

## Revisión común

- [Matriz P0 1,5B](content-15b.json), nueve casos, cuatro condiciones por caso.
- [Incidentes privados con 4B](content-4b-incidents.json), cuatro casos con
  métricas/hashes, sin transcripción publicada; el 87 inicial usa el último
  intercambio conocido. La variante completa se registra por separado.
- [Casos públicos con 4B](content-4b-public.json), cinco casos, cuatro condiciones.
- [Secuencia 87 completa, 1,5B](content-15b-full87.json) y
  [4B](content-4b-full87.json), variante privada suplementaria: cuatro mensajes
  previos conocidos, estado de tarea sintético, sólo métricas/hashes publicados.
- [Corpus automático 4B](corpus-4b-auto.json), 18 turnos, con dos timeout y un
  truncamiento que no se cuentan como respuestas completas.
- [Corpus manual 4B](corpus-4b-manual.json), los mismos 18 turnos, 192 tokens.
- [Corpus manual 1,5B](corpus-15b-manual.json), 18 turnos, 192 tokens visibles.
- [Corpus automático 1,5B](corpus-15b-auto.json), los mismos 18 turnos.
- [Comparación directa de fallos manuales 1,5B](replay-15b-manual.json), 13
  casos, dos formatos de entrada; no replay de cada ejecución automática.
- [Comparación directa manual 4B](replay-4b-manual.json), diez casos, 20
  generaciones; 17 length, tres stop, fallos semánticos aún presentes.
- [Comparación directa de timeout 4B](replay-4b-timeouts.json), dos casos,
  cuatro generaciones: todos timeout, incluso con un plazo nuevo por replay.

Corpus completo de la revisión común: 72 turnos, 100 llamadas reales al GGUF;
49 stop, 21 length y dos timeout, no 49 éxitos semánticos. Los contadores de
transporte no sustituyen la revisión cualitativa publicada ni la aceptación
humana. Todos los informes de esta sección señalan el mismo núcleo; el commit
de publicación posterior al ajuste TLS sólo modifica documentación y evidencia.

Los estados `stop`/`length` son de transporte/generación, no puntuaciones de
calidad. La [guía de validación](../coordinator-p0-validation.md) separa negativa
del GGUF, bloqueo del coordinador, error de buscador, truncamiento/plazo y
calidad. Un replay tiene el mismo payload y muestreo, pero dispone de un nuevo
plazo de 120 s; no mide la latencia completa de Jarvis.

## Red y deadline

- [Windows, 30 repeticiones](deadline-windows.json).
- [Linux WSL, 30 repeticiones](deadline-linux.json).
- Después del ajuste TLS `671b2ca`: [Windows, otras 30](deadline-post-tls-windows.json)
  y [Linux WSL, otras 30](deadline-post-tls-linux.json), sin cambiar tolerancias.
- [Consulta pública externa](public-search.json): HTTP 202 sin fuentes,
  no se evade ni se atribuye a una negativa del GGUF.
- [Open-Meteo real](live-weather.json): distinta de las cifras sintéticas.

No son benchmarks/p95. Los scripts no cambian modelos ni estado de producción.
La validación Docker/i7 y la puntuación humana siguen pendientes; PR en borrador.
