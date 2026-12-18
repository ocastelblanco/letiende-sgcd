#!/usr/bin/env python3
"""Prueba de WF40 «Publicar en Instagram» (T-0046) contra el n8n de dev, SIN publicar nunca en Instagram.

Cada caso crea una pieza de prueba en Supabase (con su imagen en Cloudinary, carpeta sgcd-dev) y llama a WF40 por un workflow
temporal con webhook. Hay cuatro WF40: el real (modo dry_run del dev: crea el contenedor en Meta y se detiene) y tres copias
temporales con el modo en «live» pero con la publicación sustituida, de modo que ninguna pueda publicar:
  - simulacro: devuelve un id falso de publicación (prueba guardar, idempotencia y espaciado de 30 s);
  - rechazo: manda a Meta un creation_id inventado (Meta lo rechaza: prueba la clasificación del error);
  - ambigua: apunta a un dominio que la credencial no permite (falla sin respuesta de Meta: prueba el caso «no sé si se publicó»).
Casos: modo de prueba, caption sin ** y con hashtags, dos llamadas a la vez, otra publicación en curso, validaciones, pieza ya
publicada, token inválido (la credencial se restaura al final), simulacro, rechazo de Meta y publicación ambigua.
Siempre borra lo que crea (piezas, imágenes de Cloudinary, workflows temporales). Quedan mensajes de alerta en el chat de
administración (no se pueden borrar sin sus ids). Los secretos se leen de credentials.env; nunca se pasan como argumento ni se imprimen.

Uso: python3 scripts/prueba-publicar-t0046.py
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


def nodos_ejecutados(ex):
    return set(corrida(ex).keys())


def sin_secretos(ex):
    """Ni el token, ni la firma, ni la clave secreta aparecen en los datos de la ejecución."""
    import hashlib, hmac
    token = os.environ['INSTAGRAM_ACCESS_TOKEN']
    firma = hmac.new(os.environ['INSTAGRAM_APP_SECRET'].encode(), token.encode(), hashlib.sha256).hexdigest()
    texto = json.dumps(ex)
    return not any(s in texto for s in (token, firma, os.environ['INSTAGRAM_APP_SECRET'], os.environ['TELEGRAM_BOT_TOKEN']))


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


def restaurar_credencial():
    r = subprocess.run([sys.executable, 'scripts/instagram-credencial.py', 'dev'], capture_output=True, text=True)
    print('credencial restaurada:', 'sí' if r.returncode == 0 else 'NO: ' + r.stderr[:200])


def principal():
    real = envoltura(WF40, 'tmp-t0046-real')

    # 1. Modo de prueba: crea el contenedor en Meta, espera FINISHED y no publica; la pieza sigue aprobada
    a = pieza()
    r = llamar(real, a)
    chequea('modo de prueba: crea el contenedor y no publica', r.get('ok') is True and r.get('dry_run') is True and r.get('container_id'), r)
    chequea('modo de prueba: la pieza sigue aprobada, sin instagram_post_id', item(a)['status'] == 'approved' and item(a)['instagram_post_id'] is None, item(a))
    p = pasos(a)
    chequea('modo de prueba: el paso queda como omitido con dry_run', len(p) == 1 and p[0]['status'] == 'skipped' and p[0]['error_type'] == 'dry_run', p)
    ex = ultimas(WF40)[0]
    prep = corrida(ex)['Preparar publicación'][0]['data']['main'][0][0]['json']
    chequea('el caption sale sin ** ni __ y con los hashtags al final', '**' not in prep['caption'] and '__' not in prep['caption'] and prep['caption'].endswith('#librosbogota #prueba'), prep['caption'])
    chequea('la imagen es la recortada de Cloudinary', prep['image_url'].startswith(f'https://res.cloudinary.com/{CLOUD}/image/upload/'), prep['image_url'][:60])
    chequea('Publicar en Instagram no se ejecutó en modo de prueba', 'Publicar en Instagram' not in nodos_ejecutados(ex))
    chequea('la ejecución no tiene token, firma ni claves', sin_secretos(ex))

    # 2. Dos llamadas a la vez para la misma pieza: solo una la toma
    b = pieza()
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        rs = list(pool.map(lambda _: llamar(real, b), range(2)))
    hechas = [r for r in rs if r.get('dry_run')]
    omitidas = [r for r in rs if r.get('skipped')]
    chequea('dos llamadas a la vez: una procesa y la otra se omite', len(hechas) == 1 and len(omitidas) == 1, rs)
    chequea('dos llamadas a la vez: un solo paso publish_instagram', len(pasos(b)) == 1, pasos(b))

    # 3. Otra publicación en curso: la pieza queda aprobada en cola
    c = pieza()
    d = pieza(status='publishing')
    r = llamar(real, c)
    chequea('con otra pieza publicándose: queda en cola', r.get('skipped') is True and r.get('queued') is True and item(c)['status'] == 'approved', r)
    sb('PATCH', f'content_items?id=eq.{d}', {'status': 'approved'})

    # 4. Validaciones: la pieza pasa a error (nunca se podrá publicar; así el cron de reintentos no la repite) y dejan fila en error_log
    for nombre, kw in [('sin imagen recortada', {'sin_imagen': True}), ('caption de más de 2.200 caracteres', {'caption_instagram': 'x' * 2300, 'hashtags_instagram': []}),
                       ('más de 30 hashtags', {'hashtags_instagram': [f'h{i}' for i in range(31)]}), ('sin caption', {'caption_instagram': '  ', 'hashtags_instagram': []})]:
        v = pieza(**kw)
        r = llamar(real, v)
        e = errores(v)
        chequea(f'validación ({nombre}): falla, la pieza pasa a error y queda en error_log',
                r.get('ok') is False and r.get('error_type') == 'validation' and item(v)['status'] == 'error' and len(e) == 1, r)

    # 5. Ya publicada: no vuelve a publicarse y no llama a Meta
    h = pieza(status='published', instagram_post_id='17999999999999991', published_at='2026-01-01T00:00:00+00:00')
    r = llamar(real, h)
    chequea('pieza ya publicada: se omite', r.get('skipped') is True and r.get('reason') == 'ya publicada', r)
    chequea('pieza ya publicada: no se llamó a Meta', 'Crear contenedor' not in nodos_ejecutados(ultimas(WF40)[0]))
    h2 = pieza(instagram_post_id='17999999999999992')  # inconsistente: aprobada pero con id de publicación
    r = llamar(real, h2)
    chequea('aprobada pero con instagram_post_id: se omite', r.get('skipped') is True and r.get('reason') == 'ya publicada', r)

    # 6. Pieza en otro estado
    o = pieza(status='ready_for_review')
    r = llamar(real, o)
    chequea('pieza que no está aprobada: se omite', r.get('skipped') is True and 'ready_for_review' in str(r.get('reason')), r)

    # 7. Token inválido: error visible, pieza en error, nada de secretos
    t = pieza()
    n8n('PATCH', f'/credentials/{CRED}', {'name': 'Instagram Meta SGCD', 'type': 'httpCustomAuth', 'data': {
        'json': json.dumps({'headers': {'Authorization': 'Bearer EAAtokeninvalidodeprueba'}, 'qs': {'appsecret_proof': '0' * 64}}),
        'allowedHttpRequestDomains': 'domains', 'allowedDomains': 'graph.facebook.com'}})
    try:
        r = llamar(real, t)
    finally:
        restaurar_credencial()
    e = errores(t)
    chequea('token inválido: error meta_auth, pieza en error y fila en error_log', r.get('ok') is False and r.get('error_type') == 'meta_auth' and item(t)['status'] == 'error' and len(e) == 1 and e[0]['error_type'] == 'meta_auth', (r, e))
    chequea('token inválido: el paso queda failed', [x['status'] for x in pasos(t)] == ['failed'], pasos(t))
    chequea('token inválido: sin secretos en la ejecución ni en error_log', sin_secretos(ultimas(WF40)[0]) and 'EAAtokeninvalido' not in json.dumps(e))

    # 8. Simulacro de publicación (id falso): guarda, es idempotente y respeta los 30 s
    def simulacro(n):
        n['type'] = 'n8n-nodes-base.code'; n['typeVersion'] = 2
        n['parameters'] = {'jsCode': "return [{ json: { statusCode: 200, body: { id: '17999999999999999' } } }];"}
        n.pop('credentials', None); n['onError'] = 'continueErrorOutput'
    wf_sim = copia('TMP WF40 simulacro', {'Publicar en Instagram': simulacro})
    sim = envoltura(wf_sim, 'tmp-t0046-sim')
    s = pieza()
    r = llamar(sim, s)
    chequea('simulacro: publica y guarda el id', r.get('published') is True and r.get('instagram_post_id') == '17999999999999999', r)
    i = item(s)
    chequea('simulacro: la pieza queda published con id y fecha', i['status'] == 'published' and i['instagram_post_id'] == '17999999999999999' and i['published_at'], i)
    chequea('simulacro: el paso queda succeeded', [x['status'] for x in pasos(s)] == ['succeeded'], pasos(s))
    r2 = llamar(sim, s)
    chequea('simulacro: aprobar otra vez no publica dos veces', r2.get('skipped') is True and r2.get('reason') == 'ya publicada', r2)
    chequea('simulacro: la segunda llamada no tocó a Meta', 'Crear contenedor' not in nodos_ejecutados(ultimas(wf_sim)[0]))
    s2 = pieza()
    t0 = time.time()
    r3 = llamar(sim, s2)
    dur = time.time() - t0
    prep2 = corrida(ultimas(wf_sim)[0])['Preparar publicación'][0]['data']['main'][0][0]['json']
    chequea('simulacro: espera lo que falta de los 30 s entre publicaciones', r3.get('published') is True and prep2['wait_s'] > 0 and dur >= prep2['wait_s'] - 1, (prep2['wait_s'], round(dur, 1)))

    # 9. Meta rechaza la publicación (creation_id inventado): error definitivo, pieza en error
    def rechazo(n):
        n['parameters']['jsonBody'] = '={{ JSON.stringify({ creation_id: "17999999999999998" }) }}'
    wf_rech = copia('TMP WF40 rechazo', {'Publicar en Instagram': rechazo})
    rech = envoltura(wf_rech, 'tmp-t0046-rech')
    m = pieza()
    r = llamar(rech, m)
    e = errores(m)
    chequea('rechazo de Meta: error clasificado, pieza en error y fila en error_log',
            r.get('ok') is False and r.get('error_type', '').startswith('meta_') and item(m)['status'] == 'error' and len(e) == 1, (r.get('error_type'), r.get('error_message'), e))
    chequea('rechazo de Meta: no quedó instagram_post_id', item(m)['instagram_post_id'] is None)

    # 10. Publicación ambigua (sin respuesta de Meta): la pieza NO vuelve a approved ni a error
    def ambigua(n):
        n['parameters']['url'] = 'https://example.com/media_publish'
    wf_amb = copia('TMP WF40 ambigua', {'Publicar en Instagram': ambigua})
    amb = envoltura(wf_amb, 'tmp-t0046-amb')
    q = pieza()
    r = llamar(amb, q)
    e = errores(q)
    chequea('publicación ambigua: se queda en publishing y se alerta como ambigua',
            r.get('ok') is False and item(q)['status'] == 'publishing' and len(e) == 1 and e[0]['error_type'] == 'publish_ambiguous', (r, e))


try:
    principal()
finally:
    limpiar()
print('RESULTADO:', 'todo bien' if all(resultados) else f'{resultados.count(False)} fallo(s) de {len(resultados)}')
sys.exit(0 if all(resultados) else 1)
