"""Record context-eval rows from eval/results/colusa.jsonl into a Qualia table."""
import asyncio
import json
from pathlib import Path

import qualia

ROOT = Path(__file__).parent


async def main():
    rows = [json.loads(line) for line in (ROOT / 'results' / 'colusa.jsonl').open(encoding='utf-8')]
    latest = {}
    for row in rows:
        if 'error' not in row:
            latest[(row['question_id'], row['arm'])] = row
    records, ids = [], []
    for (qid, arm), row in sorted(latest.items()):
        records.append({
            'packet': 'colusa-will-s-green-pump-station',
            'question_id': qid,
            'arm': arm,
            'pages_sent': int(row['pages_sent']),
            'prompt_tokens': int(row.get('prompt_tokens') or 0),
            'correct': float(row['correct']),
            'citations_verified': float(row['citations_verified']),
            'current_value': str(row['answer'].get('current_value', ''))[:500],
        })
        ids.append(f'colusa:{qid}:{arm}')
    table = qualia.table('clausewake-context-eval',
                         title='Savant answers with full packet vs BM25 retrieval, Colusa tender')
    receipt = await table.write(records, row_ids=ids)
    print(receipt)
    for arm in sorted({r['arm'] for r in records}):
        subset = [r for r in records if r['arm'] == arm]
        print(arm, f"{sum(r['correct'] for r in subset):.0f}/{len(subset)} correct")


asyncio.run(main())
