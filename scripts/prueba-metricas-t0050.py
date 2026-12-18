#!/usr/bin/env python3
"""Prueba del cambio de WF05 (T-0050) contra el n8n de dev: las métricas de Instagram usan la credencial «Instagram Meta SGCD».

WF05 no existe en dev y su cron correría con datos de producción, así que no se importa: se arma un workflow temporal con los nodos
REALES «GET Instagram Insights» y «Normalizar métricas Instagram» tomados de n8n-workflows/05-metricas.json, alimentados con un id de
publicación inexistente (no se toca ninguna pieza ni se publica nada). Casos:
  1. token válido: Meta acepta la autenticación y responde un error de objeto (no de token); el nodo no corta;
  2. token inválido (la credencial se parchea y se restaura al final): Normalizar corta con «meta_auth» (regla A07: no se silencia);
  3. ni el token ni la firma aparecen en los datos de ejecución y la URL ya no lleva access_token;
  4. WF05 ya no usa ninguna variable INSTAGRAM_* del entorno.
Siempre borra lo que crea. Los secretos se leen de credentials.env; nunca se pasan como argumento ni se imprimen.

Uso: python3 scripts/prueba-metricas-t0050.py
"""
import hashlib, hmac, json, os, subprocess, sys, time, urllib.error, urllib.request, uuid

for linea in open('credentials.env'):
    linea = linea.strip()
    if linea and not linea.startswith('#') and '=' in linea:
        k, v = linea.split('=', 1)
        os.environ.setdefault(k, v.strip().strip('"\''))

N8N = 'http://127.0.0.1:5678'
H = {'X-N8N-API-KEY': os.environ['N8N_DEV_API_KEY'], 'Content-Type': 'application/json'}
CRED = json.load(open('n8n-workflows/id-map.json'))['credenciales']['dev']['instagram']
FLUJO = 'n8n-workflows/05-metricas.json'
resultados, TEMPORALES = [], []


def chequea(nombre, ok, detalle=''):
    resultados.append(bool(ok))
    print(('✓' if ok else '✗'), nombre, '' if ok and not detalle else str(detalle)[:300])


def n8n(metodo, ruta, cuerpo=None):
    req = urllib.request.Request(f'{N8N}/api/v1{ruta}', method=metodo, headers=H, data=json.dumps(cuerpo).encode() if cuerpo is not None else (b'{}' if metodo == 'POST' else None))
    return json.loads(urllib.request.urlopen(req, timeout=120).read() or b'{}')


def restaurar_credencial():
    r = subprocess.run([sys.executable, 'scripts/instagram-credencial.py', 'dev'], capture_output=True, text=True)
    print('credencial restaurada:', 'sí' if r.returncode == 0 else 'NO: ' + r.stderr[:200])


def limpiar():
    for w in TEMPORALES:
        try:
            n8n('POST', f'/workflows/{w}/deactivate')
        except Exception:
            pass
        try:
            time.sleep(0.5)
            n8n('DELETE', f'/workflows/{w}')
        except Exception:
            pass
    print(f'workflows temporales borrados: {len(TEMPORALES)}')


def armar():
    base = json.load(open(FLUJO))
    real = {n['name']: n for n in base['nodes'] if n['name'] in ('GET Instagram Insights', 'Normalizar métricas Instagram')}
    ruta = 'tmp-t0050-' + uuid.uuid4().hex[:8]
    nodos = [
        {'id': 'w', 'name': 'Webhook', 'type': 'n8n-nodes-base.webhook', 'typeVersion': 2, 'position': [100, 300], 'webhookId': str(uuid.uuid4()),
         'parameters': {'httpMethod': 'POST', 'path': ruta, 'responseMode': 'lastNode'}},
        # El nodo real de WF05 lee «tiene-instagram»; aquí lo hace un Code con un id de publicación que no existe
        {'id': 'ti', 'name': 'tiene-instagram', 'type': 'n8n-nodes-base.code', 'typeVersion': 2, 'position': [350, 300],
         'parameters': {'jsCode': "return [{ json: { id: 'prueba-t0050', instagram_post_id: '17999999999999999' } }];"}},
        real['GET Instagram Insights'], real['Normalizar métricas Instagram']]
    nodos[2]['position'], nodos[3]['position'] = [600, 300], [850, 300]
    conex = {'Webhook': {'main': [[{'node': 'tiene-instagram', 'type': 'main', 'index': 0}]]},
             'tiene-instagram': {'main': [[{'node': 'GET Instagram Insights', 'type': 'main', 'index': 0}]]},
             'GET Instagram Insights': {'main': [[{'node': 'Normalizar métricas Instagram', 'type': 'main', 'index': 0}]]}}
    w = n8n('POST', '/workflows', {'name': 'TMP WF05 métricas Instagram', 'nodes': nodos, 'connections': conex, 'settings': {'executionOrder': 'v1'}})
    TEMPORALES.append(w['id'])
    n8n('POST', f"/workflows/{w['id']}/activate")
    time.sleep(1.5)
    return w['id'], ruta


