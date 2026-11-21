import os
"""Presentation composition. Reuses existing controls and API clients, not domain logic."""
from html import escape
from html.parser import HTMLParser
import json

from jarvis.i18n import catalog
from jarvis.interfaces.account_page import LOGIN_HTML, ADMIN_HTML, ACCOUNT_HTML, OPTION_FIELDS
from jarvis.interfaces.chat_page import CHAT_HTML
from jarvis.interfaces.conversation_page import CONTROLS, SESSION_CONTROLS
from jarvis.interfaces.models_page import MODELS_HTML
from jarvis.interfaces.settings_page import SETTINGS_HTML
from jarvis.interfaces.ui import NAV

VOID = frozenset(('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'))


class Element:
    def __init__(self,tag='',attrs=()):
        self.tag,self.attrs,self.children=tag,dict(attrs),[]

    def find(self,identifier):
        if self.attrs.get('id')==identifier:return self
        for child in self.children:
            if isinstance(child,Element):
                result=child.find(identifier)
                if result:return result

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child,Element):yield from child.walk()

    def html(self,translations=None,protected=False):
        protected=protected or self.tag in ('script','style','pre','textarea') or 'data-user-content' in self.attrs
        attrs=''.join(' '+k+('="'+escape(str(translations.get(v,v) if translations and k in ('title','aria-label','placeholder') else v),quote=True)+'"' if v is not None else '') for k,v in self.attrs.items())
        pieces=[]
        for child in self.children:
            if isinstance(child,Element):pieces.append(child.html(translations,protected))
            elif self.tag in ('script','style'):pieces.append(child)
            else:
                text=child
                if translations and not protected:
                    stripped=text.strip()
                    if stripped in translations:text=text.replace(stripped,translations[stripped])
                pieces.append(escape(text))
        inside=''.join(pieces)
        return ('<'+self.tag+attrs+'>'+inside+('' if self.tag in VOID else '</'+self.tag+'>')) if self.tag else inside


class Document(HTMLParser):
    def __init__(self,source):
        super().__init__(convert_charrefs=True)
        self.root=Element();self.stack=[self.root];self.feed(source)
    def handle_starttag(self,tag,attrs):
        node=Element(tag,attrs);self.stack[-1].children.append(node)
        if tag not in VOID:self.stack.append(node)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,0,-1):
            if self.stack[i].tag==tag:self.stack=self.stack[:i];break
    def handle_data(self,data):self.stack[-1].children.append(data)


def fragment(source,identifier):
    return Document(source).root.find(identifier).html()


def controller(source,marker):
    for node in Document(source).root.walk():
        if node.tag=='script' and not node.attrs.get('src'):
            content=''.join(node.children)
            if marker in content:return content
    raise ValueError('presentation_controller_missing')


def options(identifier,button):
    fields=Document(OPTION_FIELDS).root
    labels=[e for e in fields.walk() if e.tag=='label']
    basic=[];advanced=[]
    for label in labels:
        names={e.attrs.get('name') for e in label.walk()}
        (basic if names.intersection(('length_mode','web_mode')) else advanced).append(label.html())
    return '<form id="'+identifier+'"><fieldset disabled><div class="fields">'+''.join(basic)+'</div><details><summary>Parámetros avanzados</summary><div class="fields">'+''.join(advanced)+'</div></details><button>'+button+'</button></fieldset><output data-notice role="status"></output></form>'


