"""Đo độ trễ forward của checkpoint PhoBERT router trên CPU máy local.

Không có tokenizer (repo vinai/phobert-base-v2 bị khoá, không có HF_TOKEN) nên chỉ đo
forward với token id giả ở các độ dài chuỗi cố định. Không phải đo end-to-end.
"""
import argparse, hashlib, json, platform, statistics, time
import torch
from torch import nn
from transformers import RobertaConfig, RobertaModel

class Router(nn.Module):
    def __init__(self):
        super().__init__()
        cfg = RobertaConfig(vocab_size=64001, hidden_size=768, num_hidden_layers=12,
                            num_attention_heads=12, intermediate_size=3072,
                            max_position_embeddings=258, type_vocab_size=1,
                            pad_token_id=1, layer_norm_eps=1e-5)
        self.encoder = RobertaModel(cfg)
        self.classifier = nn.Linear(768, 3)
    def forward(self, ids):
        h = self.encoder(input_ids=ids, attention_mask=torch.ones_like(ids)).last_hidden_state[:, 0]
        return self.classifier(h)

def pct(v, q):
    v = sorted(v); return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ckpt', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--threads', type=int, default=2); ap.add_argument('--n', type=int, default=100)
    a = ap.parse_args()
    torch.set_num_threads(a.threads); torch.manual_seed(0)
    ck = torch.load(a.ckpt, map_location='cpu', weights_only=True)
    m = Router(); res = m.load_state_dict(ck['state_dict'], strict=False)
    m.eval()
    q = torch.quantization.quantize_dynamic(Router().eval(), {nn.Linear}, dtype=torch.qint8)
    q_fp = Router(); q_fp.load_state_dict(ck['state_dict'], strict=False); q_fp.eval()
    q = torch.quantization.quantize_dynamic(q_fp, {nn.Linear}, dtype=torch.qint8)
    out = {'host': platform.processor() or platform.machine(), 'torch': torch.__version__,
           'threads': a.threads, 'n_per_cell': a.n, 'missing': list(res.missing_keys), 'unexpected': list(res.unexpected_keys),
           'ckpt_sha256': hashlib.sha256(open(a.ckpt, 'rb').read()).hexdigest(),
           'note': 'forward only, token id giả, batch 1; không gồm tokenizer', 'rows': []}
    for name, mod in (('fp32', m), ('int8_dynamic', q)):
        for L in (16, 32, 64, 128):
            ids = torch.randint(5, 60000, (1, L))
            with torch.inference_mode():
                for _ in range(5): mod(ids)
                ts = []
                for _ in range(a.n):
                    t = time.perf_counter(); mod(ids); ts.append((time.perf_counter() - t) * 1000)
            out['rows'].append({'mode': name, 'seq_len': L, 'p50_ms': round(statistics.median(ts), 2),
                                'p95_ms': round(pct(ts, 0.95), 2), 'mean_ms': round(statistics.mean(ts), 2)})
            print(out['rows'][-1], flush=True)
    json.dump(out, open(a.out, 'w'), ensure_ascii=False, indent=1)

if __name__ == '__main__':
    main()
