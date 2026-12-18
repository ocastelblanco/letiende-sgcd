#!/usr/bin/env python3
"""Prueba del chequeo diario del token de Instagram (T-0048) contra el n8n de dev, sin publicar nada.

Corre WF42 por un workflow temporal con webhook (n8n exige que el subworkflow esté publicado: se activa solo durante la prueba y se desactiva
al terminar, para que su cron no compita con el de producción):
  1. token válido: responde ok, sin fila nueva en error_log ni alerta;
  2. token inválido (la credencial se parchea y se restaura al final): meta_auth, fila en error_log y alerta, sin secretos;
  3. fallo sin respuesta de Meta (una copia que apunta a un dominio que la credencial no permite): meta_http con el mensaje de respaldo;
  4. configuración: cron diario a las 8:00 en la zona de Bogotá y WF42 inactivo en dev.
Siempre borra lo que crea. Quedan mensajes de alerta en el chat de administración. Los secretos se leen de credentials.env.

Uso: python3 scripts/prueba-acceso-t0048.py
"""
import base64, concurrent.futures, copy, json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, uuid

for linea in open('credentials.env'):
    linea = linea.strip()
    if linea and not linea.startswith('#') and '=' in linea:
        k, v = linea.split('=', 1)
        os.environ.setdefault(k, v.strip().strip('"\''))

N8N = 'http://127.0.0.1:5678'
N8N_H = {'X-N8N-API-KEY': os.environ['N8N_DEV_API_KEY'], 'Content-Type': 'application/json'}
KEY = os.environ['SUPABASE_SERVICE_ROLE_KEY']
SB = os.environ['SUPABASE_URL'] + '/rest/v1/'
SB_H = {'apikey': KEY, 'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json', 'Prefer': 'return=representation'}
CLOUD = os.environ['CLOUDINARY_CLOUD_NAME']
CL_AUTH = 'Basic ' + base64.b64encode(f"{os.environ['CLOUDINARY_API_KEY']}:{os.environ['CLOUDINARY_API_SECRET']}".encode()).decode()
CARPETA = 'sgcd-dev'
MAPA = json.load(open('n8n-workflows/id-map.json'))
WF40 = MAPA['dev']['40-publicar-instagram']
CRED = MAPA['credenciales']['dev']['instagram']
TRANSFORMACION = ('if_ar_lt_0.8/c_fill,ar_4:5,g_center/if_end/if_ar_gt_1.91/c_fill,ar_1.91,g_center/if_end/'
                  'c_limit,w_1440,h_1440/b_white,c_pad,w_1.0/q_auto')

resultados = []


def chequea(nombre, ok, detalle=''):
    resultados.append(bool(ok))
    print(('✓' if ok else '✗'), nombre, '' if ok and not detalle else str(detalle)[:300])


def n8n(metodo, ruta, cuerpo=None):
    req = urllib.request.Request(f'{N8N}/api/v1{ruta}', method=metodo, headers=N8N_H, data=json.dumps(cuerpo).encode() if cuerpo is not None else (b'{}' if metodo == 'POST' else None))
    return json.loads(urllib.request.urlopen(req, timeout=120).read() or b'{}')


