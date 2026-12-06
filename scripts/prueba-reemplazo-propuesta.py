#!/usr/bin/env python3
"""Prueba de que solo la propuesta vigente conserva los botones (hallazgo del 2026-12-03).

Antes, al regenerar o editar llegaba una propuesta nueva y la anterior seguía con botones vivos: aprobar la vieja aprobaba el texto nuevo.
Ahora WF32 guarda los message_id de la propuesta vigente (content_items.review_message_ids) y al mandar otra quita los botones de la anterior.

Crea una pieza detenida, la reabre (primera propuesta), edita su caption (segunda propuesta) y comprueba que los message_id se reemplazan y
que la primera propuesta ya no tiene botones. Despliega antes el router, WF31 y WF32 del repositorio en dev. Siempre borra lo que crea,
también sus propuestas del grupo; llegan dos propuestas de prueba al grupo de revisión mientras corre.
Los secretos se leen de credentials.env; nunca se pasan como argumento ni se imprimen.

Uso: python3 scripts/prueba-reemplazo-propuesta.py
"""
import json, os, pathlib, subprocess, sys, time, urllib.error, urllib.request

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
N8N_H = {'X-N8N-API-KEY': os.environ['N8N_DEV_API_KEY'], 'Content-Type': 'application/json'}
ADMIN = int(os.environ['TELEGRAM_ADMIN_CHAT_ID'])
REVISION = os.environ['TELEGRAM_APPROVER_CHAT_ID']
AUTORIZADO = int(os.environ['TELEGRAM_ALLOWED_USER_IDS'].split(',')[0])
BOT = os.environ['TELEGRAM_BOT_TOKEN']
KEY = os.environ['SUPABASE_SERVICE_ROLE_KEY']
SB = os.environ['SUPABASE_URL'] + '/rest/v1/'
SB_H = {'apikey': KEY, 'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json', 'Prefer': 'return=representation'}


def http(metodo, url, cuerpo=None, cab=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    crudo = urllib.request.urlopen(urllib.request.Request(url, data=datos, headers=cab or {}, method=metodo), timeout=120).read()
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


resultados = []
def chequea(nombre, ok, detalle=''):
    resultados.append(ok)
    print(('✓' if ok else '✗'), nombre, detalle)


creados = []
try:
    for n in ('00-router-telegram', '31-atender-revision', '32-enviar-revision'):
        desplegar(n)
    subida = subprocess.run(['curl', '-s', '--form-string', f'chat_id={ADMIN}', '--form-string', 'caption=Prueba de reemplazo de propuesta (puedes ignorar)',
                             '-F', 'photo=@golden-set/synthetic/images/libro-laberinto.png', f'https://api.telegram.org/bot{BOT}/sendPhoto'], capture_output=True, text=True).stdout
    try:
        file_id = json.loads(subida)['result']['photo'][-1]['file_id']
    except (KeyError, ValueError):
        sys.exit('✗ no pude subir la imagen de prueba a Telegram')
    item = sb('POST', 'content_items', {'asset_type': 'image', 'raw_asset_url': 'telegram:' + file_id, 'status': 'stalled', 'notes': 'Prueba reemplazo de propuesta',
                                        'caption_instagram': 'Caption original', 'hashtags_instagram': ['#prueba']})[0]['id']
    creados.append(item)
    ids = lambda: sb('GET', f'content_items?select=review_message_ids&id=eq.{item}')[0]['review_message_ids']
    n = int(time.time())

    chequea('Reabrir → 200', post({'update_id': n, 'callback_query': {'id': f'reemplazo{n}', 'from': {'id': AUTORIZADO, 'first_name': 'Prueba'}, 'data': f'reopen_{item}',
                                                                     'message': {'message_id': 1, 'chat': {'id': ADMIN}}}}) == 200)
    time.sleep(12)
    primera = ids()
    chequea('la primera propuesta queda registrada', bool(primera), str(primera))

    chequea('Editar (respuesta) → 200', post({'update_id': n + 1, 'message': {'message_id': n + 1, 'chat': {'id': ADMIN}, 'from': {'id': AUTORIZADO, 'first_name': 'Prueba'},
                                                                              'text': 'Caption editado', 'reply_to_message': {'from': {'is_bot': True}, 'text': f'✏️ Escribe el nuevo caption\n\nContenido: {item}'}}}) == 200)
    time.sleep(12)
    segunda = ids()
    chequea('la segunda propuesta reemplaza a la primera', bool(segunda) and bool(primera) and not set(segunda) & set(primera), f'{primera} → {segunda}')

    # Si la primera aún tuviera botones, esta llamada los quitaría y responde ok; ya sin botones, Telegram responde «message is not modified»
    cuerpo = {'chat_id': REVISION, 'message_id': primera[0], 'reply_markup': {'inline_keyboard': []}}
    try:
        r = http('POST', f'https://api.telegram.org/bot{BOT}/editMessageReplyMarkup', cuerpo, {'Content-Type': 'application/json'})
        detalle = str(r.get('ok'))
    except urllib.error.HTTPError as e:
        detalle = json.loads(e.read()).get('description', '')
    chequea('la primera propuesta ya no tiene botones', 'not modified' in detalle, detalle)
finally:
    print(f'propuestas borradas del grupo: {borrar_propuestas(creados, HOST)}')
    for i in creados:
        sb('DELETE', f'error_log?content_item_id=eq.{i}')
        sb('DELETE', f'content_items?id=eq.{i}')
    print(f'datos de prueba borrados: {len(creados)} item(s)')
print('RESULTADO:', 'todo bien' if resultados and all(resultados) else 'HAY FALLOS')
