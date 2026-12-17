"""Extract page-tagged text from a packet directory once and cache it as JSONL.

Usage: python extract_packet.py packets/colusa
Documents are assigned D1, D2, ... in the order listed in <packet>/ORDER.txt.
"""
from dataclasses import asdict
import json
from pathlib import Path
import sys

from clausewake import read_packet


def main(packet_dir):
    root = Path(packet_dir)
    names = [line.strip() for line in (root / 'ORDER.txt').read_text().splitlines() if line.strip()]
    pages = read_packet([root / name for name in names])
    with (root / 'pages.jsonl').open('w', encoding='utf-8') as out:
        for page in pages:
            out.write(json.dumps(asdict(page), ensure_ascii=False) + '\n')
    (root / 'documents.json').write_text(json.dumps(
        {f'D{i}': name for i, name in enumerate(names, 1)}, indent=2), encoding='utf-8')
    chars = sum(len(page.text) for page in pages)
    print(f'{len(names)} documents, {len(pages)} pages, {chars} characters')


if __name__ == '__main__':
    main(sys.argv[1])
