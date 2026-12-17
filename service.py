"""WSGI service for the fixed public ClauseWake demo packet."""
from email.policy import default as email_policy
from email.parser import BytesParser
from functools import lru_cache
from hmac import compare_digest
import json
import os
from pathlib import Path
import time
from urllib.error import URLError

from clausewake import call_savant, read_packet, verify
from ingest import IngestError, Jobs

ROOT = Path(__file__).resolve().parent
DOCUMENTS = {'D1': 'addendum.pdf', 'D2': 'tabulation.pdf'}
QUESTION = (
    'What opening date did Addendum I announce and what bid-bond terms did it revise? '
    'Do not treat the later tabulation as a schedule amendment or assert that the '
    'addendum date was final. The original solicitation is not supplied.'
)


@lru_cache(maxsize=1)
def packet():
    return read_packet([ROOT / 'sources' / filename for filename in DOCUMENTS.values()])


CORS = [('Access-Control-Allow-Origin', '*'), ('Access-Control-Allow-Methods', 'GET, POST, OPTIONS'),
        ('Access-Control-Allow-Headers', 'Content-Type'), ('Access-Control-Max-Age', '86400')]


def json_response(start_response, status, payload, headers=()):
    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    start_response(status, [
        ('Content-Type', 'application/json; charset=utf-8'),
        ('Content-Length', str(len(body))),
        ('Cache-Control', 'no-store'),
        *CORS,
        *headers,
    ])
    return [body]


def client_ip(environ):
    """Visitor address behind Cloudflare, Hugging Face or another reverse proxy."""
    forwarded = environ.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip()
    return environ.get('HTTP_CF_CONNECTING_IP') or forwarded or environ.get('REMOTE_ADDR', '')


def report(mode, result):
    return {'mode': mode, 'documents': DOCUMENTS, 'changes': result['changes']}


JOBS = Jobs()
LAST_SUBMIT = {}
SUBMIT_COOLDOWN_SECONDS = 30


def parse_uploads(environ):
    ctype = environ.get('CONTENT_TYPE', '')
    length = int(environ.get('CONTENT_LENGTH') or 0)
    if not ctype.startswith('multipart/form-data'):
        raise IngestError('Upload PDFs as multipart/form-data')
    if not 0 < length <= 160 * 1024 * 1024:
        raise IngestError('Upload must be between 1 byte and 150 MB')
    body = environ['wsgi.input'].read(length)
    message = BytesParser(policy=email_policy).parsebytes(
        b'Content-Type: ' + ctype.encode('latin-1') + b'\r\n\r\n' + body)
    files = [(part.get_filename() or f'upload-{i}.pdf', part.get_payload(decode=True) or b'')
             for i, part in enumerate(message.iter_parts(), 1) if part.get_filename()]
    return files


def analyze_routes(environ, start_response, path):
    if path == '/analyze-files':
        if not os.environ.get('SUBQ_API_KEY', '').strip():
            return json_response(start_response, '503 Service Unavailable', {'error': 'Live analysis is not configured'})
        client = client_ip(environ)
        now = time.monotonic()
        if now - LAST_SUBMIT.get(client, -1e9) < SUBMIT_COOLDOWN_SECONDS:
            return json_response(start_response, '429 Too Many Requests', {'error': 'Please wait 30 seconds between analyses'})
        try:
            job_id = JOBS.submit_files(parse_uploads(environ))
        except (IngestError, ValueError) as error:
            return json_response(start_response, '400 Bad Request', {'error': str(error)})
        LAST_SUBMIT[client] = now
        return json_response(start_response, '202 Accepted', {'job': job_id})
    if path == '/analyze':
        if not os.environ.get('SUBQ_API_KEY', '').strip():
            return json_response(start_response, '503 Service Unavailable', {'error': 'Live analysis is not configured'})
        client = client_ip(environ)
        now = time.monotonic()
        if now - LAST_SUBMIT.get(client, -1e9) < SUBMIT_COOLDOWN_SECONDS:
            return json_response(start_response, '429 Too Many Requests', {'error': 'Please wait 30 seconds between analyses'})
        try:
            length = int(environ.get('CONTENT_LENGTH') or 0)
            if not 0 < length <= 10_000:
                raise IngestError('Request body must be a small JSON object')
            body = json.loads(environ['wsgi.input'].read(length))
            urls = body.get('urls') if isinstance(body, dict) else None
            if not isinstance(urls, list) or not all(isinstance(u, str) for u in urls):
                raise IngestError('Send {"urls": ["https://...pdf", ...]}')
            job_id = JOBS.submit(urls)
        except (IngestError, json.JSONDecodeError, ValueError) as error:
            return json_response(start_response, '400 Bad Request', {'error': str(error)})
        LAST_SUBMIT[client] = now
        return json_response(start_response, '202 Accepted', {'job': job_id})
    job = JOBS.get(path.removeprefix('/jobs/'))
    if job is None:
        return json_response(start_response, '404 Not Found', {'error': 'not_found'})
    return json_response(start_response, '200 OK', job)


