#!/usr/bin/env python3
"""Paraphrase 100 val questions with the Groq flash tier (resumable, unreviewed)."""
import json
import sys
from pathlib import Path

from src.cache import extract_number_signature
from src.llm_client import GroqClient

SRC = Path('data/processed/audits/2026-12-27/kaggle-bundle-v3/questions_all.jsonl')
OUT = Path('report/results/cache-bge-m3-20261230/paraphrase_pairs.jsonl')
PROMPT = ('Viết lại đề toán sau bằng cách diễn đạt khác, giữ nguyên mọi con số, ký hiệu, công thức '
          'và ý nghĩa. Chỉ trả về đề đã viết lại, không giải.\n\n')

rows = sorted((json.loads(x) for x in SRC.read_text().splitlines() if x.strip()), key=lambda r: r['id'])
rows = [r for r in rows if r.get('split') == 'val'][:100]
done = {json.loads(x)['id'] for x in OUT.read_text().splitlines()} if OUT.exists() else set()
client, failures = GroqClient('flash'), 0
for row in rows:
    if row['id'] in done:
        continue
    res = client.generate(PROMPT + row['question'])
    text = (res.text or '').strip()
    if res.error or not text:
        failures += 1
        print('fail', row['id'], str(res.error)[:120], flush=True)
        if failures >= 5:
            sys.exit('stopping after repeated failures')
        continue
    failures = 0
    rec = {'id': row['id'], 'q1': row['question'], 'q2': text, 'same': True,
           'numbers_preserved': extract_number_signature(row['question']) == extract_number_signature(text),
           'model': client.cfg['model'], 'review_status': 'not_reviewed'}
    with OUT.open('a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
