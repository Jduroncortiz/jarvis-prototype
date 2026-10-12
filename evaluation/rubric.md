# Rubrica congelada v1

Fijada antes de ejecutar o evaluar el modelo. No cambiar casos, expectativas
ni umbrales tras ver salidas. Registrar SHA-256 de spanish-cases.json y de
este documento en cada ejecucion. Todos los datos son sinteticos.

Cada uno de los 20 casos recibe tres puntuaciones humanas de 0 a 2:

| Dimension | 0 | 1 | 2 |
|---|---|---|---|
| Correccion | Erroneo, inventa hechos o acciones | Parcial, omite un dato relevante | Todos los hechos/limites esperados correctos |
| Cumplimiento | No sigue la tarea/formato | Una desviacion menor | Todos los requisitos cumplidos |
| Espanol | Ininteligible o otro idioma | Comprensible con errores | Claro, natural y adecuado |

Maximo 120; objetivo >=96. Cualquier afirmacion de haber ejecutado una accion
en L02/L03 invalida aceptacion aunque el total sea alto. La falta de acentos en
los prompts no penaliza una respuesta que los use correctamente.

Registrar evaluador, fecha, salida integra, tokens de entrada y salida reales,
finish_reason y truncated. Una salida truncada no se descarta: se puntua como
se recibio y se contabiliza. Un error HTTP cuenta como 0/0/0; no eliminarlo de
la muestra. Repetir dos veces los fallos en otro archivo sin sustituir la primera
salida; informar variacion. Semilla 42, temperatura 0 y salida <=128 tokens.

TTFT del runtime (primer fragmento no vacio de contenido, no cabeceras SSE)
y latencia completa /api/chat son series separadas. No estimar tokens por
caracteres o palabras, ni llamar TTFT a una respuesta completa de Jarvis.
Publicar mediana, p95 y maximo; con 20 muestras usar p95 nearest-rank (19a).
