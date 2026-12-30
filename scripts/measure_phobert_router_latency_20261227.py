"""Đo độ trễ end-to-end qua src.routers.phobert.PhoBERTRouter.benchmark_latency_ms (CPU local).

100 câu val đầu (sắp theo id), word_segment=False (khớp notebook huấn luyện), batch 1.
Chỉ đọc câu hỏi; không dùng nhãn, không dùng test.
"""
import argparse, json, os, platform
import torch
from src.routers.phobert import PhoBERTRouter

ap = argparse.ArgumentParser()
ap.add_argument('--model-dir', required=True); ap.add_argument('--questions', required=True)
ap.add_argument('--out', required=True); ap.add_argument('--threads', type=int, default=2)
ap.add_argument('--n', type=int, default=100)
a = ap.parse_args()
torch.set_num_threads(a.threads)
rows = [json.loads(l) for l in open(a.questions, encoding='utf-8')]
qs = [r['question'] for r in sorted((r for r in rows if r['split'] == 'val'), key=lambda r: r['id'])][:a.n]
out = {'cpu_count': os.cpu_count(), 'threads': a.threads, 'torch': torch.__version__,
       'processor': platform.processor() or platform.machine(), 'n_questions': len(qs), 'results': []}
for backend in ('pytorch', 'pytorch_int8'):
    r = PhoBERTRouter(model_dir=a.model_dir, backend=backend, word_segment=False, max_length=256)
    res = r.benchmark_latency_ms(qs, warmup=3)
    res['checkpoint_metadata'] = {k: v for k, v in r.checkpoint_metadata.items() if k in ('fold', 'seed', 'model_name', 'smoke_test')}
    out['results'].append(res); print(json.dumps(res), flush=True)
json.dump(out, open(a.out, 'w'), ensure_ascii=False, indent=1)
