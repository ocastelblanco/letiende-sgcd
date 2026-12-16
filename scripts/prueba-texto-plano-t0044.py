#!/usr/bin/env python3
"""Prueba de captions en texto plano (T-0044), de punta a punta por el router de dev.

Sube 3 imágenes sintéticas al chat de administración para obtener file_id reales y las manda al router como fotos del
administrador. Cada una pasa por Gemini (WF10 y WF11), WF12 y WF32. Comprueba que el caption guardado no trae `**` ni `__`,
que menciona «Le Tiende» y que la propuesta se envió. Siempre borra lo que crea. Llegan 3 propuestas de prueba al chat.
Los secretos se leen de credentials.env; nunca se pasan como argumento ni se imprimen.

Uso: python3 scripts/prueba-texto-plano-t0044.py [URL_DEL_ROUTER]
"""
import json, os, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

from limpiar_propuestas import borrar_propuestas

for linea in open('credentials.env'):
    linea = linea.strip()
    if linea and not linea.startswith('#') and '=' in linea:
        k, v = linea.split('=', 1)
        os.environ.setdefault(k, v.strip().strip('"\''))

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:5678/webhook/sgcd-telegram'
SECRETO = os.environ['TELEGRAM_WEBHOOK_SECRET']
ADMIN = int(os.environ['TELEGRAM_ADMIN_CHAT_ID'])
KEY = os.environ['SUPABASE_SERVICE_ROLE_KEY']
SB = os.environ['SUPABASE_URL'] + '/rest/v1/'
SB_H = {'apikey': KEY, 'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json', 'Prefer': 'return=representation'}
ETIQUETA = 'T0044 prueba'
CASOS = [
    ('golden-set/synthetic/images/libro-laberinto.png', 'Libros: El laberinto de las palabras, de Marta Quintero'),
    ('golden-set/synthetic/images/vinilo-noche.png', 'Vinilos: noche de escucha'),
    ('golden-set/synthetic/images/teatro-ultima-funcion.png', 'Teatro: última función'),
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


resultados = []
def chequea(nombre, ok, detalle=''):
    resultados.append(ok)
    print(('✓' if ok else '✗'), nombre, detalle)


base = int(time.time())
creados = []
try:
    for i, (imagen, nota) in enumerate(CASOS):
        etiqueta = f'{ETIQUETA} {i}'
        subida = subprocess.run(['curl', '-s', '-F', f'chat_id={ADMIN}', '-F', 'caption=Prueba T-0044 (imagen sintética, puedes ignorar)', '-F', f'photo=@{imagen}',
                                 f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendPhoto"], capture_output=True, text=True).stdout
        try:
            file_id = json.loads(subida)['result']['photo'][-1]['file_id']
        except (KeyError, ValueError):
            sys.exit('✗ no pude subir la imagen de prueba a Telegram')
        foto = {'update_id': base + i, 'message': {'message_id': base + i, 'chat': {'id': ADMIN}, 'caption': f'{etiqueta} {nota}', 'photo': [{'file_id': file_id}]}}
        chequea(f'{nota}: foto → 200', post(foto) == 200)
        item = None
        for _ in range(40):
            time.sleep(6)
            filas = sb('GET', f'content_items?select=id,status&notes=like.{urllib.parse.quote(etiqueta)}*')
            if filas:
                item = filas[0]['id']
                pasos = [(p['step'], p['status']) for p in sb('GET', f'pipeline_steps?select=step,status&content_item_id=eq.{item}')]
                if ('review_send', 'succeeded') in pasos or filas[0]['status'] == 'error':
                    break
        if not item:
            chequea(f'{nota}: se creó el content_item', False)
            continue
        creados.append(item)
        fila = sb('GET', f'content_items?select=status,caption_instagram&id=eq.{item}')[0]
        cap = fila['caption_instagram'] or ''
        chequea(f'{nota}: ready_for_review y propuesta enviada', fila['status'] == 'ready_for_review' and ('review_send', 'succeeded') in pasos, fila['status'])
        chequea(f'{nota}: caption sin ** ni __', '**' not in cap and '__' not in cap, repr(cap[:120]))
        chequea(f'{nota}: caption menciona «Le Tiende»', 'Le Tiende' in cap)
        time.sleep(3)  # pausa entre piezas por la cuota de Gemini
finally:
    print(f'propuestas borradas del grupo: {borrar_propuestas(creados, URL)}')
    for item in creados:
        sb('DELETE', f'error_log?content_item_id=eq.{item}')
        sb('DELETE', f'content_items?id=eq.{item}')
    print(f'datos de prueba borrados: {len(creados)} item(s)')
print('RESULTADO:', 'todo bien' if resultados and all(resultados) else 'HAY FALLAS')