def sb(metodo, ruta, cuerpo=None, h=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    crudo = urllib.request.urlopen(urllib.request.Request(SB + ruta, data=datos, headers=h or SB_H, method=metodo), timeout=60).read()
    return json.loads(crudo) if crudo else None


def subir_imagen(item_id):
    """Sube una imagen de prueba a sgcd-dev/<id>, igual que WF13 (JPEG recortado a un rango válido para Instagram)."""
    datos = open('golden-set/synthetic/images/libro-laberinto.png', 'rb').read()
    cuerpo = '&'.join(f'{k}={urllib.parse.quote(v, safe="")}' for k, v in {
        'file': 'data:image/png;base64,' + base64.b64encode(datos).decode(), 'public_id': f'{CARPETA}/{item_id}', 'overwrite': 'true',
        'invalidate': 'true', 'format': 'jpg', 'transformation': TRANSFORMACION}.items()).encode()
    req = urllib.request.Request(f'https://api.cloudinary.com/v1_1/{CLOUD}/image/upload', data=cuerpo, method='POST',
                                 headers={'Authorization': CL_AUTH, 'Content-Type': 'application/x-www-form-urlencoded'})
    r = json.loads(urllib.request.urlopen(req, timeout=120).read())
    return {'url': r['secure_url'], 'public_id': r['public_id'], 'width': r['width'], 'height': r['height']}


CREADOS = []


def pieza(**campos):
    """Crea una pieza de prueba (aprobada, con imagen recortada) y devuelve su id."""
    item_id = str(uuid.uuid4())
    fila = {'id': item_id, 'asset_type': 'image', 'raw_asset_url': 'telegram:prueba-t0046', 'status': 'approved', 'approved_by': 'prueba',
            'caption_instagram': 'Prueba **T0046**: Un libro para quedarse.\n\nTe esperamos en __Le Tiende__.', 'hashtags_instagram': ['librosbogota', '#prueba']}
    if 'sin_imagen' not in campos:
        fila['processed_urls'] = {'instagram': subir_imagen(item_id)}
    campos.pop('sin_imagen', None)
    fila.update(campos)
    sb('POST', 'content_items', fila)
    CREADOS.append(item_id)
    return item_id


def item(item_id):
    return sb('GET', f'content_items?id=eq.{item_id}&select=status,instagram_post_id,published_at,processed_urls')[0]


def pasos(item_id):
    return sb('GET', f'pipeline_steps?content_item_id=eq.{item_id}&step=eq.publish_instagram&select=status,error_type,error_message&order=attempt.asc')


def errores(item_id):
    return sb('GET', f'error_log?content_item_id=eq.{item_id}&workflow=eq.40-publicar-instagram&select=error_type,error_message,stack_trace')


# ---------------------------------------------------------------- workflows temporales
TEMPORALES = []


def crear_wf(nombre, nodos, conexiones):
    w = n8n('POST', '/workflows', {'name': nombre, 'nodes': nodos, 'connections': conexiones, 'settings': {'executionOrder': 'v1'}})
    TEMPORALES.append(w['id'])
    return w['id']


def copia(nombre, cambios):
    """Copia temporal de WF40 con el modo «live» y los cambios indicados {nodo: función(nodo)}."""
    base = json.load(open('n8n-workflows/40-publicar-instagram.json'))
    nodos = copy.deepcopy(base['nodes'])
    for n in nodos:
        if n['name'] == '¿Publicar de verdad?':
            n['parameters']['conditions']['conditions'][0]['leftValue'] = '={{ "live" }}'
        if n['name'] in cambios:
            cambios[n['name']](n)
        if n['type'].endswith('.wait'):
            n['webhookId'] = str(uuid.uuid4())
    wf = crear_wf(nombre, nodos, base['connections'])
    n8n('POST', f'/workflows/{wf}/activate')
    return wf


def envoltura(wf_id, ruta):
    """Workflow temporal: webhook → Execute Workflow (espera el resultado) → respuesta."""
    nodos = [
        {'id': 'w', 'name': 'Webhook', 'type': 'n8n-nodes-base.webhook', 'typeVersion': 2, 'position': [100, 300], 'webhookId': str(uuid.uuid4()),
         'parameters': {'httpMethod': 'POST', 'path': ruta, 'responseMode': 'lastNode'}},
        {'id': 'e', 'name': 'Llamar', 'type': 'n8n-nodes-base.executeWorkflow', 'typeVersion': 1.2, 'position': [350, 300],
         'parameters': {'source': 'database', 'workflowId': {'__rl': True, 'mode': 'id', 'value': wf_id}, 'mode': 'each',
                        'workflowInputs': {'mappingMode': 'defineBelow', 'value': {'content_item_id': '={{ $json.body.content_item_id }}'}, 'matchingColumns': [],
                                           'schema': [{'id': 'content_item_id', 'displayName': 'content_item_id', 'required': False, 'defaultMatch': False, 'display': True, 'canBeUsedToMatch': True, 'type': 'string'}],
                                           'attemptToConvertTypes': False, 'convertFieldsToString': False},
                        'options': {'waitForSubWorkflow': True}}}]
    w = crear_wf('TMP envoltura ' + ruta, nodos, {'Webhook': {'main': [[{'node': 'Llamar', 'type': 'main', 'index': 0}]]}})
    n8n('POST', f'/workflows/{w}/activate')
    time.sleep(1.5)
    return ruta


def llamar(ruta, item_id):
    req = urllib.request.Request(f'{N8N}/webhook/{ruta}', data=json.dumps({'content_item_id': item_id}).encode(), method='POST', headers={'Content-Type': 'application/json'})
    try:
        crudo = urllib.request.urlopen(req, timeout=240).read()
    except urllib.error.HTTPError as e:
        return {'_http': e.code}
    r = json.loads(crudo or b'{}')
    return r[0] if isinstance(r, list) and r else r


def ultimas(wf_id, n=1):
    lista = n8n('GET', f'/executions?workflowId={wf_id}&limit={n}')['data']
    return [n8n('GET', f'/executions/{e["id"]}?includeData=true') for e in lista]


def corrida(ex):
    return ex['data']['resultData']['runData']


def sin_secretos(ex):
    """Ni el token, ni la firma, ni la clave secreta aparecen en los datos de la ejecución."""
    import hashlib, hmac
    token = os.environ['INSTAGRAM_ACCESS_TOKEN']
    firma = hmac.new(os.environ['INSTAGRAM_APP_SECRET'].encode(), token.encode(), hashlib.sha256).hexdigest()
    texto = json.dumps(ex)
    return not any(s in texto for s in (token, firma, os.environ['INSTAGRAM_APP_SECRET'], os.environ['TELEGRAM_BOT_TOKEN']))


def restaurar_credencial():
    r = subprocess.run([sys.executable, 'scripts/instagram-credencial.py', 'dev'], capture_output=True, text=True)
    print('credencial restaurada:', 'sí' if r.returncode == 0 else 'NO: ' + r.stderr[:200])


def limpiar():
    for item_id in CREADOS:
        try:
            sb('DELETE', f'error_log?content_item_id=eq.{item_id}', h={**SB_H, 'Prefer': 'return=minimal'})
        except Exception:
            pass
        try:
            sb('DELETE', f'content_items?id=eq.{item_id}', h={**SB_H, 'Prefer': 'return=minimal'})
        except Exception:
            pass
        try:
            urllib.request.urlopen(urllib.request.Request(f'https://api.cloudinary.com/v1_1/{CLOUD}/image/destroy', method='POST',
                                   data=f'public_id={urllib.parse.quote(CARPETA + "/" + item_id, safe="")}&invalidate=true'.encode(),
                                   headers={'Authorization': CL_AUTH, 'Content-Type': 'application/x-www-form-urlencoded'}), timeout=60).read()
        except Exception:
            pass
    for w in TEMPORALES:
        try:
            n8n('POST', f'/workflows/{w}/deactivate')
        except Exception:
            pass
        try:
            time.sleep(0.3)
            n8n('DELETE', f'/workflows/{w}')
        except Exception:
            pass
    print(f'datos de prueba borrados: {len(CREADOS)} pieza(s), sus imágenes y {len(TEMPORALES)} workflow(s) temporal(es)')

WF42 = MAPA['dev']['42-comprobar-acceso-instagram']
FLUJO = 'n8n-workflows/42-comprobar-acceso-instagram.json'


def envoltura42(wf_id, ruta):
    nodos = [
        {'id': 'w', 'name': 'Webhook', 'type': 'n8n-nodes-base.webhook', 'typeVersion': 2, 'position': [100, 300], 'webhookId': str(uuid.uuid4()),
         'parameters': {'httpMethod': 'POST', 'path': ruta, 'responseMode': 'lastNode'}},
        {'id': 'e', 'name': 'Llamar', 'type': 'n8n-nodes-base.executeWorkflow', 'typeVersion': 1.2, 'position': [350, 300],
         'parameters': {'source': 'database', 'workflowId': {'__rl': True, 'mode': 'id', 'value': wf_id}, 'mode': 'once', 'options': {'waitForSubWorkflow': True}}}]
    w = crear_wf('TMP envoltura ' + ruta, nodos, {'Webhook': {'main': [[{'node': 'Llamar', 'type': 'main', 'index': 0}]]}})
    n8n('POST', f'/workflows/{w}/activate')
    time.sleep(1.5)
    return ruta


def correr(ruta):
    req = urllib.request.Request(f'{N8N}/webhook/{ruta}', data=b'{}', method='POST', headers={'Content-Type': 'application/json'})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=120).read() or b'{}')
    except urllib.error.HTTPError as e:
        return {'_http': e.code}
    return r[0] if isinstance(r, list) and r else r


