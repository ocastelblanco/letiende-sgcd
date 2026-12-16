#!/usr/bin/env python3
"""Prueba de la imagen recortada en la propuesta (T-0045), de punta a punta por el router de dev.

Arma con ImageMagick (`magick`) seis variantes del set sintético: JPG vertical (1:2), PNG horizontal (3:1), WebP cuadrada, PNG
cuadrada con transparencia, JPG en rango (4:5) y PNG grande en rango (5:4). Las sube como documento al chat de administración,
para que Telegram no las convierta, y las manda al router. Comprueba:
  - la pieza llega a ready_for_review con processed_urls.instagram (JPEG, relación entre 4:5 y 1,91:1, lado mayor ≤ 1.440 px);
  - la relación esperada en cada caso (recorte a 4:5 o 1,91:1, o sin recorte) y fondo blanco donde había transparencia;
  - regenerar no vuelve a subir la imagen (misma versión y un solo paso prepare_image);
  - descartar borra la imagen de Cloudinary y limpia processed_urls.
Siempre borra lo que crea, también en Cloudinary. Llegan propuestas de prueba al chat (se borran al final).
Los secretos se leen de credentials.env; nunca se pasan como argumento ni se imprimen.

Uso: python3 scripts/prueba-imagen-recortada-t0045.py [URL_DEL_ROUTER] [CARPETA_CLOUDINARY]
(sin argumentos: router de dev y carpeta sgcd-dev; en producción, la carpeta es sgcd)
"""
import base64, json, os, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request

from limpiar_propuestas import borrar_propuestas

for linea in open('credentials.env'):
    linea = linea.strip()
    if linea and not linea.startswith('#') and '=' in linea:
        k, v = linea.split('=', 1)
        os.environ.setdefault(k, v.strip().strip('"\''))

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:5678/webhook/sgcd-telegram'
CARPETA = sys.argv[2] if len(sys.argv) > 2 else 'sgcd-dev'
SECRETO = os.environ['TELEGRAM_WEBHOOK_SECRET']
ADMIN = int(os.environ['TELEGRAM_ADMIN_CHAT_ID'])
ACTOR = int(os.environ['TELEGRAM_ALLOWED_USER_IDS'].split(',')[0])
KEY = os.environ['SUPABASE_SERVICE_ROLE_KEY']
SB = os.environ['SUPABASE_URL'] + '/rest/v1/'
SB_H = {'apikey': KEY, 'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json', 'Prefer': 'return=representation'}
CLOUD = os.environ['CLOUDINARY_CLOUD_NAME']
CL_AUTH = 'Basic ' + base64.b64encode(f"{os.environ['CLOUDINARY_API_KEY']}:{os.environ['CLOUDINARY_API_SECRET']}".encode()).decode()
G = 'golden-set/synthetic/images'
ETIQUETA = 'T0045 prueba'
# (archivo, imagen base, argumentos de magick, nota, relación esperada en la salida, ¿transparente?)
CASOS = [
    ('vertical.jpg', 'libro-laberinto.png', ['-resize', '1000x2000', '-background', '#203040', '-gravity', 'center', '-extent', '1000x2000'], 'Libros: El laberinto de las palabras', 0.8, False),
    ('horizontal.png', 'vinilo-noche.png', ['-resize', '3000x1000', '-background', 'black', '-gravity', 'center', '-extent', '3000x1000'], 'Vinilos: noche de escucha', 1.91, False),
    ('cuadrada.webp', 'teatro-ultima-funcion.png', ['-resize', '1200x1200'], 'Teatro: última función', 1.0, False),
    ('transparente.png', 'libro-laberinto.png', ['-resize', '700x700', '-background', 'none', '-gravity', 'center', '-extent', '900x900'], 'Libros: El laberinto de las palabras', 1.0, True),
    ('enrango.jpg', 'vinilo-noche.png', ['-resize', '1080x1350', '-background', 'black', '-gravity', 'center', '-extent', '1080x1350'], 'Vinilos: noche de escucha', 0.8, False),
    ('enrango-grande.png', 'teatro-ultima-funcion.png', ['-resize', '2000x1600', '-background', 'black', '-gravity', 'center', '-extent', '2000x1600'], 'Teatro: última función', 1.25, False),
]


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


