# Evidencia UI, 19 de octubre de 2026

Datos de cuentas y conversaciones **sintéticos** de
`tests/browser/serve_chat_navigation.py`, nunca exportaciones privadas.
Base anterior `cc9504de711c4f6a2655806b0ce755a41b371136` (#50);
implementación `41c6cbb2cf813c1a6fac7423bcd4c442106de1fe` y ajustes de pruebas/documentación
del head de este PR. No se ejecutaron despliegues remotos.

## Validación automatizada local

Windows, Python 3.13, Node 22, Playwright 1.62.1 y Edge headless instalado:

| Comprobación | Resultado |
| --- | --- |
| `PYTHONPATH=src;tests python -m unittest discover -s tests` (PowerShell: variable de entorno) | 409 pruebas, 250,198 s; OK, 1 omitida |
| API multiusuario/biblioteca/voz/reconocimiento focalizada | 39 pruebas OK, 43,810 s |
| Shell, rutas, roles, idiomas y FSM de voz focalizados | 8 pruebas OK, 3,856 s |
| `ui_workspace.cjs` | Administrador/usuario × ES/EN × 1280/390: 8 combinaciones |
| `ui_workspace_behaviour.cjs` | 11 escenarios, sin errores JavaScript de página |
| `ui_workspace_accessibility.cjs` | Reintento de sesión 503, teclado/Escape/foco, 320 px y zoom CSS 200 %, sin overflow horizontal |
| `continuous_voice.cjs` | Dos turnos automáticos en escritorio/móvil; pausa, corrección, recursos liberados; silencio/ruido: cero llamadas STT/chat |
| `docker compose ... config --quiet` | Básico; integrado reconocimiento/biblioteca; integrado LAN/HTTPS: 3 OK |
| `git diff --check` | OK |
| Guía de actualización/restauración | 4 bloques Bash (`bash -n`) y Python embebido validan; NO se ejecutó el despliegue |

Los 11 escenarios cubren fallo secundario/reintento, sesión lenta sin cambio
de idioma, nodos/foco/selección/drafts/detalles conservados, instalación que
continúa fuera de la vista con el mismo ID, suspensión y reconciliación del
polling, atrás/adelante/recarga, streaming sin arrastrar al lector, cancelación
con texto parcial recuperado, teclado, editor con altura móvil reducida,
texto/voz sin captura automática y cierre/cambio de cuenta sin restos.
Rechazos API administrativos siguen siendo 403 para el usuario normal.
Resultados estructurados: [interacción](behaviour.json),
[accesibilidad](accessibility.json), voz [escritorio](continuous-voice-1280.json)
y [móvil](continuous-voice-390.json).

VAD/ORT y navegador reales, entrada de micrófono por WAV sintético; STT,
LLM, TTS y gestor de modelos **controlados**. No se descargaron GGUF ni se
modificaron motores. No representan latencia/calidad de reconocimiento,
inferencia, Piper, micrófono humano ni recursos del i7.

### Incidentes encontrados durante QA

- Cambio de escritorio a móvil con historial abierto dejaba el contenido
  inerte: se cierra al cruzar el breakpoint; teclado y editor se repitieron.
- Quitar el DOM privado al salir provocaba callbacks tardíos de limpieza
  contra nodos inexistentes: ahora se oculta y vuelve inerte antes de navegar,
  conservando el DOM para finalizar la limpieza. Interacción repitió sin errores.
- La prueba antigua de voz intentaba pulsar la corrección dentro del detalle
  de transcripción cerrado: ahora abre ese detalle antes de usarla.
- En la repetición de la matriz, esperar únicamente a Enviar habilitado no
  bastaba: el historial móvil seguía modal/inert durante la reconciliación.
  La inserción sintética en ese editor inerte no ocurría (valor vacío y aviso
  nativo de campo obligatorio). Ahora espera además `main.inert === false`,
  verifica el texto introducido y la presencia de ambos turnos, no solo un
  botón habilitado. No se atribuyó ese intento a una pérdida del servidor.

No se relajaron Origin/CSRF, autorización, límites de login o controles de red.

## Comparación de carga y navegación

`node ui_comparison.cjs before|after`: admin ES, sesión retrasada 700 ms y
configuración 1100 ms; capturas tras 2200 ms, 1280×900 y 390×900.
Se grabó la base antes de editar y la entrega después con fixture limpio.
Son rutas equivalentes reorganizadas: Cuenta anterior → Preferencias;
Modelos → Ajustes/Modelos; voz → modo de la conversación compartida.

Suma de entradas `layout-shift` observadas sin interacción reciente:

| Vista | Escritorio antes → después | Móvil antes → después |
| --- | --- | --- |
| Conversación texto | 0,09297 → 0 | 0,22080 → 0 |
| Cuenta/Preferencias | 0,20799 → 0,00277 | 0,31502 → 0,00175 |
| Modelos | 0,55570 → 0 | 0,79858 → 0 |
| Conversación voz | 0,05177 → 0 | 0,07926 → 0 |

Datos originales: antes [1280](before/1280.json), [390](before/390.json);
después [1280](after/1280.json), [390](after/390.json).
No es el cálculo de ventanas CLS de Web Vitals, ni p95 ni benchmark físico.
No hubo overflow horizontal en esas muestras. Permanece un desplazamiento
pequeño en Preferencias: no se afirma ausencia universal de saltos.

**Vídeos completos de carga/navegación:**
[antes escritorio](before/1280.webm), [después escritorio](after/1280.webm),
[antes móvil](before/390.webm), [después móvil](after/390.webm).
Sin micrófono ni conversación humana.

| Capturas | Antes | Después |
| --- | --- | --- |
| Conversación escritorio | [ver](before/1280-0.png) | [ver](after/1280-0.png) |
| Cuenta/Preferencias escritorio | [ver](before/1280-1.png) | [ver](after/1280-1.png) |
| Modelos escritorio | [ver](before/1280-2.png) | [ver](after/1280-2.png) |
| Voz escritorio | [ver](before/1280-3.png) | [ver](after/1280-3.png) |
| Conversación móvil | [ver](before/390-0.png) | [ver](after/390-0.png) |
| Cuenta/Preferencias móvil | [ver](before/390-1.png) | [ver](after/390-1.png) |
| Modelos móvil | [ver](before/390-2.png) | [ver](after/390-2.png) |
| Voz móvil | [ver](before/390-3.png) | [ver](after/390-3.png) |

Usuario normal en inglés: [Preferencias móvil](alice-en-390-preferences.png)
y [conversación escritorio](alice-en-1280-conversation.png).

## Pendiente y límites conservados

- Docker CLI resuelve Compose, pero el daemon no está ejecutable
  (`docker_engine`: pipe inexistente). Build/arranque/red entre contenedores,
  healthchecks y actualización integrada **pendientes**, no acreditados por config.
- Ubuntu-24.04 de WSL no está registrado en esta reanudación
  (`WSL_E_DISTRO_NOT_FOUND`); solo aparecen distribuciones de Docker.
  No se ejecutó aquí la suite Linux ni se instaló/reconfiguró WSL.
- i7/Android reales, teclado virtual real, zoom nativo, lector de pantalla,
  contraste perceptual humano, permisos/micrófono/altavoces físicos y vuelta
  de segundo plano requieren la guía física. Zoom CSS y viewport pequeño
  no equivalen a esas comprobaciones.
- No se repitieron ambos GGUF/Piper/Whisper reales en esta iteración de UI;
  no hay aceptación nueva de calidad, naturalidad o rendimiento. Se conservan
  [limitaciones previas de voz](../continuous-voice.md) y
  [biblioteca, incluidos Windows HTTP 10053 y Whisper small -9](../model-library.md).
- Los tests cubren las combinaciones y flujos descritos, no garantizan
  accesibilidad universal, ausencia de todo salto o éxito de cualquier operación.

Actualización/restauración exactas y lista de aceptación física en
[la guía](../ui-workspace.md). Sin merge, cierre de issues/hitos ni cambio de
configuración o permisos del despliegue.
