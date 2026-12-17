"""Download public tender PDFs safely and run a live Savant change report as a background job."""
from dataclasses import asdict
import hashlib
import io
import ipaddress
import json
import socket
import threading
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pypdf import PdfReader

from clausewake import Page, call_savant, normalize

MAX_URLS = 10
MAX_FILE_BYTES = 60 * 1024 * 1024
MAX_TOTAL_BYTES = 150 * 1024 * 1024
MAX_PAGES = 2500
QUESTION = ('Identify every addendum or amendment in this packet and report each provision it '
            'changes, deletes or adds, with the earlier value when the packet contains it. Also '
            'report places where the base documents still state a superseded value.')


class IngestError(ValueError):
    """A user-facing problem with the submitted documents."""


def check_host(url):
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise IngestError(f'Only public http(s) links are accepted: {url[:120]}')
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == 'https' else 80))
    except socket.gaierror:
        raise IngestError(f'Could not resolve {parts.hostname}') from None
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            raise IngestError(f'{parts.hostname} is not a public address')


class SafeRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_host(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = build_opener(SafeRedirects)


def download(url, budget):
    check_host(url)
    request = Request(url, headers={'User-Agent': 'ClauseWake/1.0 (+tender amendment review)'})
    try:
        with OPENER.open(request, timeout=60) as response:
            data = response.read(min(MAX_FILE_BYTES, budget) + 1)
    except HTTPError as error:
        raise IngestError(f'{urlsplit(url).hostname} answered HTTP {error.code} for {url[:120]}') from None
    except (URLError, ConnectionError, TimeoutError):
        raise IngestError(f'{urlsplit(url).hostname} refused the connection from our server (some sites, '
                          'including several government portals, block foreign servers). Download the PDF '
                          'in your browser and upload it instead.') from None
    if len(data) > min(MAX_FILE_BYTES, budget):
        raise IngestError(f'File too large: {url[:120]}')
    if not data.startswith(b'%PDF'):
        raise IngestError(f'Not a PDF: {url[:120]}')
    return data


def extract(blobs):
    pages = []
    for index, (url, data) in enumerate(blobs, 1):
        start = len(pages)
        for number, page in enumerate(PdfReader(io.BytesIO(data)).pages, 1):
            text = (page.extract_text() or '').strip()
            if text:
                pages.append(Page(f'D{index}', number, text))
            if len(pages) > MAX_PAGES:
                raise IngestError(f'Packet exceeds {MAX_PAGES} text pages')
        if len(pages) == start:
            raise IngestError(f'No text layer (scanned PDF?): {url[:120]}')
    return pages


def keep_verified(report, pages):
    """Drop changes whose quotes are not on the cited page instead of failing the whole job."""
    texts = {(p.document, p.page): normalize(p.text) for p in pages}
    kept, dropped = [], 0
    for change in report.get('changes', []) if isinstance(report, dict) else []:
        cites = change.get('citations') if isinstance(change, dict) else None
        ok = bool(cites) and all(
            isinstance(c, dict) and normalize(str(c.get('quote', '')))
            and normalize(str(c.get('quote', ''))) in texts.get((c.get('document'), c.get('page')), '')
            for c in cites)
        if ok and isinstance(change.get('title'), str) and isinstance(change.get('after'), str):
            kept.append(change)
        else:
            dropped += 1
    return kept, dropped


class Jobs:
    def __init__(self, analyze=call_savant, fetch=download):
        self.analyze, self.fetch = analyze, fetch
        self.jobs, self.cache = {}, {}
        self.lock = threading.Lock()
        self.running = threading.Semaphore(1)

    def submit(self, urls):
        urls = [u.strip() for u in urls if u.strip()]
        if not urls:
            raise IngestError('Add at least one PDF link')
        if len(urls) > MAX_URLS:
            raise IngestError(f'At most {MAX_URLS} links per analysis')
        key = hashlib.sha256('\n'.join(urls).encode()).hexdigest()[:16]
        return self._enqueue(key, urls, None)

    def submit_files(self, files):
        """files: list of (filename, bytes) uploaded by the visitor."""
        if not files:
            raise IngestError('Choose at least one PDF file')
        if len(files) > MAX_URLS:
            raise IngestError(f'At most {MAX_URLS} files per analysis')
        if sum(len(data) for _, data in files) > MAX_TOTAL_BYTES:
            raise IngestError('Upload exceeds 150 MB in total')
        for name, data in files:
            if len(data) > MAX_FILE_BYTES:
                raise IngestError(f'File too large: {name[:80]}')
            if not data.startswith(b'%PDF'):
                raise IngestError(f'Not a PDF: {name[:80]}')
        digest = hashlib.sha256()
        for _, data in files:
            digest.update(hashlib.sha256(data).digest())
        return self._enqueue(digest.hexdigest()[:16], [f'upload:{name[:120]}' for name, _ in files], files)

    def _enqueue(self, key, labels, files):
        with self.lock:
            if key in self.cache:
                return self.cache[key]
            if sum(j['status'] == 'queued' for j in self.jobs.values()) >= 2:
                raise IngestError('ClauseWake is busy; try again in a few minutes')
            job_id = uuid.uuid4().hex[:12]
            self.jobs[job_id] = {'id': job_id, 'status': 'queued', 'step': 'Waiting for a free slot',
                                 'urls': labels, 'created': time.time()}
            self.cache[key] = job_id
        threading.Thread(target=self._run, args=(job_id, key, files), daemon=True).start()
        return job_id

    def get(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            return json.loads(json.dumps(job)) if job else None

    def _update(self, job_id, **fields):
        with self.lock:
            self.jobs[job_id].update(fields)

    def _run(self, job_id, key, files=None):
        with self.running:
            try:
                urls = self.jobs[job_id]['urls']
                blobs, budget = [], MAX_TOTAL_BYTES
                if files is not None:
                    blobs = list(zip(urls, (data for _, data in files)))
                for i, url in enumerate(urls if files is None else [], 1):
                    self._update(job_id, status='running', step=f'Downloading document {i} of {len(urls)}')
                    data = self.fetch(url, budget)
                    budget -= len(data)
                    blobs.append((url, data))
                self._update(job_id, status='running')
                self._update(job_id, step='Extracting text page by page')
                pages = extract(blobs)
                tokens = sum(len(p.text) for p in pages) // 4
                self._update(job_id, step=f'Savant is reading {len(pages)} pages (~{tokens // 1000}k tokens) in one request',
                             pages=len(pages), approx_tokens=tokens)
                started = time.monotonic()
                kept, dropped = keep_verified(self.analyze(pages, QUESTION), pages)
                self._update(job_id, status='done', step='Done', changes=kept, dropped_unverified=dropped,
                             seconds=round(time.monotonic() - started, 1),
                             documents={f'D{i}': u for i, (u, _) in enumerate(blobs, 1)})
            except IngestError as error:
                self._update(job_id, status='failed', step=str(error))
                with self.lock:
                    self.cache.pop(key, None)
            except Exception as error:  # network, PDF parse, model errors: report briefly, allow retry
                self._update(job_id, status='failed', step=f'Analysis failed ({type(error).__name__})')
                with self.lock:
                    self.cache.pop(key, None)


__all__ = ['Jobs', 'IngestError', 'check_host', 'keep_verified', 'extract', 'asdict']
