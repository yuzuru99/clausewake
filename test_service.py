import json
import os
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from wsgiref.simple_server import make_server

from service import ROOT, app


def request(url, method='GET', token=None):
    headers = {'Authorization': f'Bearer {token}'} if token else {}
    try:
        response = urlopen(Request(url, method=method, headers=headers), timeout=5)
    except HTTPError as error:
        response = error
    with response:
        return response.code, json.load(response)


class ClauseWakeHTTPTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server('127.0.0.1', 0, app)
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        cls.server.server_close()

    def test_demo_and_health(self):
        self.assertEqual(request(self.base + '/healthz'), (200, {'status': 'ok'}))
        status, body = request(self.base + '/demo')
        self.assertEqual((status, body['mode']), (200, 'offline_fixture'))
        self.assertTrue(all(item['citations'] for item in body['changes']))

    def test_live_disabled_does_not_call_model(self):
        with patch.dict(os.environ, {'SUBQ_API_KEY': '', 'CLAUSEWAKE_LIVE_TOKEN': ''}):
            with patch('service.call_savant') as savant:
                self.assertEqual(request(self.base + '/live', 'POST'), (503, {'error': 'live_unavailable'}))
                savant.assert_not_called()

    def test_configured_live_route_with_mock(self):
        fixture = json.loads((ROOT / 'demo-replay.json').read_text(encoding='utf-8'))
        with patch.dict(os.environ, {'SUBQ_API_KEY': 'mock-only', 'CLAUSEWAKE_LIVE_TOKEN': 'test-token'}):
            with patch('service.call_savant', return_value=fixture) as savant:
                self.assertEqual(request(self.base + '/live', 'POST')[0], 401)
                savant.assert_not_called()
                status, body = request(self.base + '/live', 'POST', 'test-token')
                self.assertEqual((status, body['mode']), (200, 'savant'))
                savant.assert_called_once()
                savant.return_value = {'changes': []}
                self.assertEqual(request(self.base + '/live', 'POST', 'test-token'),
                                 (502, {'error': 'no_cited_changes_returned'}))

    def test_multipart_upload_is_parsed_and_queued(self):
        pdf = (ROOT / 'sources' / 'addendum.pdf').read_bytes()
        boundary = 'testboundary123'
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="addendum.pdf"\r\n'
                f'Content-Type: application/pdf\r\n\r\n').encode() + pdf + f'\r\n--{boundary}--\r\n'.encode()
        with patch.dict(os.environ, {'SUBQ_API_KEY': 'mock-only'}), \
                patch('service.JOBS.submit_files', return_value='job123') as submit:
            req = Request(self.base + '/analyze-files', data=body, method='POST',
                          headers={'Content-Type': f'multipart/form-data; boundary={boundary}'})
            with urlopen(req, timeout=5) as response:
                self.assertEqual((response.status, json.load(response)), (202, {'job': 'job123'}))
        files = submit.call_args.args[0]
        self.assertEqual(files[0][0], 'addendum.pdf')
        self.assertEqual(files[0][1], pdf)

    def test_cors_preflight_for_static_frontends(self):
        req = Request(self.base + '/analyze', method='OPTIONS')
        with urlopen(req, timeout=5) as response:
            self.assertEqual(response.status, 204)
            self.assertEqual(response.headers['Access-Control-Allow-Origin'], '*')

    def test_live_requires_post(self):
        self.assertEqual(request(self.base + '/live'), (405, {'error': 'wrong_method'}))


if __name__ == '__main__':
    unittest.main()
