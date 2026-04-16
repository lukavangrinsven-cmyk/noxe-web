#!/usr/bin/env python3
import csv
import json
import os
import smtplib
from email.mime.text import MIMEText
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

import anthropic

PORT      = int(os.environ.get('PORT', 3000))
FILE      = os.path.join(os.path.dirname(__file__), 'opiniones.csv')
VISITORS  = os.path.join(os.path.dirname(__file__), 'visitors.json')
STATIC    = os.path.dirname(__file__)

HEADERS_CSV = ['Nombre', 'Opinión', 'Fecha']

SYSTEM_PROMPT = """Eres el asistente virtual de la web personal de Luka.
Luka es un creativo con interés en el diseño, la tecnología y las ideas que merecen ser contadas.
Esta web tiene tres secciones: inicio (portfolio), sobre mí y reseñas.
Sé amable, conciso y útil. Responde siempre en el idioma del usuario.
Si te preguntan algo que no sabes sobre Luka, invita al usuario a dejar una reseña o contactar directamente."""

def get_claude_client():
    api_key = os.environ.get('ANTHROPIC_API_KEY')
    if not api_key:
        raise ValueError('ANTHROPIC_API_KEY no está configurada.')
    return anthropic.Anthropic(api_key=api_key)

def ensure_csv():
    if not os.path.exists(FILE):
        with open(FILE, 'w', newline='', encoding='utf-8-sig') as f:
            csv.writer(f).writerow(HEADERS_CSV)

def read_comments():
    ensure_csv()
    with open(FILE, newline='', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def append_comment(nombre, opinion):
    ensure_csv()
    fecha = datetime.now().strftime('%d/%m/%Y %H:%M')
    with open(FILE, 'a', newline='', encoding='utf-8-sig') as f:
        csv.writer(f).writerow([nombre, opinion, fecha])

def get_visitors():
    if not os.path.exists(VISITORS):
        return 0
    with open(VISITORS, 'r') as f:
        return json.load(f).get('count', 0)

def increment_visitors():
    count = get_visitors() + 1
    with open(VISITORS, 'w') as f:
        json.dump({'count': count}, f)
    return count

def serve_file(path):
    full = os.path.join(STATIC, path.lstrip('/'))
    if os.path.isdir(full):
        full = os.path.join(full, 'index.html')
    if not os.path.exists(full):
        return None, None
    ext = os.path.splitext(full)[1]
    types = {'.html': 'text/html', '.css': 'text/css',
             '.js': 'application/javascript', '.ico': 'image/x-icon'}
    return full, types.get(ext, 'application/octet-stream')

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(fmt % args)

    def send_json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Content-Length', len(body))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == '/api/comentarios':
            self.send_json(200, read_comments())
            return
        if parsed.path == '/api/visitors':
            self.send_json(200, {'count': get_visitors()})
            return
        full, ctype = serve_file(parsed.path)
        if full is None:
            self.send_response(404); self.end_headers(); return
        with open(full, 'rb') as f:
            body = f.read()
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', len(body))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = urlparse(self.path).path

        if path == '/api/visitors':
            count = increment_visitors()
            self.send_json(200, {'count': count})
            return

        length = int(self.headers.get('Content-Length', 0))
        try:
            data = json.loads(self.rfile.read(length))
        except Exception:
            self.send_json(400, {'error': 'JSON inválido'}); return

        if path == '/api/comentarios':
            nombre  = data.get('nombre', '').strip()
            opinion = data.get('opinion', '').strip()
            if not nombre or not opinion:
                self.send_json(400, {'error': 'Nombre y opinión son obligatorios.'}); return
            append_comment(nombre, opinion)
            self.send_json(200, {'ok': True})

        elif path == '/api/contact':
            nombre  = data.get('nombre', '').strip()
            email   = data.get('email', '').strip()
            mensaje = data.get('mensaje', '').strip()
            if not nombre or not email or not mensaje:
                self.send_json(400, {'error': 'Todos los campos son obligatorios.'}); return
            gmail_user = os.environ.get('GMAIL_USER')
            gmail_pass = os.environ.get('GMAIL_APP_PASSWORD')
            if not gmail_user or not gmail_pass:
                self.send_json(500, {'error': 'Servidor de correo no configurado.'}); return
            try:
                body = f"Nombre: {nombre}\nEmail: {email}\n\n{mensaje}"
                msg = MIMEText(body, 'plain', 'utf-8')
                msg['Subject'] = f'Contacto web de {nombre}'
                msg['From']    = gmail_user
                msg['To']      = 'lukavangrinsven@gmail.com'
                with smtplib.SMTP_SSL('smtp.gmail.com', 465) as s:
                    s.login(gmail_user, gmail_pass)
                    s.send_message(msg)
                self.send_json(200, {'ok': True})
            except Exception as e:
                self.send_json(500, {'error': f'Error al enviar: {str(e)}'})

        elif path == '/api/chat':
            messages = data.get('messages', [])
            if not messages:
                self.send_json(400, {'error': 'Sin mensajes'}); return
            try:
                client = get_claude_client()
                response = client.messages.create(
                    model='claude-opus-4-6',
                    max_tokens=1024,
                    system=SYSTEM_PROMPT,
                    messages=messages
                )
                reply = response.content[0].text
                self.send_json(200, {'reply': reply})
            except ValueError as e:
                self.send_json(500, {'error': str(e)})
            except Exception as e:
                self.send_json(500, {'error': f'Error de API: {str(e)}'})

        else:
            self.send_response(404); self.end_headers()

if __name__ == '__main__':
    ensure_csv()
    if not os.environ.get('ANTHROPIC_API_KEY'):
        print('⚠️  ANTHROPIC_API_KEY no configurada — el chatbot no funcionará.')
        print('   Ejecuta: export ANTHROPIC_API_KEY=tu_clave')
    print(f'Servidor en http://localhost:{PORT}  —  Ctrl+C para parar')
    HTTPServer(('', PORT), Handler).serve_forever()
