"""Record ripple-scan findings (both arms) into a Qualia table, one row per finding."""
import asyncio
import json
from pathlib import Path

import qualia

ROOT = Path(__file__).parent / 'results'


async def main():
    records, ids = [], []
    for arm in ('full', 'retrieval'):
        run = json.loads((ROOT / f'colusa-ripple-{arm}.json').read_text(encoding='utf-8'))
        for i, f in enumerate(run['findings'], 1):
            stale = f['stale_text']
            records.append({
                'arm': arm,
                'pages_sent': int(run['pages_sent']),
                'stale_document': str(stale['document']),
                'stale_page': int(stale['page']),
                'issue': str(f['issue'])[:400],
                'quotes_verified': float(f['stale_verified'] and f['addendum_verified']),
            })
            ids.append(f'colusa:ripple:{arm}:{i:02d}')
    table = qualia.table('clausewake-ripple-scan',
                         title='Stale or conflicting text found after Addendum 1, full packet vs retrieval')
    print(await table.write(records, row_ids=ids))


asyncio.run(main())
