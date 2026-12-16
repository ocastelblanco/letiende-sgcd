#!/usr/bin/env python3
"""Prueba de que el bot token ya no queda en los datos de ejecución de n8n (BASE-25, T-0041).

Antes, WF30, WF31 y WF21 armaban la URL de descarga con el token del bot y la pasaban por WF20 y WF10, de modo que quedaba
guardada en los datos de ejecución (14 días). Ahora pasan la referencia telegram:<file_id> y WF10 arma la URL dentro de su
nodo «Descargar imagen», sin sacarla.
Esta prueba, contra dev: despliega WF10, WF21, WF30 y WF31; sube una imagen real; la manda al router como foto (ingesta de
punta a punta); pulsa «Regenerar» (segundo camino que descargaba la imagen); fuerza un fallo de descarga en WF10 (llamándolo
con un file_id inexistente mediante un workflow temporal, porque WF30, WF31 y WF21 lo comprueban antes con getFile y no llegan
a él) y verifica que el fallo queda registrado sin el token; y busca el token en TODAS las ejecuciones que nacieron durante
la prueba, de cualquier workflow. El fallo manda un aviso de error de prueba al chat de administración. Siempre borra lo que crea; llegan propuestas de prueba al grupo de revisión
y se borran. Usa Gemini (3 llamadas, nivel gratuito).
Los secretos se leen de credentials.env; nunca se pasan como argumento ni se imprimen.

Uso: python3 scripts/prueba-token-fuera-de-datos.py
"""
import json, os, pathlib, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

from limpiar_propuestas import borrar_propuestas

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
for linea in open('credentials.env'):
    linea = linea.strip()
    if linea and not linea.startswith('#') and '=' in linea:
        k, v = linea.split('=', 1)
        os.environ.setdefault(k, v.strip().strip('"\''))

HOST = 'http://127.0.0.1:5678'
MAPA = json.load(open('n8n-workflows/id-map.json'))['dev']
ADMIN = int(os.environ['TELEGRAM_ADMIN_CHAT_ID'])
AUTORIZADO = int(os.environ['TELEGRAM_ALLOWED_USER_IDS'].split(',')[0])
BOT = os.environ['TELEGRAM_BOT_TOKEN']
KEY = os.environ['SUPABASE_SERVICE_ROLE_KEY']
SB = os.environ['SUPABASE_URL'] + '/rest/v1/'
SB_H = {'apikey': KEY, 'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json', 'Prefer': 'return=representation'}
N8N_H = {'X-N8N-API-KEY': os.environ['N8N_DEV_API_KEY'], 'Content-Type': 'application/json'}
ETIQUETA = 'Prueba token fuera de datos'


def http(metodo, url, cuerpo=None, cab=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    crudo = urllib.request.urlopen(urllib.request.Request(url, data=datos, headers=cab, method=metodo), timeout=120).read()
    return json.loads(crudo) if crudo else None


sb = lambda m, r, c=None: http(m, SB + r, c, SB_H)


def desplegar(nombre):
    wf = json.load(open(f'n8n-workflows/{nombre}.json'))
    http('PUT', f'{HOST}/api/v1/workflows/{MAPA[nombre]}', {k: wf[k] for k in ('name', 'nodes', 'connections', 'settings')}, N8N_H)
    http('POST', f'{HOST}/api/v1/workflows/{MAPA[nombre]}/activate', None, N8N_H)


def post(update):
    req = urllib.request.Request(f'{HOST}/webhook/sgcd-telegram', data=json.dumps(update).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'x-telegram-bot-api-secret-token': os.environ['TELEGRAM_WEBHOOK_SECRET']})
    return urllib.request.urlopen(req, timeout=120).status


def espera_propuesta(item, antes=()):
    """Espera a que el item vuelva a ready_for_review con una propuesta enviada distinta de las de `antes`."""
    for _ in range(40):
        time.sleep(6)
        fila = sb('GET', f'content_items?select=status,review_message_ids&id=eq.{item}')[0]
        ids = fila['review_message_ids'] or []
        if fila['status'] == 'ready_for_review' and ids and not set(ids) & set(antes):
            return ids
        if fila['status'] in ('error', 'stalled'):
            return None
    return None


resultados = []
def chequea(nombre, ok, detalle=''):
    resultados.append(ok)
    print(('✓' if ok else '✗'), nombre, detalle)


