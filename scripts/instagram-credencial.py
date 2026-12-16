#!/usr/bin/env python3
"""Crea o actualiza en n8n la credencial «Custom Auth» de Instagram (T-0046, diseño de la Fase 5 §3).

La credencial lleva la cabecera `Authorization: Bearer <token>` y el parámetro `appsecret_proof` (HMAC-SHA256 del token con la
clave secreta de la app de Meta). El token del usuario del sistema no expira, así que la firma tampoco: se calcula aquí y n8n
solo la envía. Así ningún Code node toca el token ni la clave secreta, y no pasan por los datos de ejecución.
Hay que volver a correr este script cada vez que cambie INSTAGRAM_ACCESS_TOKEN o INSTAGRAM_APP_SECRET.

Uso: python3 scripts/instagram-credencial.py dev|prod
  dev  → n8n local (127.0.0.1:5678), con N8N_DEV_API_KEY
  prod → n8n.letiende.co, con N8N_API_KEY (solo con autorización explícita)
El ID de la credencial queda en n8n-workflows/id-map.json (sección «credenciales»). Los secretos se leen de credentials.env,
nunca se pasan como argumento ni se imprimen.
"""
import hashlib, hmac, json, os, sys, urllib.error, urllib.request

DESTINOS = {
    'dev': ('http://127.0.0.1:5678', 'N8N_DEV_API_KEY'),
    'prod': ('https://n8n.letiende.co', 'N8N_API_KEY'),
}
NOMBRE = 'Instagram Meta SGCD'
MAPA = 'n8n-workflows/id-map.json'

if len(sys.argv) != 2 or sys.argv[1] not in DESTINOS:
    sys.exit(__doc__)
destino = sys.argv[1]

for linea in open('credentials.env'):
    linea = linea.strip()
    if linea and not linea.startswith('#') and '=' in linea:
        k, v = linea.split('=', 1)
        os.environ.setdefault(k, v.strip().strip('"\''))

base, var_clave = DESTINOS[destino]
token = os.environ.get('INSTAGRAM_ACCESS_TOKEN', '')
secreto = os.environ.get('INSTAGRAM_APP_SECRET', '')
api_key = os.environ.get(var_clave, '')
if not (token and secreto and api_key):
    sys.exit(f'Faltan INSTAGRAM_ACCESS_TOKEN, INSTAGRAM_APP_SECRET o {var_clave} en credentials.env')

prueba = hmac.new(secreto.encode(), token.encode(), hashlib.sha256).hexdigest()
datos = {
    'json': json.dumps({'headers': {'Authorization': f'Bearer {token}'}, 'qs': {'appsecret_proof': prueba}}),
    # Solo puede hablar con la API de Meta: si alguien la usa en otro nodo con otro destino, n8n lo rechaza
    'allowedHttpRequestDomains': 'domains',
    'allowedDomains': 'graph.facebook.com',
}


def api(metodo, ruta, cuerpo=None):
    req = urllib.request.Request(f'{base}/api/v1{ruta}', method=metodo, headers={'X-N8N-API-KEY': api_key, 'Content-Type': 'application/json'},
                                 data=json.dumps(cuerpo).encode() if cuerpo is not None else None)
    try:
        return json.loads(urllib.request.urlopen(req, timeout=30).read() or b'{}')
    except urllib.error.HTTPError as e:
        # El cuerpo del error de n8n puede repetir lo enviado: solo se muestra el código
        sys.exit(f'n8n respondió {e.code} en {metodo} {ruta}')


mapa = json.load(open(MAPA))
cred = mapa.setdefault('credenciales', {'dev': {}, 'prod': {}})
previo = cred.setdefault(destino, {}).get('instagram')
if previo:
    # Rotación del token: se actualiza la misma credencial, así los workflows conservan su referencia
    api('PATCH', f'/credentials/{previo}', {'name': NOMBRE, 'type': 'httpCustomAuth', 'data': datos})
    print(f'Credencial «{NOMBRE}» actualizada en {destino}: {previo}')
    sys.exit(0)
nueva = api('POST', '/credentials', {'name': NOMBRE, 'type': 'httpCustomAuth', 'data': datos})
cred[destino]['instagram'] = nueva['id']
json.dump(mapa, open(MAPA, 'w'), indent=2, ensure_ascii=False)
open(MAPA, 'a').write('\n')
print(f'Credencial «{NOMBRE}» creada en {destino}: {nueva["id"]}')
