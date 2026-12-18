#!/usr/bin/env python3
"""Prueba de errores y reintentos de la publicación en Instagram (T-0047) contra el n8n de dev, SIN publicar nunca.

Parte 1 (WF40): copias temporales de WF40 en modo «live» a las que se les fuerza un error clasificado, sin llamar a Meta:
  - fallo pasajero (meta_container_expired): la pieza vuelve a approved, paso failed, alerta; al tercer intento queda en error;
  - límite diario (meta_limit): la pieza vuelve a approved, paso waiting_quota, sin gastar intentos;
  - rechazo definitivo (meta_rejected): directo a error.
Parte 2 (WF41, el cron): con piezas en distintos estados comprueba cuáles retoma, usando el WF40 real del dev (modo dry_run:
crea un contenedor en Meta y se detiene) y la fecha de corte `desde` de la entrada manual. Deja WF41 activo solo mientras corre.
Siempre borra lo que crea. Quedan mensajes de alerta en el chat de administración. Los secretos se leen de credentials.env.

Uso: python3 scripts/prueba-reintentos-t0047.py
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


WF41 = MAPA['dev']['41-reintentar-publicaciones']
H_MIN = {**SB_H, 'Prefer': 'return=minimal'}


def hace(minutos):
    return time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime(time.time() - minutos * 60))


def paso(item_id, status, minutos, attempt, error_type=None):
    sb('POST', 'pipeline_steps', {'content_item_id': item_id, 'step': 'publish_instagram', 'attempt': attempt, 'status': status,
                                  'started_at': hace(minutos + 1), 'finished_at': hace(minutos), 'error_type': error_type}, h=H_MIN)


def fuerza_error(tipo):
    def f(n):
        n['parameters']['jsCode'] = f"throw new Error('{tipo}: error simulado de prueba');"
    return f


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


def principal():
    # ---- Parte 1: clasificación en WF40 (copias con el error forzado en «Evaluar contenedor»)
    for tipo in ('meta_container_expired', 'meta_container_error', 'meta_container_timeout'):
        wf = copia(f'TMP WF40 {tipo}', {'Evaluar contenedor': fuerza_error(tipo)})
        ruta = envoltura(wf, 'tmp-t0047-' + tipo.replace('_', '-'))
        a = pieza()
        r = llamar(ruta, a)
        chequea(f'{tipo}: la pieza vuelve a approved para reintentar, paso failed y alerta en error_log',
                r.get('ok') is False and r.get('will_retry') is True and item(a)['status'] == 'approved'
                and [x['status'] for x in pasos(a)] == ['failed'] and len(errores(a)) == 1, (r, pasos(a)))
        if tipo == 'meta_container_expired':
            r2 = llamar(ruta, a)
            chequea('segundo fallo pasajero: sigue reintentable (2 de 3)', r2.get('will_retry') is True and item(a)['status'] == 'approved'
                    and [x['status'] for x in pasos(a)] == ['failed', 'failed'], (r2, pasos(a)))
            r3 = llamar(ruta, a)
            chequea('tercer fallo pasajero: se agotan los intentos y la pieza queda en error',
                    r3.get('will_retry') is False and item(a)['status'] == 'error' and [x['status'] for x in pasos(a)] == ['failed'] * 3, (r3, pasos(a)))
            chequea('cada intento creó su propio paso: ningún contenedor se reutiliza (3 pasos, 3 filas en error_log)', len(errores(a)) == 3, errores(a))

    wf = copia('TMP WF40 limite', {'Evaluar contenedor': fuerza_error('meta_limit')})
    ruta = envoltura(wf, 'tmp-t0047-limite')
    b = pieza()
    for k in range(4):  # el límite diario no gasta intentos: ni la cuarta vez pasa a error
        r = llamar(ruta, b)
    chequea('límite diario: la pieza sigue approved tras 4 intentos, pasos waiting_quota y sin pasar a error',
            r.get('will_retry') is True and item(b)['status'] == 'approved' and [x['status'] for x in pasos(b)] == ['waiting_quota'] * 4, (r, pasos(b)))

    wf = copia('TMP WF40 rechazo definitivo', {'Evaluar contenedor': fuerza_error('meta_rejected')})
    ruta = envoltura(wf, 'tmp-t0047-rechazo')
    c = pieza()
    r = llamar(ruta, c)
    chequea('rechazo definitivo: pasa directo a error, sin reintento', r.get('will_retry') is False and item(c)['status'] == 'error'
            and [x['status'] for x in pasos(c)] == ['failed'], (r, pasos(c)))

    # ---- Parte 2: el cron WF41 (elige piezas; las publica el WF40 real del dev en modo de prueba)
    n8n('POST', f'/workflows/{WF41}/activate')
    desde = hace(120)
    try:
        sin_paso = pieza(updated_at=hace(5))
        sin_paso_reciente = pieza(updated_at=hace(0.3))
        sin_paso_vieja = pieza(updated_at=hace(90))
        fallida = pieza(updated_at=hace(40)); paso(fallida, 'failed', 20, 1, 'meta_container_expired')
        fallida_reciente = pieza(updated_at=hace(40)); paso(fallida_reciente, 'failed', 5, 1, 'meta_container_expired')
        cuota_pronto = pieza(updated_at=hace(100)); paso(cuota_pronto, 'waiting_quota', 30, 1, 'meta_limit')
        cuota_lista = pieza(updated_at=hace(100)); paso(cuota_lista, 'waiting_quota', 90, 1, 'meta_limit')
        omitida = pieza(updated_at=hace(30)); paso(omitida, 'skipped', 20, 1, 'dry_run')
        tres = pieza(updated_at=hace(30))
        for k in range(3): paso(tres, 'failed', 20 + k, k + 1, 'meta_http')
        antigua = pieza(updated_at=hace(300)); paso(antigua, 'failed', 200, 1, 'meta_http')
        esperadas = {sin_paso, fallida, cuota_lista}
        # una vuelta con tope alto: debe elegir exactamente las tres que corresponden
        wf_env = crear_wf('TMP envoltura WF41', [
            {'id': 'w', 'name': 'Webhook', 'type': 'n8n-nodes-base.webhook', 'typeVersion': 2, 'position': [100, 300], 'webhookId': str(uuid.uuid4()),
             'parameters': {'httpMethod': 'POST', 'path': 'tmp-t0047-cron', 'responseMode': 'lastNode'}},
            {'id': 'e', 'name': 'Llamar', 'type': 'n8n-nodes-base.executeWorkflow', 'typeVersion': 1.2, 'position': [350, 300],
             'parameters': {'source': 'database', 'workflowId': {'__rl': True, 'mode': 'id', 'value': WF41}, 'mode': 'once',
                            'workflowInputs': {'mappingMode': 'defineBelow', 'value': {'desde': '={{ $json.body.desde }}', 'max': '={{ $json.body.max }}'}, 'matchingColumns': [],
                                               'schema': [{'id': 'desde', 'displayName': 'desde', 'required': False, 'defaultMatch': False, 'display': True, 'canBeUsedToMatch': True, 'type': 'string'},
                                                          {'id': 'max', 'displayName': 'max', 'required': False, 'defaultMatch': False, 'display': True, 'canBeUsedToMatch': True, 'type': 'number'}],
                                               'attemptToConvertTypes': True, 'convertFieldsToString': False},
                            'options': {'waitForSubWorkflow': True}}}],
            {'Webhook': {'main': [[{'node': 'Llamar', 'type': 'main', 'index': 0}]]}})
        n8n('POST', f'/workflows/{wf_env}/activate'); time.sleep(1.5)
        req = urllib.request.Request(f'{N8N}/webhook/tmp-t0047-cron', data=json.dumps({'desde': desde, 'max': 10}).encode(), method='POST', headers={'Content-Type': 'application/json'})
        try:
            urllib.request.urlopen(req, timeout=280).read()
        except urllib.error.HTTPError as e:
            print('HTTP', e.code)
        # WF40 corrió en modo de prueba para cada elegida: cada una tiene ahora un paso nuevo
        def nuevos(i):
            return len(pasos(i))
        chequea('cron: retoma la aprobada sin paso (5 min), la fallida (20 min) y la de cuota lista (90 min)',
                all(nuevos(i) == (1 if i == sin_paso else 2) and pasos(i)[-1]['status'] == 'skipped' for i in (sin_paso, fallida, cuota_lista)),
                [(pasos(i)) for i in (sin_paso, fallida, cuota_lista)])
        chequea('cron: no toca la aprobada sin paso demasiado reciente, la muy vieja, la fallida reciente ni la de cuota reciente',
                nuevos(sin_paso_reciente) == 0 and nuevos(sin_paso_vieja) == 0 and nuevos(fallida_reciente) == 1 and nuevos(cuota_pronto) == 1,
                [nuevos(i) for i in (sin_paso_reciente, sin_paso_vieja, fallida_reciente, cuota_pronto)])
        chequea('cron: no toca la omitida por modo de prueba, la de 3 fallos ni la anterior a la fecha de corte',
                nuevos(omitida) == 1 and nuevos(tres) == 3 and nuevos(antigua) == 1, [nuevos(i) for i in (omitida, tres, antigua)])
        chequea('cron: las piezas retomadas quedan approved (el modo de prueba no publica)', all(item(i)['status'] == 'approved' for i in (sin_paso, fallida, cuota_lista)))
        # segunda vuelta: ahora tienen paso skipped y no se repiten
        antes = {i: nuevos(i) for i in (sin_paso, fallida, cuota_lista)}
        try: urllib.request.urlopen(urllib.request.Request(f'{N8N}/webhook/tmp-t0047-cron', data=json.dumps({'desde': desde, 'max': 10}).encode(), method='POST', headers={'Content-Type': 'application/json'}), timeout=120).read()
        except urllib.error.HTTPError: pass
        chequea('cron: una segunda vuelta no repite las piezas ya retomadas', all(nuevos(i) == antes[i] for i in antes), antes)
        # otra pieza publicándose hace poco: el cron no hace nada
        ocupada = pieza(status='publishing')
        otra = pieza(updated_at=hace(10)); paso(otra, 'failed', 20, 1, 'meta_http')
        try: urllib.request.urlopen(urllib.request.Request(f'{N8N}/webhook/tmp-t0047-cron', data=json.dumps({'desde': desde, 'max': 10}).encode(), method='POST', headers={'Content-Type': 'application/json'}), timeout=120).read()
        except urllib.error.HTTPError: pass
        chequea('cron: con otra pieza publicándose no retoma nada', nuevos(otra) == 1, pasos(otra))
    finally:
        n8n('POST', f'/workflows/{WF41}/deactivate')
        print('WF41 desactivado de nuevo en dev')


try:
    principal()
finally:
    limpiar()
print('RESULTADO:', 'todo bien' if all(resultados) else f'{resultados.count(False)} fallo(s) de {len(resultados)}')
sys.exit(0 if all(resultados) else 1)
