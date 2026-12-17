import copy
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from clausewake import ENDPOINT, call_savant, read_packet, verify

ROOT = Path(__file__).resolve().parent


class ClauseWakeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = read_packet([ROOT / 'sources/addendum.pdf', ROOT / 'sources/tabulation.pdf'])
        cls.fixture = json.loads((ROOT / 'demo-replay.json').read_text())

    def test_real_pdf_citations(self):
        self.assertEqual(verify(self.fixture, self.pages), self.fixture)
        self.assertIn(('D2', 1), {(page.document, page.page) for page in self.pages})

    def test_rejects_wrong_page_and_wrong_quote(self):
        for change in ({'page': 2}, {'document': 'D2'}, {'quote': 'Unattested quotation'}):
            with self.subTest(change=change):
                report = copy.deepcopy(self.fixture)
                report['changes'][0]['citations'][0].update(change)
                with self.assertRaisesRegex(ValueError, 'Quotation not found'):
                    verify(report, self.pages)

    def test_mock_savant_roundtrip(self):
        payload = {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(self.fixture)}}]}
        with patch.dict(os.environ, {'SUBQ_API_KEY': 'unit-test-placeholder'}):
            with patch('clausewake.urlopen', return_value=io.BytesIO(json.dumps(payload).encode())) as transport:
                result = call_savant(self.pages, 'What changed?')
        request = transport.call_args.args[0]
        self.assertEqual(request.full_url, ENDPOINT)
        sent = json.loads(json.loads(request.data)['messages'][1]['content'])
        self.assertEqual(len(sent['pages']), len(self.pages))
        self.assertEqual(verify(result, self.pages), self.fixture)

    def test_stream_is_assembled(self):
        from clausewake import read_stream
        body = json.dumps(self.fixture)
        chunks = [body[:20], body[20:]]
        lines = [f'data: {json.dumps({"choices": [{"delta": {"content": c}, "finish_reason": None}]})}\n'
                 for c in chunks]
        lines += [f'data: {json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]})}\n', 'data: [DONE]\n']
        stream = io.BytesIO(''.join(lines).encode())
        stream.headers = {'Content-Type': 'text/event-stream'}
        choice = read_stream(stream)
        self.assertEqual(choice['finish_reason'], 'stop')
        self.assertEqual(json.loads(choice['message']['content']), self.fixture)

    def test_no_key_never_calls_transport(self):
        with patch.dict(os.environ, {'SUBQ_API_KEY': ''}):
            with patch('clausewake.urlopen') as transport:
                with self.assertRaisesRegex(ValueError, 'SUBQ_API_KEY is not configured'):
                    call_savant(self.pages, 'What changed?')
        transport.assert_not_called()


if __name__ == '__main__':
    unittest.main()