def app(environ, start_response):
    path = environ['PATH_INFO']
    if path in ('/analyze', '/analyze-files') or path.startswith('/jobs/'):
        if environ['REQUEST_METHOD'] == 'OPTIONS':
            start_response('204 No Content', [*CORS, ('Content-Length', '0')])
            return [b'']
        method = 'GET' if path.startswith('/jobs/') else 'POST'
        if environ['REQUEST_METHOD'] != method:
            return json_response(start_response, '405 Method Not Allowed', {'error': 'wrong_method'}, [('Allow', method)])
        return analyze_routes(environ, start_response, path)
    method = {'/': 'GET', '/healthz': 'GET', '/demo': 'GET', '/preview': 'GET', '/live': 'POST'}.get(path)
    if method is None:
        return json_response(start_response, '404 Not Found', {'error': 'not_found'})
    if environ['REQUEST_METHOD'] != method:
        return json_response(start_response, '405 Method Not Allowed', {'error': 'wrong_method'}, [('Allow', method)])
    if path == '/healthz':
        return json_response(start_response, '200 OK', {'status': 'ok'})
    if path in ('/', '/preview'):
        page = (ROOT / ('showcase.html' if path == '/' else 'clausewake-demo.html')).read_bytes()
        start_response('200 OK', [('Content-Type', 'text/html; charset=utf-8'),
                                  ('Content-Length', str(len(page)))])
        return [page]
    if path == '/demo':
        fixture = json.loads((ROOT / 'demo-replay.json').read_text(encoding='utf-8'))
        checked = verify(fixture, packet())
        return json_response(start_response, '200 OK', report('offline_fixture', checked))

    access_token = os.environ.get('CLAUSEWAKE_LIVE_TOKEN', '').strip()
    if not access_token or not os.environ.get('SUBQ_API_KEY', '').strip():
        return json_response(start_response, '503 Service Unavailable', {'error': 'live_unavailable'})
    given = environ.get('HTTP_AUTHORIZATION', '').encode('utf-8')
    if not compare_digest(given, f'Bearer {access_token}'.encode('utf-8')):
        return json_response(start_response, '401 Unauthorized', {'error': 'unauthorized'}, [('WWW-Authenticate', 'Bearer')])
    if environ.get('CONTENT_LENGTH') not in ('', '0', None):
        return json_response(start_response, '400 Bad Request', {'error': 'request_body_not_supported'})
    try:
        pages = packet()
        checked = verify(call_savant(pages, QUESTION), pages)
    except (URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError):
        return json_response(start_response, '502 Bad Gateway', {'error': 'savant_or_citation_error'})
    if not checked['changes']:
        return json_response(start_response, '502 Bad Gateway', {'error': 'no_cited_changes_returned'})
    return json_response(start_response, '200 OK', report('savant', checked))
