#!/usr/bin/env python3
"""BM25 baseline + cutoff sweep for FDA label corpus. Stdlib only.
Chunks are marker lines [label:... | section:...] plus following body.
No project claims: this only retrieves, it does not answer questions."""
import argparse, json, math, re, sys
from collections import Counter, defaultdict

MARKER = re.compile(r'^\[(?P<label>(?:DRUG|FAERS|RECALL)-[A-Z0-9-]+) \| (?P<section>[^\]]+)\]\s*$')
TOK = re.compile(r'[a-z0-9]+')

def parse(path):
    chunks, cur = [], None
    for line in open(path, encoding='utf-8', errors='replace'):
        m = MARKER.match(line.rstrip('\n'))
        if m:
            if cur: chunks.append(cur)
            cur = {'label': m.group('label'), 'section': m.group('section').strip(), 'text': ''}
        elif cur is not None:
            cur['text'] += line
    if cur: chunks.append(cur)
    for i, c in enumerate(chunks): c['id'] = i
    return chunks

class BM25:
    def __init__(self, chunks, k1=1.5, b=0.75):
        self.chunks, self.k1, self.b = chunks, k1, b
        self.docs = [TOK.findall(c['text'].lower()) for c in chunks]
        self.tf = [Counter(d) for d in self.docs]
        self.dl = [len(d) for d in self.docs]
        self.avgdl = sum(self.dl) / max(1, len(self.dl))
        df = Counter()
        for d in self.docs: df.update(set(d))
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.postings = defaultdict(list)
        for i, tf in enumerate(self.tf):
            for t in tf: self.postings[t].append(i)
    def search(self, query, top=10):
        scores = Counter()
        for t in TOK.findall(query.lower()):
            idf = self.idf.get(t)
            if idf is None: continue
            for i in self.postings[t]:
                f = self.tf[i][t]
                scores[i] += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.dl[i] / self.avgdl))
        ranked = scores.most_common(top)
        return [{'rank': r + 1, 'chunk_id': i, 'score': round(s, 4),
                 'label': self.chunks[i]['label'], 'section': self.chunks[i]['section'],
                 'snippet': ' '.join(self.chunks[i]['text'].split())[:240]} for r, (i, s) in enumerate(ranked)]
    def cutoff_sweep(self, query, target_labels, cutoffs=(10, 25, 50, 100, 250, 500, 1000)):
        """For each cutoff k: are chunks from ALL target labels present in top-k?
        This is the retrieval-insufficiency evidence shape, measured not asserted."""
        full = self.search(query, top=max(cutoffs))
        out = []
        for k in cutoffs:
            present = {r['label'].upper() for r in full[:k]}
            out.append({'cutoff': k, 'targets_present': sorted(t for t in target_labels if t.upper() in present),
                        'all_targets_present': all(t.upper() in present for t in target_labels)})
        return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--corpus', required=True)
    ap.add_argument('--query', action='append', required=True)
    ap.add_argument('--top', type=int, default=5)
    ap.add_argument('--sweep-targets', help='comma separated labels for cutoff sweep on first query')
    a = ap.parse_args()
    chunks = parse(a.corpus); idx = BM25(chunks)
    print(json.dumps({'chunks': len(chunks), 'labels': len({c['label'] for c in chunks}),
                      'avg_chunk_words': round(idx.avgdl, 1)}, indent=1))
    for q in a.query:
        print(json.dumps({'query': q, 'results': idx.search(q, a.top)}, indent=1))
    if a.sweep_targets:
        targets = [t.strip() for t in a.sweep_targets.split(',')]
        print(json.dumps({'cutoff_sweep': idx.cutoff_sweep(a.query[0], targets)}, indent=1))
if __name__ == '__main__': main()