def conversation(voice=False):
    original=Document(CHAT_HTML).root
    fields=original.find('options').html()
    # Keep the exact existing conversation option contract and defaults.
    controls=SESSION_CONTROLS.replace('<h2>Conversación por voz</h2>','')
    controls=controls.replace('<h3>Transcripción enviada</h3>','<details><summary>Transcripción enviada</summary>')
    controls=controls.replace('<details><summary>Diagnóstico de la sesión</summary>','</details><details><summary>Diagnóstico de la sesión</summary>')
    markup='''<div class="layout conversation-layout" data-history-open="auto">
<aside id="sidebar" aria-label="Conversaciones"><div class="toolbar"><h2>Historial</h2><button id="history-close" class="icon" title="Cerrar historial" aria-label="Cerrar historial">×</button></div><button id="new" disabled>Nueva conversación</button><nav id="list" aria-label="Conversaciones"></nav></aside>
<main id="main" class="conversation-main"><header class="conversation-heading"><button id="history-toggle" class="icon" aria-controls="sidebar" aria-expanded="true" title="Historial" aria-label="Historial">☰</button><h1 id="title" data-user-content>Conversación</h1><div class="mode-switch" role="group" aria-label="Modo de conversación"><button id="text-mode" type="button" aria-pressed="true">Texto</button><button id="voice-mode" type="button" aria-pressed="false">Voz</button></div><button id="conversation-options" class="icon" title="Opciones de esta conversación" aria-label="Opciones de esta conversación">⚙</button></header>
<div id="voice-pane" hidden>'''+controls+'''<details id="manual-voice"><summary>Revisión manual</summary>'''+CONTROLS+'''</details></div>
<div id="transcript" tabindex="0" aria-label="Historial"><div id="history" role="log" aria-label="Historial"></div><output id="notice" role="status"></output></div>
<div class="composer"><form id="chat"><label for="message" class="sr-only">Mensaje</label><textarea id="message" placeholder="Escribe un mensaje" required rows="2"></textarea><div class="composer-actions"><label><span><input id="web-requested" type="checkbox" disabled> Consultar internet</span></label><div class="toolbar"><button class="primary" id="send" disabled>Enviar</button><button type="button" id="cancel" disabled>Cancelar</button><button type="button" id="continue" hidden>Continuar desde el corte</button></div></div></form></div>
<button id="scroll-end" type="button" hidden>Ir al final</button>
<dialog id="conversation-panel" aria-labelledby="options-title"><div class="toolbar"><h2 id="options-title">Opciones de esta conversación</h2><button type="button" class="icon" data-close-dialog title="Cerrar" aria-label="Cerrar">×</button></div><p id="provider"></p><details class="conversation-options"><summary>Preferencias particulares</summary><p id="inherit-status"></p><button id="inherit" type="button">Heredar mis preferencias</button>'''+fields+'''</details><p id="web-status"></p><details class="composer-info"><summary>Consulta y privacidad</summary><p id="web-help"></p><p id="web-privacy">Jarvis no accede al historial del navegador. Una consulta envía el tema actual y, para referencias, contexto mínimo de esta conversación; nunca todo el historial. Mis conversaciones son privadas; el modelo activo es global. Buscar páginas no verifica tarifas ni inventario.</p></details><div class="toolbar"><button id="reset-task" disabled>Nueva tarea</button><button id="delete" class="danger" disabled>Eliminar</button></div></dialog>
<div hidden id="voice-settings-host">'''+fragment(CHAT_HTML,'voice-preferences')+'''</div></main></div><script>'''+controller(CHAT_HTML,'const q=s=>')+'''</script><script src="/voice.js"></script><script src="/workspace-chat.js"></script>'''
    markup=markup.replace('<script src="/voice.js"></script>','<script src="/speech-queue.js"></script><script src="/voice.js"></script>')
    if voice:
        markup=markup.replace('id="voice-pane" hidden','id="voice-pane"').replace('id="text-mode" type="button" aria-pressed="true"','id="text-mode" type="button" aria-pressed="false"').replace('id="voice-mode" type="button" aria-pressed="false"','id="voice-mode" type="button" aria-pressed="true"')
    return markup


LANGUAGES='''<section data-section="languages"><h2>Idiomas</h2><form id="languages"><fieldset disabled><div class="fields"><label>Idioma de la interfaz<select name="ui"><option value="es">Español</option><option value="en">English</option></select></label><label>Idioma predeterminado de respuesta<select name="response"><option value="es">Español</option><option value="en">English</option></select></label></div><button>Guardar idiomas</button></fieldset><output data-notice role="status"></output></form></section>'''


def settings_content(view):
    if view=='preferences':
        return '<h1>Preferencias</h1>'+LANGUAGES+'<section data-section="preferences"><h2>Conversación</h2>'+options('preferences','Guardar preferencias')+'<button id="reset">Heredar valores globales predeterminados</button></section><section data-section="voice"><h2>Voz</h2>'+fragment(CHAT_HTML,'voice-preferences').replace('<details id="voice-preferences">','<div id="voice-preferences">').replace('<summary>Mi voz</summary>','').replace('</details>','</div>')+'</section>'
    if view=='account':
        return '<h1>Cuenta</h1><section><h2>Identidad</h2><p id="account-identity" data-user-content></p><button id="account-logout">Salir</button></section><section data-section="password"><h2>Cambiar mi contraseña</h2>'+fragment(ACCOUNT_HTML,'password')+'</section>'
    if view=='information':
        return '''<h1>Información</h1><section data-section="information"><h2>Modelo y capacidades</h2><dl class="information-grid"><dt>Modelo activo confirmado</dt><dd id="info-model" data-user-content>Sin confirmar</dd><dt>Disponibilidad</dt><dd id="info-ready">Consultando</dd><dt>Capacidades disponibles</dt><dd id="info-capabilities">Consultando</dd><dt>Audio</dt><dd id="info-audio">Consultando</dd></dl><p>Un modelo activo global para todas las cuentas. Idioma y voz son personales; las conversaciones siguen siendo privadas.</p><details><summary>Diagnóstico</summary><pre id="info-diagnostic"></pre></details></section>'''
    if view=='models':
        root=Document(MODELS_HTML).root.find('main')
        root.children=[c for c in root.children if not isinstance(c,Element) or c.attrs.get('id')!='notice']
        for node in root.walk():
            if 'data-admin' in node.attrs:node.attrs.pop('hidden',None)
        for node in root.children:
            if isinstance(node,Element) and node.tag=='section' and node.find('model-register'):
                node.tag='details';node.attrs['id']='model-add'
                for child in node.children:
                    if isinstance(child,Element) and child.tag=='h2':child.tag='summary'
        # Main belongs to the shared settings shell.
        root.tag='';root.attrs={}
        return root.html()+'<script src="/models.js"></script>'
    if view=='users':
        root=Document(ADMIN_HTML).root.find('administration');root.attrs.pop('hidden',None)
        return '<h1>Usuarios</h1><button id="users-retry">Actualizar</button>'+root.html()+'<script>'+controller(ADMIN_HTML,'selectedUser=null')+'</script>'
    if view=='system':
        root=Document(SETTINGS_HTML).root
        result='<h1>Sistema</h1>'
        for identifier,title in (('services','Servicios de internet'),('resolution','Resolución adaptativa'),('options','Valores globales predeterminados'),('limits','Límites globales')):
            form=root.find(identifier);form.attrs.pop('hidden',None)
            result+='<section data-section="'+identifier+'"><h2>'+title+'</h2>'+form.html()+'</section>'
        result+='<details><summary>Diagnóstico del modelo y despliegue</summary><pre id="system-diagnostic"></pre></details>'
        return result
    raise ValueError('presentation_view')


