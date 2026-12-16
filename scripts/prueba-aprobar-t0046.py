#!/usr/bin/env python3
"""Prueba de punta a punta de «Aprobar → WF40» (T-0046) por el router, SIN publicar en Instagram.

Sube una foto sintética al bot, espera la propuesta (WF30 → WF20 → WF32), toca ✅ Aprobar y comprueba que WF31 llama a WF40:
  - en modo de prueba (dry_run; el valor por omisión) Meta acepta la imagen y el caption, pero no se publica: la pieza sigue
    aprobada, sin instagram_post_id y con un solo paso publish_instagram «skipped» (dry_run);
  - un segundo toque a Aprobar no hace nada (la acción queda «ignored») ni abre otro paso;
  - descartar la pieza aprobada borra su imagen de Cloudinary.
Si el n8n de destino está en modo «live» (SGCD_INSTAGRAM_PUBLISH_MODE=live), la prueba NO corre: publicaría de verdad.
Siempre borra lo que crea. Los secretos se leen de credentials.env; nunca se pasan como argumento ni se imprimen.

Uso: python3 scripts/prueba-aprobar-t0046.py [URL_DEL_ROUTER]     (solo dev: la carpeta de Cloudinary es sgcd-dev)
"""
import base64, json, os, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request

from limpiar_propuestas import borrar_propuestas

for linea in open('credentials.env'):
    linea = linea.strip()
    if linea and not linea.startswith('#') and '=' in linea:
        k, v = linea.split('=', 1)
        os.environ.setdefault(k, v.strip().strip('"\''))

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:5678/webhook/sgcd-telegram'
if '127.0.0.1' not in URL and 'localhost' not in URL:
    sys.exit('Esta prueba solo corre contra el n8n de dev: en producción crearía contenedores reales en Meta.')
SECRETO = os.environ['TELEGRAM_WEBHOOK_SECRET']
ADMIN = int(os.environ['TELEGRAM_ADMIN_CHAT_ID'])
ACTOR = int(os.environ['TELEGRAM_ALLOWED_USER_IDS'].split(',')[0])
KEY = os.environ['SUPABASE_SERVICE_ROLE_KEY']
SB = os.environ['SUPABASE_URL'] + '/rest/v1/'
SB_H = {'apikey': KEY, 'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json', 'Prefer': 'return=representation'}
CLOUD = os.environ['CLOUDINARY_CLOUD_NAME']
CL_AUTH = 'Basic ' + base64.b64encode(f"{os.environ['CLOUDINARY_API_KEY']}:{os.environ['CLOUDINARY_API_SECRET']}".encode()).decode()
CARPETA = 'sgcd-dev'
ETIQUETA = 'T0046 prueba'

# Si el n8n de dev estuviera en «live», esta prueba publicaría de verdad: se comprueba antes de enviar nada
modo = subprocess.run(['docker', 'exec', 'sgcd-dev-n8n-1', 'sh', '-c', 'echo "${SGCD_INSTAGRAM_PUBLISH_MODE:-dry_run}"'], capture_output=True, text=True).stdout.strip()
if modo != 'dry_run':
    sys.exit(f'El n8n de dev está en modo «{modo}»: la prueba no corre para no publicar.')


def sb(metodo, ruta, cuerpo=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    crudo = urllib.request.urlopen(urllib.request.Request(SB + ruta, data=datos, headers=SB_H, method=metodo), timeout=60).read()
    return json.loads(crudo) if crudo else None


def post(cuerpo):
    req = urllib.request.Request(URL, data=json.dumps(cuerpo).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'x-telegram-bot-api-secret-token': SECRETO})
    try:
        return urllib.request.urlopen(req, timeout=60).status
    except urllib.error.HTTPError as e:
        return e.code


def cloudinary_existe(public_id):
    req = urllib.request.Request(f'https://api.cloudinary.com/v1_1/{CLOUD}/resources/image/upload/{urllib.parse.quote(public_id, safe="/")}', headers={'Authorization': CL_AUTH})
    try:
        return urllib.request.urlopen(req, timeout=60).status == 200
    except urllib.error.HTTPError as e:
        return e.code != 404


resultados = []


def chequea(nombre, ok, detalle=''):
    resultados.append(bool(ok))
    print(('✓' if ok else '✗'), nombre, detalle)


def espera(cond, intentos=40, pausa=4):
    for _ in range(intentos):
        time.sleep(pausa)
        r = cond()
        if r:
            return r
    return None


def estado(item):
    return sb('GET', f'content_items?select=status,instagram_post_id,processed_urls&id=eq.{item}')[0]


def pasos(item, paso):
    return sb('GET', f'pipeline_steps?select=status,error_type&content_item_id=eq.{item}&step=eq.{paso}')


def boton(item, accion, n):
    return post({'update_id': n, 'callback_query': {'id': f'prueba{n}', 'from': {'id': ACTOR, 'first_name': 'Prueba'}, 'data': f'{accion}_{item}',
                                                    'message': {'message_id': n, 'chat': {'id': ADMIN}}}})


