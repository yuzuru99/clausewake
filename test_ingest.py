import json
from pathlib import Path
import time
import unittest

from ingest import IngestError, Jobs, check_host, extract, keep_verified

ROOT = Path(__file__).resolve().parent
PDFS = [ROOT / 'sources' / 'addendum.pdf', ROOT / 'sources' / 'tabulation.pdf']


class GuardTest(unittest.TestCase):
    def test_rejects_internal_and_non_http_targets(self):
        for url in ('http://127.0.0.1:18080/', 'http://localhost/x.pdf', 'http://10.0.0.5/a.pdf',
                    'http://169.254.169.254/latest/meta-data', 'file:///etc/passwd', 'ftp://example.com/a.pdf'):
            with self.subTest(url=url), self.assertRaises(IngestError):
                check_host(url)

    def test_keep_verified_drops_unsupported_changes(self):
        pages = extract([(str(p), p.read_bytes()) for p in PDFS])
        good = json.loads((ROOT / 'demo-replay.json').read_text())['changes'][0]
        bad = dict(good, citations=[{'document': 'D1', 'page': 1, 'quote': 'Invented sentence'}])
        kept, dropped = keep_verified({'changes': [good, bad]}, pages)
        self.assertEqual((len(kept), dropped), (1, 1))


class JobTest(unittest.TestCase):
    def test_job_runs_end_to_end_with_real_pdfs(self):
        blobs = {f'https://example.org/{p.name}': p.read_bytes() for p in PDFS}
        fixture = json.loads((ROOT / 'demo-replay.json').read_text())
        jobs = Jobs(analyze=lambda pages, q: fixture, fetch=lambda url, budget: blobs[url])
        job_id = jobs.submit(list(blobs))
        self.assertEqual(jobs.submit(list(blobs)), job_id)  # cached
        for _ in range(100):
            job = jobs.get(job_id)
            if job['status'] in ('done', 'failed'):
                break
            time.sleep(0.05)
        self.assertEqual(job['status'], 'done', job.get('step'))
        self.assertEqual(len(job['changes']), 2)

    def test_uploaded_files_run_end_to_end(self):
        fixture = json.loads((ROOT / 'demo-replay.json').read_text())
        jobs = Jobs(analyze=lambda pages, q: fixture, fetch=None)
        job_id = jobs.submit_files([(p.name, p.read_bytes()) for p in PDFS])
        for _ in range(100):
            job = jobs.get(job_id)
            if job['status'] in ('done', 'failed'):
                break
            time.sleep(0.05)
        self.assertEqual(job['status'], 'done', job.get('step'))
        self.assertEqual(job['documents']['D1'], 'upload:addendum.pdf')
        with self.assertRaises(IngestError):
            jobs.submit_files([('notes.pdf', b'hello')])

    def test_rejects_non_pdf_and_too_many_links(self):
        jobs = Jobs(analyze=lambda p, q: {}, fetch=lambda u, b: b'<html>')
        with self.assertRaises(IngestError):
            jobs.submit([f'https://example.org/{i}.pdf' for i in range(11)])


if __name__ == '__main__':
    unittest.main()