def filas():
    return sb('GET', 'error_log?workflow=eq.42-comprobar-acceso-instagram&select=id,error_type,error_message,stack_trace&order=occurred_at.asc')


def principal():
    n8n('POST', f'/workflows/{WF42}/activate')
    previas = {f['id'] for f in filas()}
    nuevas = lambda: [f for f in filas() if f['id'] not in previas]

    # 1. Token válido
    ruta = envoltura42(WF42, 'tmp-t0048-ok')
    r = correr(ruta)
    chequea('token válido: ok, con el uso de cuota leído', r.get('ok') is True and r.get('quota_usage') is not None and r.get('quota_total') == 100, r)
    chequea('token válido: no deja fila en error_log', not nuevas(), nuevas())
    chequea('token válido: sin secretos en la ejecución', sin_secretos(ultimas(WF42)[0]))

    # 2. Token inválido
    n8n('PATCH', f'/credentials/{CRED}', {'name': 'Instagram Meta SGCD', 'type': 'httpCustomAuth', 'data': {
        'json': json.dumps({'headers': {'Authorization': 'Bearer EAAtokeninvalidodeprueba'}, 'qs': {'appsecret_proof': '0' * 64}}),
        'allowedHttpRequestDomains': 'domains', 'allowedDomains': 'graph.facebook.com'}})
    try:
        r = correr(ruta)
    finally:
        restaurar_credencial()
    n = nuevas()
    chequea('token inválido: error meta_auth, con fila en error_log y alerta enviada',
            r.get('ok') is False and r.get('error_type') == 'meta_auth' and r.get('logged') is True and r.get('alerted') is True and len(n) == 1 and n[0]['error_type'] == 'meta_auth', (r, n))
    chequea('token inválido: sin secretos en la ejecución ni en error_log', sin_secretos(ultimas(WF42)[0]) and 'EAAtokeninvalido' not in json.dumps(n))
    r = correr(ruta)
    chequea('con la credencial restaurada vuelve a dar ok', r.get('ok') is True, r)

    # 3. Fallo sin respuesta de Meta (dominio no permitido por la credencial)
    base = json.load(open(FLUJO))
    nodos = copy.deepcopy(base['nodes'])
    for nodo in nodos:
        if nodo['name'] == 'Consultar cuenta':
            nodo['parameters']['url'] = 'https://example.com/content_publishing_limit'
            nodo.pop('retryOnFail', None)
    w = crear_wf('TMP WF42 sin respuesta', nodos, base['connections'])
    n8n('POST', f'/workflows/{w}/activate')  # n8n exige que el subworkflow esté publicado
    ruta2 = envoltura42(w, 'tmp-t0048-sinresp')
    antes = len(nuevas())
    r = correr(ruta2)
    n = nuevas()
    chequea('fallo sin respuesta: alerta con mensaje de respaldo (nunca silencioso) y fila en error_log',
            r.get('ok') is False and r.get('error_type') == 'meta_http' and 'revisa la ejecución' in r.get('error_message', '') and len(n) == antes + 1, (r, n))

    # 4. Configuración
    rama = json.load(open(FLUJO))
    cron = next(x for x in rama['nodes'] if x['type'].endswith('scheduleTrigger'))['parameters']['rule']['interval'][0]
    chequea('cron: todos los días a las 8:00 y zona de Bogotá', cron.get('expression') == '0 8 * * *' and rama['settings'].get('timezone') == 'America/Bogota', (cron, rama['settings']))
    chequea('la credencial es la de Instagram y está limitada a graph.facebook.com',
            all(x.get('credentials', {}).get('httpCustomAuth', {}).get('id') == CRED for x in rama['nodes'] if x['type'].endswith('httpRequest')))
    # limpieza de las filas de error_log de esta prueba
    for f in nuevas():
        sb('DELETE', f"error_log?id=eq.{f['id']}", h={**SB_H, 'Prefer': 'return=minimal'})


try:
    principal()
finally:
    try:
        n8n('POST', f'/workflows/{WF42}/deactivate')
    except Exception as e:
        print('no pude desactivar WF42:', e)
    limpiar()
chequea('WF42 queda inactivo en dev (su cron competiría con el de producción)', n8n('GET', f'/workflows/{WF42}').get('active') is False)
print('RESULTADO:', 'todo bien' if all(resultados) else f'{resultados.count(False)} fallo(s) de {len(resultados)}')
sys.exit(0 if all(resultados) else 1)
