#!/usr/bin/env python3
"""Reconstruye la instancia de desarrollo de n8n cuando está vacía (por ejemplo, tras «Clean Data» en Docker Desktop).

Hace, en orden:
  1. crea la cuenta owner (dev@letiende.local, contraseña N8N_DEV_OWNER_PASSWORD) si la instancia aún no tiene una;
  2. crea una API key nueva y la guarda en credentials.env (N8N_DEV_API_KEY) sin imprimirla;
  3. importa los workflows de n8n-workflows/ en orden de dependencia (n8n asigna IDs nuevos);
  4. reescribe los IDs de dev en n8n-workflows/*.json y en id-map.json para que apunten a los nuevos;
  5. los activa, salvo los crons 21 y 22: dev comparte Supabase y Telegram con producción y los crons actuarían sobre piezas reales.

Los workflows de este proyecto usan $env, salvo WF40, que usa la credencial «Instagram Meta SGCD». Tras reconstruir dev hay que correr
`python3 scripts/instagram-credencial.py dev` y poner el ID nuevo de esa credencial en WF40 y en `id-map.json` (las credenciales no se importan con los workflows).
Los secretos se leen de credentials.env; nunca se pasan como argumento ni se imprimen.

Uso: python3 scripts/bootstrap-dev.py
"""
import http.cookiejar, json, os, pathlib, re, sys, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
for linea in open('credentials.env'):
    linea = linea.strip()
    if linea and not linea.startswith('#') and '=' in linea:
        k, v = linea.split('=', 1)
        os.environ.setdefault(k, v.strip().strip('"\''))

HOST = 'http://127.0.0.1:5678'
EMAIL = 'dev@letiende.local'
PASSWORD = os.environ['N8N_DEV_OWNER_PASSWORD']
# Subworkflows primero: cada uno debe existir antes de que otro lo referencie
ORDEN = ['10-extraer-visual', '11-redactar-captions', '12-validar-captions', '13-preparar-imagen', '40-publicar-instagram', '41-reintentar-publicaciones', '42-comprobar-acceso-instagram',
         '32-enviar-revision', '20-procesar-pieza', '30-recibir-pieza', '31-atender-revision', '21-reintentar-pendientes', '22-revisar-plazos',
         '00-router-telegram']
NO_ACTIVAR = {'21-reintentar-pendientes', '22-revisar-plazos', '41-reintentar-publicaciones', '42-comprobar-acceso-instagram'}

jar = http.cookiejar.CookieJar()
abre = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def llamar(metodo, ruta, cuerpo=None, clave=None):
    cab = {'Content-Type': 'application/json'}
    if clave:
        cab['X-N8N-API-KEY'] = clave
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    try:
        crudo = abre.open(urllib.request.Request(HOST + ruta, data=datos, headers=cab, method=metodo), timeout=60).read()
    except urllib.error.HTTPError as e:
        sys.exit(f'✗ {metodo} {ruta} → {e.code}: {e.read().decode()[:300]}')
    return json.loads(crudo) if crudo else None


# 1. Owner
ajustes = llamar('GET', '/rest/settings')['data']
if ajustes.get('userManagement', {}).get('showSetupOnFirstLoad'):
    llamar('POST', '/rest/owner/setup', {'email': EMAIL, 'firstName': 'Dev', 'lastName': 'Le Tiende', 'password': PASSWORD})
    print('✓ owner creado')
else:
    print('· la instancia ya tiene owner')
llamar('POST', '/rest/login', {'emailOrLdapLoginId': EMAIL, 'password': PASSWORD})

# 2. API key
scopes = llamar('GET', '/rest/api-keys/scopes')['data']
clave = llamar('POST', '/rest/api-keys', {'label': 'dev', 'scopes': scopes, 'expiresAt': None})['data']['rawApiKey']
env = open('credentials.env').read()
if re.search(r'^N8N_DEV_API_KEY=.*$', env, re.M):
    env = re.sub(r'^N8N_DEV_API_KEY=.*$', lambda _: f'N8N_DEV_API_KEY={clave}', env, flags=re.M)
else:
    env += f'\nN8N_DEV_API_KEY={clave}\n'
open('credentials.env', 'w').write(env)
print(f'✓ API key nueva guardada en credentials.env ({len(scopes)} scopes)')

# 3. Importar en orden, sustituyendo los IDs viejos por los que n8n va asignando
mapa = json.load(open('n8n-workflows/id-map.json'))
viejos = dict(mapa['dev'])
nuevos = {}
for nombre in ORDEN:
    texto = open(f'n8n-workflows/{nombre}.json').read()
    for arch, nuevo in nuevos.items():
        texto = texto.replace(viejos[arch], nuevo)
    wf = json.loads(texto)
    creado = llamar('POST', '/api/v1/workflows', {k: wf[k] for k in ('name', 'nodes', 'connections', 'settings')}, clave)
    nuevos[nombre] = creado['id']
    print(f'✓ importado {nombre} → {creado["id"]}')

# 4. Reescribir los IDs en el repositorio (los scripts de prueba despliegan estos JSON)
for nombre in ORDEN:
    ruta = pathlib.Path(f'n8n-workflows/{nombre}.json')
    texto = ruta.read_text()
    for arch, nuevo in nuevos.items():
        texto = texto.replace(viejos[arch], nuevo)
    ruta.write_text(texto)
mapa['dev'].update(nuevos)
pathlib.Path('n8n-workflows/id-map.json').write_text(json.dumps(mapa, ensure_ascii=False, indent=2) + '\n')
print('✓ IDs de dev actualizados en n8n-workflows/')

# 5. Activar (el router último: es el que recibe tráfico)
for nombre in ORDEN:
    if nombre in NO_ACTIVAR:
        print(f'· {nombre} queda inactivo (cron: dev comparte datos con producción)')
        continue
    llamar('POST', f'/api/v1/workflows/{nuevos[nombre]}/activate', None, clave)
    print(f'✓ activado {nombre}')
print('Listo. Verifica con: curl -s -H "X-N8N-API-KEY: $N8N_DEV_API_KEY" http://127.0.0.1:5678/api/v1/workflows')