base = int(time.time())
item = None
tmp = tempfile.mkdtemp(prefix='t0046-')
public_id = None
try:
    ruta = os.path.join(tmp, 'libro.jpg')
    subprocess.run(['magick', 'golden-set/synthetic/images/libro-laberinto.png', '-resize', '1000x1250!', ruta], check=True)
    subida = subprocess.run(['curl', '-s', '-F', f'chat_id={ADMIN}', '-F', 'caption=Prueba T-0046 (imagen sintética, puedes ignorar)', '-F', f'document=@{ruta}',
                             f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendDocument"], capture_output=True, text=True).stdout
    try:
        doc = json.loads(subida)['result']['document']
    except (KeyError, ValueError):
        sys.exit('✗ no pude subir la imagen de prueba a Telegram')
    msg = {'message_id': base, 'chat': {'id': ADMIN}, 'caption': f'{ETIQUETA} Libros: El laberinto de las palabras', 'document': {'file_id': doc['file_id'], 'mime_type': 'image/jpeg'}}
    chequea('foto → 200', post({'update_id': base, 'message': msg}) == 200)
    filas = espera(lambda: sb('GET', f'content_items?select=id&notes=like.{urllib.parse.quote(ETIQUETA)}*'), intentos=10, pausa=3)
    item = filas[0]['id'] if filas else None
    chequea('se creó la pieza', item)
    if item:
        listo = espera(lambda: estado(item)['status'] in ('ready_for_review', 'error') and ('succeeded' in [p['status'] for p in pasos(item, 'review_send')] or estado(item)['status'] == 'error'))
        chequea('la propuesta llegó (ready_for_review)', estado(item)['status'] == 'ready_for_review', estado(item)['status'])
        public_id = ((estado(item).get('processed_urls') or {}).get('instagram') or {}).get('public_id')
        chequea('la imagen recortada está en Cloudinary', public_id == f'{CARPETA}/{item}' and cloudinary_existe(public_id), public_id)

        # Aprobar: WF31 aprueba y llama a WF40, que en modo de prueba se detiene antes de publicar
        chequea('✅ Aprobar → 200', boton(item, 'approve', base + 1) == 200)
        paso = espera(lambda: [p for p in pasos(item, 'publish_instagram') if p['status'] != 'started'], intentos=40, pausa=4)
        e = estado(item)
        chequea('WF40 dejó su paso en modo de prueba (omitido, dry_run)', paso and paso[0]['status'] == 'skipped' and paso[0]['error_type'] == 'dry_run', paso)
        chequea('la pieza sigue aprobada y sin instagram_post_id', e['status'] == 'approved' and e['instagram_post_id'] is None, e['status'])
        acc = sb('GET', f'review_actions?select=action,outcome&content_item_id=eq.{item}&order=id')
        chequea('la aprobación quedó en review_actions', ('approve', 'applied') in [(a['action'], a['outcome']) for a in acc], acc)

        # Segundo toque: no hace nada ni abre otro paso
        chequea('✅ Aprobar otra vez → 200', boton(item, 'approve', base + 2) == 200)
        time.sleep(15)
        acc = sb('GET', f'review_actions?select=action,outcome&content_item_id=eq.{item}&order=id')
        chequea('el segundo toque queda ignorado', [(a['action'], a['outcome']) for a in acc].count(('approve', 'ignored')) == 1, acc)
        chequea('sigue habiendo un solo paso publish_instagram', len(pasos(item, 'publish_instagram')) == 1, pasos(item, 'publish_instagram'))

        # Descartar la pieza aprobada borra la imagen de Cloudinary
        chequea('❌ Descartar → 200', boton(item, 'discard', base + 3) == 200)
        espera(lambda: estado(item)['status'] == 'discarded', intentos=10, pausa=3)
        chequea('descartar deja la pieza en discarded y borra la imagen', estado(item)['status'] == 'discarded' and not cloudinary_existe(public_id), estado(item)['status'])
finally:
    if item:
        n = borrar_propuestas([item], URL)
        print(f'propuestas borradas del grupo: {n}')
        try:
            urllib.request.urlopen(urllib.request.Request(f'https://api.cloudinary.com/v1_1/{CLOUD}/image/destroy', method='POST',
                                   data=f'public_id={urllib.parse.quote(CARPETA + "/" + item, safe="")}&invalidate=true'.encode(),
                                   headers={'Authorization': CL_AUTH, 'Content-Type': 'application/x-www-form-urlencoded'}), timeout=60).read()
        except Exception:
            pass
        for tabla, col in (('error_log', 'content_item_id'), ('review_actions', 'content_item_id')):
            try:
                urllib.request.urlopen(urllib.request.Request(SB + f'{tabla}?{col}=eq.{item}', method='DELETE', headers={**SB_H, 'Prefer': 'return=minimal'}), timeout=60).read()
            except Exception:
                pass
        try:
            urllib.request.urlopen(urllib.request.Request(SB + f'content_items?id=eq.{item}', method='DELETE', headers={**SB_H, 'Prefer': 'return=minimal'}), timeout=60).read()
        except Exception:
            pass
        print('datos de prueba borrados')
print('RESULTADO:', 'todo bien' if all(resultados) else f'{resultados.count(False)} fallo(s)')
sys.exit(0 if all(resultados) else 1)