def page(path,actor,locale,origin):
    translations=catalog() if locale=='en' else None
    login=path=='/login'
    ext_links=''.join(
        f'<a href="{escape(url)}" target="_blank" rel="noopener">{label}</a>'
        for env_k,label in (('JARVIS_OPENHANDS_URL','OpenHands'),('JARVIS_OPS_URL','Ops &amp; Quotas'))
        if (url:=os.getenv(env_k,'').strip())
    )
    header=NAV.replace('__USER_NAME__',escape(actor['username']) if actor else '')
    if ext_links:
        header=header.replace('</nav>',ext_links+'</nav>',1)
    content='';view='chat'
    if login:
        view='login';header='<header class="app-header"><a class="brand" href="/login">Jarvis</a>'+(f'<nav aria-label="Principal">{ext_links}</nav>' if ext_links else '')+'</header>'
        content=fragment(LOGIN_HTML,'main')
        content=content.replace('<form id="login">','<label>Idioma / Language<select id="login-language"><option value="es">Español</option><option value="en">English</option></select></label><form id="login">')
        content+='<script>'+controller(LOGIN_HTML,"querySelector('#transport')")+'</script>'
    elif path.startswith('/settings/'):
        view=path.rsplit('/',1)[1]
        links=[('preferences','Preferencias'),('account','Cuenta'),('information','Información')]
        if actor['role']=='admin':links += [('models','Modelos'),('users','Usuarios'),('system','Sistema')]
        navigation=''.join('<a href="/settings/'+key+'"'+(' aria-current="page"' if key==view else '')+'>'+label+'</a>' for key,label in links)
        section=Document(settings_content(view)).root
        if view=='information' and locale=='en':section.find('info-model').children=[catalog()['Sin confirmar']]
        for node in list(section.walk()):
            if 'data-section' in node.attrs:
                status=Document('<div class="section-status" role="status"><span>Consultando</span><button type="button" data-retry hidden>Reintentar</button></div>').root.children[0]
                node.children.insert(0,status)
            if node.tag=='form' and not any(isinstance(c,Element) and c.tag=='fieldset' for c in node.children):
                fieldset=Element('fieldset',[('disabled',None)]);fieldset.children=node.children;node.children=[fieldset]
        content='<div class="settings-layout"><aside><h2>Ajustes</h2><nav aria-label="Ajustes">'+navigation+'</nav></aside><main id="main" data-view="'+view+'"><output id="notice" role="status"></output>'+section.html()+'</main></div><script src="/workspace-settings.js"></script>'
    else:content=conversation(path=='/conversation')
    prefix='<!doctype html><html lang="'+locale+'"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,interactive-widget=resizes-content"><title>Jarvis</title><script>const publicOrigin='+json.dumps(origin)+";if(location.protocol==='http:'&&publicOrigin.startsWith('https://'))location.replace(publicOrigin+location.pathname+location.hash);</script>"+'<link rel="stylesheet" href="/ui.css"><script id="ui-catalog" type="application/json">'+json.dumps(catalog(),ensure_ascii=False).replace('<','\\u003c')+'</script><script src="/i18n.js"></script>'
    body='<body data-page="'+view+'">'+header
    # Session starts before view controllers; role/language markup is already correct.
    if not login:body+='<script src="/ui.js"></script><script src="/session.js"></script>'
    else:body+='<script src="/ui.js"></script>'
    body+=content+'<script src="/workspace.js"></script></body>'
    return prefix+Document(body).root.html(translations)+'</html>'