creados = []
inicio_ms = int(time.time() * 1000)
try:
    for n in ('10-extraer-visual', '21-reintentar-pendientes', '30-recibir-pieza', '31-atender-revision'):
        desplegar(n)
    nodo = next(x for x in json.load(open('n8n-workflows/10-extraer-visual.json'))['nodes'] if x['name'] == 'Descargar imagen')
    chequea('«Descargar imagen» es un nodo Code (no un HTTP con la URL en un parámetro)', nodo['type'] == 'n8n-nodes-base.code')

    subida = subprocess.run(['curl', '-s', '--form-string', f'chat_id={ADMIN}', '--form-string', f'caption={ETIQUETA} (imagen sintética, puedes ignorar)',
                             '-F', 'photo=@golden-set/synthetic/images/libro-laberinto.png', f'https://api.telegram.org/bot{BOT}/sendPhoto'], capture_output=True, text=True).stdout
    try:
        file_id = json.loads(subida)['result']['photo'][-1]['file_id']
    except (KeyError, ValueError):
        sys.exit('✗ no pude subir la imagen de prueba a Telegram')

    n = int(time.time())
    foto = {'update_id': n, 'message': {'message_id': n, 'chat': {'id': ADMIN}, 'from': {'id': AUTORIZADO, 'first_name': 'Prueba'},
                                        'caption': f'{ETIQUETA}. Libros: El laberinto de las palabras, de Marta Quintero', 'photo': [{'file_id': file_id}]}}
    chequea('foto → 200', post(foto) == 200)
    item = None
    for _ in range(10):
        time.sleep(3)
        filas = sb('GET', f'content_items?select=id&notes=like.{urllib.parse.quote(ETIQUETA)}*')
        if filas:
            item = filas[0]['id']
            creados.append(item)
            break
    chequea('la foto creó un content_item', bool(item))
    if item:
        primera = espera_propuesta(item)
        chequea('ingesta de punta a punta: ready_for_review con propuesta enviada', bool(primera), str(primera))
        pasos = [(p['step'], p['status']) for p in sb('GET', f'pipeline_steps?select=step,status&content_item_id=eq.{item}&order=started_at,id')]
        chequea('pasos ingest → review_send con éxito', [p[0] for p in pasos][:6] == ['ingest', 'prepare_image', 'extract_visual', 'write_captions', 'validate_captions', 'review_send'] and all(p[1] == 'succeeded' for p in pasos), str(pasos))
        chequea('la base guarda telegram:<file_id>', sb('GET', f'content_items?select=raw_asset_url&id=eq.{item}')[0]['raw_asset_url'].startswith('telegram:'))

        if primera:
            n += 1
            chequea('Regenerar → 200', post({'update_id': n, 'callback_query': {'id': f'tok{n}', 'from': {'id': AUTORIZADO, 'first_name': 'Prueba'}, 'data': f'regenerate_{item}',
                                                                              'message': {'message_id': 1, 'chat': {'id': ADMIN}}}}) == 200)
            segunda = espera_propuesta(item, primera)
            chequea('regenerar descarga la imagen otra vez y envía una propuesta nueva', bool(segunda), str(segunda))

    # Fallo de descarga: WF10 recibe un file_id con formato válido pero inexistente. Se llama con un workflow temporal
    falso = sb('POST', 'content_items', {'asset_type': 'image', 'raw_asset_url': 'telegram:' + 'A' * 24, 'status': 'processing', 'notes': ETIQUETA + ' (fallo de descarga)'})[0]['id']
    creados.append(falso)
    ruta = f'prueba-token-{int(time.time())}'
    temporal = http('POST', f'{HOST}/api/v1/workflows', {
        'name': 'Prueba temporal - fallo de descarga WF10', 'settings': {'executionOrder': 'v1'},
        'nodes': [
            {'id': 'b0000000-0000-4000-8000-000000000001', 'name': 'Entrada', 'type': 'n8n-nodes-base.webhook', 'typeVersion': 2, 'position': [0, 0],
             'webhookId': 'b0000000-0000-4000-8000-0000000000a1', 'parameters': {'httpMethod': 'POST', 'path': ruta, 'responseMode': 'onReceived'}},
            {'id': 'b0000000-0000-4000-8000-000000000002', 'name': 'Llamar WF10', 'type': 'n8n-nodes-base.executeWorkflow', 'typeVersion': 1.2, 'position': [250, 0],
             'parameters': {'source': 'database', 'workflowId': {'__rl': True, 'mode': 'id', 'value': MAPA['10-extraer-visual']}, 'mode': 'each',
                            'workflowInputs': {'mappingMode': 'defineBelow', 'value': {'content_item_id': '={{ $json.body.content_item_id }}', 'image_url': '={{ $json.body.image_url }}'},
                                               'matchingColumns': [], 'schema': [{'id': 'content_item_id', 'displayName': 'content_item_id', 'required': False, 'defaultMatch': False, 'display': True, 'canBeUsedToMatch': True, 'type': 'string'},
                                                                                {'id': 'image_url', 'displayName': 'image_url', 'required': False, 'defaultMatch': False, 'display': True, 'canBeUsedToMatch': True, 'type': 'string'}],
                                               'attemptToConvertTypes': False, 'convertFieldsToString': False},
                            'options': {'waitForSubWorkflow': True}}}],
        'connections': {'Entrada': {'main': [[{'node': 'Llamar WF10', 'type': 'main', 'index': 0}]]}}}, N8N_H)
    try:
        http('POST', f"{HOST}/api/v1/workflows/{temporal['id']}/activate", None, N8N_H)
        llamada = urllib.request.Request(f'{HOST}/webhook/{ruta}', data=json.dumps({'content_item_id': falso, 'image_url': 'telegram:' + 'A' * 24}).encode(),
                                         method='POST', headers={'Content-Type': 'application/json'})
        estado = None
        for _ in range(5):  # el webhook tarda un instante en registrarse tras activar
            try:
                estado = urllib.request.urlopen(llamada, timeout=60).status
                break
            except urllib.error.HTTPError as e:
                estado = e.code
                time.sleep(2)
        chequea('workflow temporal → 200', estado == 200, str(estado))
        paso = None
        for _ in range(20):
            time.sleep(3)
            filas = sb('GET', f'pipeline_steps?select=status,error_type,error_message&content_item_id=eq.{falso}&step=eq.extract_visual')
            if filas and filas[0]['status'] != 'started':
                paso = filas[0]
                break
        chequea('el fallo de descarga cierra el paso como failed con error download', bool(paso) and paso['status'] == 'failed' and paso['error_type'] == 'download', str(paso and (paso['status'], paso['error_type'])))
        chequea('el mensaje del fallo no contiene el token ni una URL con «bot…:»', bool(paso) and BOT not in (paso['error_message'] or '') and not re.search(r'bot\d+:', paso['error_message'] or ''), (paso or {}).get('error_message', '')[:120])
        filas = sb('GET', f'error_log?select=error_message&content_item_id=eq.{falso}')
        chequea('error_log registró el fallo sin el token', bool(filas) and all(BOT not in (f['error_message'] or '') for f in filas), f'{len(filas)} fila(s)')
    finally:
        # n8n responde 409 al borrar un workflow recién desactivado: se reintenta unos segundos
        try:
            http('POST', f"{HOST}/api/v1/workflows/{temporal['id']}/deactivate", None, N8N_H)
        except Exception as e:
            print('aviso: no pude desactivar el workflow temporal:', type(e).__name__)
        for _ in range(8):
            time.sleep(3)
            try:
                http('DELETE', f"{HOST}/api/v1/workflows/{temporal['id']}", None, N8N_H)
                break
            except Exception as e:
                ultimo = type(e).__name__
        else:
            print('aviso: el workflow temporal no se borró:', ultimo, '(', temporal['id'], ')')

    # El token no debe aparecer en ninguna ejecución nacida durante la prueba (sin imprimirlo)
    time.sleep(5)
    lista = http('GET', f'{HOST}/api/v1/executions?limit=100&includeData=false', None, N8N_H)['data']
    nuevas = [e for e in lista if e.get('startedAt') and
              time.mktime(time.strptime(e['startedAt'][:19], '%Y-%m-%dT%H:%M:%S')) - time.timezone >= inicio_ms / 1000 - 5]
    con_token = []
    for e in nuevas:
        datos = json.dumps(http('GET', f"{HOST}/api/v1/executions/{e['id']}?includeData=true", None, N8N_H))
        if BOT in datos or BOT.split(':')[-1] in datos:
            con_token.append((e['id'], e['workflowId']))
    chequea(f'ninguna de las {len(nuevas)} ejecuciones nuevas contiene el token del bot', not con_token and len(nuevas) >= 8, str(con_token))
finally:
    print(f'propuestas borradas del grupo: {borrar_propuestas(creados, HOST)}')
    for i in creados:
        sb('DELETE', f'error_log?content_item_id=eq.{i}')
        sb('DELETE', f'content_items?id=eq.{i}')
    print(f'datos de prueba borrados: {len(creados)} item(s)')
print('RESULTADO:', 'todo bien' if resultados and all(resultados) else 'HAY FALLOS')
sys.exit(0 if resultados and all(resultados) else 1)