def cloudinary(metodo, ruta, datos=None):
    """Llama a la API de Cloudinary con Basic auth; devuelve (código, cuerpo)."""
    req = urllib.request.Request(f'https://api.cloudinary.com/v1_1/{CLOUD}/{ruta}', method=metodo, headers={'Authorization': CL_AUTH},
                                 data=urllib.parse.urlencode(datos).encode() if datos else None)
    try:
        r = urllib.request.urlopen(req, timeout=60)
        return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, {}


resultados = []
def chequea(nombre, ok, detalle=''):
    resultados.append(ok)
    print(('✓' if ok else '✗'), nombre, detalle)


def espera_paso(item, paso, intentos=40):
    for _ in range(intentos):
        time.sleep(6)
        pasos = [(p['step'], p['status']) for p in sb('GET', f'pipeline_steps?select=step,status&content_item_id=eq.{item}')]
        estado = sb('GET', f'content_items?select=status&id=eq.{item}')[0]['status']
        if pasos.count((paso, 'succeeded')) >= 1 and estado in ('ready_for_review',) or estado == 'error':
            return pasos
    return pasos


base = int(time.time())
creados = []
public_ids = []
tmp = tempfile.mkdtemp(prefix='t0045-')
try:
    for i, (nombre, fuente, args, nota, esperada, transparente) in enumerate(CASOS):
        ruta = os.path.join(tmp, nombre)
        subprocess.run(['magick', os.path.join(G, fuente), *args, ruta], check=True)
        etiqueta = f'{ETIQUETA} {i}'
        # Telegram convierte un .webp enviado como documento en sticker (y el router no acepta stickers): se sube con nombre .png
        # para que WF30 lo acepte, y el update sintético declara image/webp. WF13 reconoce el tipo por los bytes, no por el nombre
        mime = {'jpg': 'image/jpeg', 'png': 'image/png', 'webp': 'image/webp'}[nombre.rsplit('.', 1)[1]]
        adjunto = f"document=@{ruta};filename={nombre.rsplit('.', 1)[0]}.png;type=application/octet-stream" if mime == 'image/webp' else f'document=@{ruta}'
        subida = subprocess.run(['curl', '-s', '-F', f'chat_id={ADMIN}', '-F', 'caption=Prueba T-0045 (imagen sintética, puedes ignorar)', '-F', adjunto,
                                 f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendDocument"], capture_output=True, text=True).stdout
        try:
            doc = json.loads(subida)['result']['document']
        except (KeyError, ValueError):
            sys.exit('✗ no pude subir la imagen de prueba a Telegram')
        msg = {'message_id': base + i, 'chat': {'id': ADMIN}, 'caption': f'{etiqueta} {nota}', 'document': {'file_id': doc['file_id'], 'mime_type': mime}}
        chequea(f'{nombre}: documento → 200', post({'update_id': base + i, 'message': msg}) == 200)
        item = None
        for _ in range(10):
            time.sleep(3)
            filas = sb('GET', f'content_items?select=id&notes=like.{urllib.parse.quote(etiqueta)}*')
            if filas:
                item = filas[0]['id']; break
        if not item:
            chequea(f'{nombre}: se creó el content_item', False); continue
        creados.append(item)
        pasos = espera_paso(item, 'review_send')
        fila = sb('GET', f'content_items?select=status,processed_urls&id=eq.{item}')[0]
        img = (fila.get('processed_urls') or {}).get('instagram') or {}
        if img.get('public_id'): public_ids.append(img['public_id'])
        chequea(f'{nombre}: ready_for_review con propuesta', fila['status'] == 'ready_for_review' and ('review_send', 'succeeded') in pasos, f"{fila['status']} {pasos}")
        chequea(f'{nombre}: paso prepare_image', ('prepare_image', 'succeeded') in pasos)
        w, h = img.get('width') or 0, img.get('height') or 1
        chequea(f'{nombre}: {w}×{h}, relación {w / h:.3f} (esperada {esperada})', abs(w / h - esperada) < 0.01 and max(w, h) <= 1440 and min(w, h) >= 320)
        chequea(f'{nombre}: public_id en la carpeta esperada', img.get('public_id') == f'{CARPETA}/{item}', str(img.get('public_id')))
        # La URL pública sirve un JPEG del tamaño registrado
        bajada = os.path.join(tmp, f'out-{i}.jpg')
        subprocess.run(['curl', '-s', '-o', bajada, img.get('url', 'https://invalid.invalid')])
        ident = subprocess.run(['magick', 'identify', '-format', '%m %w %h', bajada], capture_output=True, text=True).stdout.split()
        chequea(f'{nombre}: la URL sirve un JPEG de {w}×{h}', ident == ['JPEG', str(w), str(h)], str(ident))
        if transparente:
            esquina = subprocess.run(['magick', bajada, '-format', '%[pixel:p{3,3}]', 'info:'], capture_output=True, text=True).stdout
            chequea(f'{nombre}: lo transparente quedó blanco', esquina in ('srgb(255,255,255)', 'white', 'gray(255)'), esquina)
        time.sleep(3)  # pausa entre piezas por la cuota de Gemini

    # Regenerar no vuelve a subir la imagen
    if creados:
        item = creados[0]
        antes = sb('GET', f'content_items?select=processed_urls&id=eq.{item}')[0]['processed_urls']['instagram']
        boton = {'update_id': base + 100, 'callback_query': {'id': 'prueba', 'from': {'id': ACTOR, 'first_name': 'Prueba'}, 'data': f'regenerate_{item}', 'message': {'message_id': base + 100, 'chat': {'id': ADMIN}}}}
        chequea('regenerar → 200', post(boton) == 200)
        for _ in range(40):
            time.sleep(6)
            pasos = [(p['step'], p['status']) for p in sb('GET', f'pipeline_steps?select=step,status&content_item_id=eq.{item}')]
            if pasos.count(('review_send', 'succeeded')) >= 2: break
        despues = sb('GET', f'content_items?select=processed_urls&id=eq.{item}')[0]['processed_urls']['instagram']
        chequea('regenerar reenvía la propuesta', pasos.count(('review_send', 'succeeded')) >= 2, str(pasos))
        chequea('regenerar no vuelve a subir la imagen', despues.get('version') == antes.get('version') and pasos.count(('prepare_image', 'succeeded')) == 1, str(pasos))

    # Descartar borra la imagen de Cloudinary
    for j, item in enumerate(creados):
        fila = sb('GET', f'content_items?select=processed_urls&id=eq.{item}')[0]
        pid = ((fila.get('processed_urls') or {}).get('instagram') or {}).get('public_id')
        boton = {'update_id': base + 200 + j, 'callback_query': {'id': 'prueba', 'from': {'id': ACTOR, 'first_name': 'Prueba'}, 'data': f'discard_{item}', 'message': {'message_id': base + 200 + j, 'chat': {'id': ADMIN}}}}
        post(boton); time.sleep(6)
        fila = sb('GET', f'content_items?select=status,processed_urls&id=eq.{item}')[0]
        codigo, _ = cloudinary('GET', f'resources/image/upload/{pid}') if pid else (None, None)
        chequea(f'descartar pieza {j}: discarded, sin imagen en Cloudinary y processed_urls vacío', fila['status'] == 'discarded' and codigo == 404 and fila['processed_urls'] is None, f"{fila['status']} {codigo} {fila['processed_urls']}")
finally:
    print(f'propuestas borradas del grupo: {borrar_propuestas(creados, URL)}')
    for pid in public_ids:
        cloudinary('POST', 'image/destroy', {'public_id': pid, 'invalidate': 'true'})
    for item in creados:
        sb('DELETE', f'error_log?content_item_id=eq.{item}')
        sb('DELETE', f'content_items?id=eq.{item}')
    print(f'datos de prueba borrados: {len(creados)} item(s) y sus imágenes de Cloudinary')
print('RESULTADO:', 'todo bien' if resultados and all(resultados) else 'HAY FALLAS')
