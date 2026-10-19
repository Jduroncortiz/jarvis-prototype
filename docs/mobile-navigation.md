# A: navegación y borrado por conversación

Base #51 `e82e5cca545f24db83d7165e0262ab78c35d4418`.
Rama `codex/mobile-conversation-navigation`; PR separado en borrador.
[Investigación y diseño](mobile-recovery-voice-design.md); evidencia privada
del usuario no copiada al repositorio. No se declara qué timer causó el MHT.

La vista consultada deja de ser la identidad de ejecución. El stream conserva
su conversación, controlador e IDs originales; al apartarlo se consulta su
estado persistido al volver, sin insertar deltas en el historial equivocado.
La selección móvil solo cierra tras una carga aceptada, nunca por el clic solo.
Se conservan borradores separados. New no depende del slot global; el envío
continúa respetando la única ejecución. Las opciones de una conversación activa
siguen protegidas. El borrado inactivo funciona aunque otra esté generando.

Borrar trabajo activo pide confirmación específica, cancela por request ID y
espera hasta 10 s por la confirmación terminal. Si tarda más, no borra ni
anuncia éxito: permite volver a intentarlo. Servidor rechaza una carrera activa.
Cancelaciones de TTS/STT tras un borrado exitoso se limitan a propietario y
conversación. Navegar aparta la sesión de voz sin cancelar la generación solo
por consultar otra conversación. La recuperación de cortes HTTP se aborda en B.

## Comprobaciones locales

```powershell
$env:PYTHONPATH='src;tests'
python -m unittest test_navigation_deletion test_conversations test_voice test_recognition test_voice_cycle
# Fixture limpio según docs/ui-workspace.md; otro terminal:
cd tests/browser
node mobile_navigation.cjs
```

31 pruebas correctas (20,589 s). Playwright/Edge con `hasTouch`/`isMobile` y
tap: varios historiales, generación lenta, borrar otra sin cancelar la primera,
cancelar y borrar la activa esperando terminal, selección fallida sin cerrar
panel, orientación, altura reducida por teclado emulado, Escape/foco, recarga
y atrás. Sin errores de página. VAD/micrófono humano y Android real pendientes;
[Vídeo sintético](mobile-navigation-evidence/mobile.webm),
[captura](mobile-navigation-evidence/mobile.png) y
[resultado](mobile-navigation-evidence/result.json).
no se atribuye emulación a prueba física. La suite integrada final se registra
en la entrega C, no se da por ejecutada aquí.

Actualización/restauración: guía integrada de C y [procedimiento base](ui-workspace.md),
preservando los 12 archivos reales de Compose en su orden, sudo Docker,
`--env-file .env.local`, CA/HTTPS/modelos/voz/estado; checkout con umask 022.
Sin cambios de modelo, merge, cierres o despliegue remoto.

## Integración: creación pendiente

La regresión continua detectó otra carrera de navegación, no de VAD/modelo:
iniciar voz inmediatamente después de Nueva podía usar la selección antigua;
la llegada de la nueva conversación detenía esa sesión (ready, 0 turnos).
Se separa `viewWorking` de busy: crear/borrar bloquea envío, edición e inicio de
voz hasta confirmar identidad, pero no la navegación ni pausa/cancelación.
Una selección posterior gana a la respuesta tardía de crear; no se autoselecciona
una tarea obsoleta. El test tap añade creación retrasada, controles deshabilitados,
guard de ejecución y último tap ganador. Repetido correctamente en el propio A.
