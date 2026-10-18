from jarvis.interfaces.account_page import HEAD
from jarvis.interfaces.ui import NAV

MODELS_HTML=HEAD+NAV+'''<main id="main"><h1>Modelos</h1><p id="library-active" role="status"></p><p>Un modelo activo global para todas las cuentas. Idioma y voz son personales; las conversaciones siguen siendo privadas.</p><output id="notice" role="status"></output><p id="library-space"></p>
<section><h2>Biblioteca</h2><div id="model-list"></div></section>
<section data-admin hidden><h2>Añadir desde Hugging Face</h2><form id="model-register"><div class="fields">
<label>Identificador<input name="id" pattern="[a-z0-9][a-z0-9._-]{2,95}" required></label><label>Nombre<input name="name" maxlength="120" required></label>
<label>Repositorio<input name="repository" placeholder="Qwen/Qwen2.5-0.5B-Instruct-GGUF" required></label><label>Revisión inmutable<input name="revision" pattern="[a-f0-9]{40}" required></label>
<label>Archivo GGUF<input name="filename" required></label><label>RAM estimada (MiB)<input name="estimated_memory_mib" type="number" min="1024" max="6144" value="2048" required></label></div><button>Registrar</button></form></section>
<section><h2>Operaciones</h2><div id="library-operations"></div><button id="library-refresh">Actualizar</button></section></main><script src="/ui.js"></script><script src="/session.js"></script><script src="/models.js"></script></html>'''