def correr(ruta):
    req = urllib.request.Request(f'{N8N}/webhook/{ruta}', data=b'{}', method='POST', headers={'Content-Type': 'application/json'})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=120).read() or b'{}')
        return 200, (r[0] if isinstance(r, list) and r else r)
    except urllib.error.HTTPError as e:
        return e.code, {}


def ultima(wf):
    lista = n8n('GET', f'/executions?workflowId={wf}&limit=1')['data']
    return n8n('GET', f'/executions/{lista[0]["id"]}?includeData=true')


def principal():
    wf, ruta = armar()

    # 1. Token válido
    codigo, r = correr(ruta)
    ex = ultima(wf)
    err = (r.get('raw_data') or {}).get('error') or {}
    chequea('token válido: el flujo no corta y Meta no rechaza el token (responde un error de objeto, no de autenticación)',
            codigo == 200 and r.get('platform') == 'instagram' and err.get('code') not in (190, 10, 102) and not (200 <= int(err.get('code') or 0) <= 299), (codigo, err))
    token = os.environ['INSTAGRAM_ACCESS_TOKEN']
    firma = hmac.new(os.environ['INSTAGRAM_APP_SECRET'].encode(), token.encode(), hashlib.sha256).hexdigest()
    texto = json.dumps(ex)
    chequea('sin token, firma ni clave secreta en los datos de ejecución', not any(s in texto for s in (token, firma, os.environ['INSTAGRAM_APP_SECRET'])))
    chequea('la URL ya no lleva access_token', 'access_token' not in texto)

    # 2. Token inválido: no se silencia
    n8n('PATCH', f'/credentials/{CRED}', {'name': 'Instagram Meta SGCD', 'type': 'httpCustomAuth', 'data': {
        'json': json.dumps({'headers': {'Authorization': 'Bearer EAAtokeninvalidodeprueba'}, 'qs': {'appsecret_proof': '0' * 64}}),
        'allowedHttpRequestDomains': 'domains', 'allowedDomains': 'graph.facebook.com'}})
    try:
        codigo, r = correr(ruta)
        ex = ultima(wf)
    finally:
        restaurar_credencial()
    mensaje = json.dumps(ex.get('data', {}).get('resultData', {}).get('error', {}))
    chequea('token inválido: Normalizar corta con meta_auth (la ejecución falla y no devuelve ceros)',
            ex.get('status') == 'error' and 'meta_auth' in mensaje and codigo != 200, (ex.get('status'), codigo, mensaje[:200]))
    chequea('token inválido: el token de prueba no aparece en los datos de ejecución', 'EAAtokeninvalido' not in json.dumps(ex))

    # 4. WF05 ya no usa variables de Instagram del entorno
    crudo = open(FLUJO).read()
    chequea('WF05 ya no usa ninguna variable INSTAGRAM_* del entorno', 'INSTAGRAM_' not in crudo, [x for x in ('INSTAGRAM_ACCESS_TOKEN', 'INSTAGRAM_APP_SECRET', 'INSTAGRAM_APP_ID', 'INSTAGRAM_USER_ID') if x in crudo])


try:
    principal()
finally:
    limpiar()
print('RESULTADO:', 'todo bien' if all(resultados) else f'{resultados.count(False)} fallo(s) de {len(resultados)}')
sys.exit(0 if all(resultados) else 1)
