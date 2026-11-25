"""Coding task view: lifecycle is separate from conversational model state."""
from html import escape


def page(actor):
    name=escape(actor['username'])
    return '''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tareas de programación · Jarvis</title><link rel="stylesheet" href="/ui.css">
<style>main{max-width:62rem;margin:auto;padding:1rem}form{display:grid;gap:.7rem}textarea{width:100%;box-sizing:border-box;min-height:7rem}article{border:1px solid #789;padding:1rem;margin:1rem 0;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere}button{min-height:44px}fieldset{min-width:0}output{display:block}</style>
<nav aria-label="Principal"><a href="/">Conversación</a> · <a href="/settings/preferences">Ajustes</a></nav>
<main><h1>Tareas de programación</h1><p>'''+name+''' · Solo mis tareas. Finalización, cambios, pruebas y revisión son estados distintos. Sin merge ni despliegue automático.</p>
<output id="notice" role="status"></output><form id="coding"><label>Repositorio<select name="repository" required></select></label><label>Perfil de ejecución<select name="profile" required></select></label><label>Instrucción<textarea name="instruction" required maxlength="8192"></textarea></label><button id="submit" disabled>Delegar</button></form>
<button id="pair" type="button">Vincular Telegram (5 minutos)</button><button id="unpair" type="button">Desvincular Telegram</button><output id="pair-code"></output>
<button id="refresh" type="button">Actualizar</button><section id="tasks" aria-live="polite"></section></main>
<script src="/session.js"></script><script src="/coding-tasks.js"></script></html>'''
