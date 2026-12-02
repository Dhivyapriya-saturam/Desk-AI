"""Challenge 5: Advanced RAG, measured.

Measurement first, then one retrieval technique at a time:
    python challenge_05.py ingest                  build + embed both chunk sets (idempotent)
    python challenge_05.py eval [--debug]          ABLATION TABLE: recall@5 + MRR after each step
    python challenge_05.py faithfulness [--limit N]  answers judged by Claude (LLM-as-judge)
    python challenge_05.py ask [--debug] "question"  one cited answer with the full pipeline
    python challenge_05.py chat [--debug]          multi-turn chat (query rewriting on)

Corpus: seed/policies/*.md + seed/catalog.csv (200 products).

Pipeline steps (each one is a row in the ablation table):
  1. baseline       fixed 500-token chunks (50 overlap), dense vectors only
  2. structured     split on headings, tables kept whole, context header on every chunk;
                    one chunk per catalog product
  3. hybrid         BM25 keyword search + dense vectors, merged by reciprocal rank fusion
  4. rerank         take 20 candidates, cross-encoder rerank, keep 5
  5. rewrite        follow-up + chat history -> standalone search query (LLM)
  6. latest         metadata: when two documents cover the same topic, prefer the newest
                    effective date and mark the older one as superseded
"""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import random
import re
import sys
import uuid
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                                  # /home/dhivya/challenges
POLICY_DIR = ROOT / "seed" / "policies"
CATALOG = ROOT / "seed" / "catalog.csv"
DB_DIR = HERE / ".desk_db5"
OUT_DIR = HERE / "output"
GOLDEN = HERE / "golden_set.json"
REWRITE_CACHE = OUT_DIR / "rewrite_cache.json"

EMBED_MODEL = "BAAI/bge-small-en-v1.5"              # 384-dim, local (fastembed)
EMBED_DIM = 384
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"      # local cross-encoder (fastembed)
NAIVE_TOKENS, NAIVE_OVERLAP = 500, 50
MAX_SECTION_TOKENS = 500
K = 5                 # chunks given to the model / scored by recall@5
POOL = 20             # candidates fetched before fusion / reranking
RRF_K = 60

NOT_FOUND = "not in the documents"
CITATION_RE = re.compile(r"\[([^\[\]\s#]+#[A-Za-z0-9-]+)\]")


# ==========================================================================
# Pipeline configuration (one per ablation step)
# ==========================================================================

@dataclass(frozen=True)
class Config:
    chunking: str = "structured"     # naive | structured
    search: str = "hybrid"           # dense | bm25 | hybrid
    rerank: bool = True
    rewrite: bool = True
    latest: bool = True


STEPS = [
    ("1. Baseline: fixed 500-tok chunks, dense", Config("naive", "dense", False, False, False)),
    ("2. + structure-aware chunks + headers",    Config("structured", "dense", False, False, False)),
    ("3. + hybrid BM25 + dense (RRF)",           Config("structured", "hybrid", False, False, False)),
    ("4. + rerank 20 -> 5 (cross-encoder)",      Config("structured", "hybrid", True, False, False)),
    ("5. + query rewriting",                     Config("structured", "hybrid", True, True, False)),
    ("6. + prefer latest effective date",        Config("structured", "hybrid", True, True, True)),
]

# The pipeline used by ask/chat/faithfulness. Set from the ablation results:
# every step stays only if it moved the number (see output/ablation.md).
DEFAULT = STEPS[-1][1]


# ==========================================================================
# Lazy singletons (heavy imports only when needed)
# ==========================================================================

_cache = {}


def embedder():
    if "embed" not in _cache:
        from fastembed import TextEmbedding
        _cache["embed"] = TextEmbedding(EMBED_MODEL)
    return _cache["embed"]


def cross_encoder():
    if "rerank" not in _cache:
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        _cache["rerank"] = TextCrossEncoder(RERANK_MODEL)
    return _cache["rerank"]


def vector_db():
    if "db" not in _cache:
        import atexit
        from qdrant_client import QdrantClient
        _cache["db"] = QdrantClient(path=str(DB_DIR))
        atexit.register(_cache["db"].close)   # close cleanly (avoids a noisy shutdown traceback)
    return _cache["db"]


def env():
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    return os.environ


def gpt():
    if "gpt" not in _cache:
        from openai import OpenAI
        e = env()
        _cache["gpt"] = OpenAI(
            base_url=f"{e['FOUNDRY_RESOURCE_ENDPOINT'].rstrip('/')}/openai/v1/",
            api_key=e["FOUNDRY_API_KEY"], timeout=120, max_retries=6)
    return _cache["gpt"], env()["GPT_DEPLOYMENT"]


def claude():
    if "claude" not in _cache:
        from anthropic import AnthropicFoundry
        e = env()
        _cache["claude"] = AnthropicFoundry(
            api_key=e["FOUNDRY_API_KEY"],
            base_url=f"{e['FOUNDRY_RESOURCE_ENDPOINT'].rstrip('/')}/anthropic",
            timeout=120, max_retries=6)
    return _cache["claude"], env().get("CLAUDE_DEPLOYMENT", "claude-sonnet-5-5")


def encoding():
    if "tok" not in _cache:
        import tiktoken
        _cache["tok"] = tiktoken.get_encoding("cl100k_base")
    return _cache["tok"]


def n_tokens(text):
    return len(encoding().encode(text))


# ==========================================================================
# Chunking
# ==========================================================================

def make_chunk(strategy, label, source, text, **meta):
    return {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"c5/{strategy}/{label}")),
        "label": label, "source": source, "text": text,
        "title": meta.get("title"), "section": meta.get("section"),
        "date": meta.get("date"), "topic": meta.get("topic"),
        "hash": hashlib.sha256(f"{EMBED_MODEL}\n{text}".encode()).hexdigest(),
    }


def fixed_windows(text):
    """Step 1 (naive): 500-token windows with 50 tokens of overlap."""
    enc = encoding()
    tokens = enc.encode(text)
    step = NAIVE_TOKENS - NAIVE_OVERLAP
    out = []
    for start in range(0, max(len(tokens), 1), step):
        out.append(enc.decode(tokens[start:start + NAIVE_TOKENS]))
        if start + NAIVE_TOKENS >= len(tokens):
            break
    return out


def naive_chunks():
    chunks = []
    files = sorted(POLICY_DIR.glob("*.md")) + [CATALOG]
    for path in files:
        for n, text in enumerate(fixed_windows(path.read_text(encoding="utf-8")), start=1):
            chunks.append(make_chunk("naive", f"{path.name}#{n}", path.name, text))
    return chunks


def topic_of(title):
    """'Returns Policy Update (Customer Experience Initiative)' -> 'returns policy'."""
    t = re.sub(r"\(.*?\)", "", title.lower())
    t = re.sub(r"\b(update|updated|revised|revision|amendment|addendum)\b", "", t)
    return " ".join(t.split())


def text_blocks(lines):
    """Group lines into blocks: a markdown table (consecutive '|' lines) is ONE block,
    other text is split on blank lines. Blocks are never split, so tables stay whole."""
    blocks, current, in_table = [], [], False
    for line in lines:
        is_table = line.lstrip().startswith("|")
        if current and (is_table != in_table or (not is_table and not line.strip())):
            blocks.append("\n".join(current).strip())
            current = []
        if line.strip() or is_table:
            current.append(line)
        in_table = is_table
    if current:
        blocks.append("\n".join(current).strip())
    return [b for b in blocks if b]


def pack(blocks, budget):
    """Pack whole blocks into pieces of <= budget tokens (an oversized table stays alone)."""
    pieces, current = [], []
    for block in blocks:
        if current and n_tokens("\n\n".join(current + [block])) > budget:
            pieces.append("\n\n".join(current))
            current = []
        current.append(block)
    if current:
        pieces.append("\n\n".join(current))
    return pieces


def structured_policy_chunks(path):
    """Step 2: split on '## ' headings, keep tables whole, prepend a context header."""
    lines = path.read_text(encoding="utf-8").splitlines()
    title = next((l[2:].strip() for l in lines if l.startswith("# ")), path.stem)
    meta_line = next((l for l in lines if "Effective date:" in l), "")
    date_match = re.search(r"(\d{4}-\d{2}-\d{2})", meta_line)
    date = date_match.group(1) if date_match else None
    meta_clean = meta_line.replace("**", "").strip() or "Effective date: unknown"

    sections, name, body = [], title, []
    for line in lines:
        if line.startswith("# ") or line == meta_line:
            continue                               # carried in the header instead
        if line.startswith("## "):
            sections.append((name, body))
            name, body = line[3:].strip(), []
        else:
            body.append(line)
    sections.append((name, body))

    chunks, n = [], 0
    for section, body in sections:
        blocks = text_blocks(body)
        if not blocks:
            continue
        header = f"Document: {title} ({path.name})\nSection: {section}\n{meta_clean}\n"
        for piece in pack(blocks, MAX_SECTION_TOKENS - n_tokens(header)):
            n += 1
            chunks.append(make_chunk(
                "structured", f"{path.name}#{n}", path.name, f"{header}\n{piece}",
                title=title, section=section, date=date, topic=topic_of(title)))
    return chunks


def structured_catalog_chunks():
    """Step 2 for the catalog: one self-contained chunk per product."""
    chunks = []
    with open(CATALOG, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            specs = json.loads(row["specs"] or "{}")
            spec_text = ", ".join(f"{k}={v}" for k, v in specs.items())
            stock = int(row["stock"])
            text = (
                f"Document: Product catalog (catalog.csv)\nSection: {row['category']}\n\n"
                f"Product: {row['name']}\nSKU: {row['sku']}\nCategory: {row['category']}\n"
                f"Unit price: ${float(row['unit_price']):,.2f}\n"
                f"Stock: {stock} units{' (out of stock)' if stock == 0 else ''}\n"
                f"Specs: {spec_text}"
            )
            chunks.append(make_chunk("structured", f"catalog.csv#{row['sku']}", "catalog.csv", text,
                                     title="Product catalog", section=row["category"]))
    return chunks


def structured_chunks():
    chunks = []
    for path in sorted(POLICY_DIR.glob("*.md")):
        chunks += structured_policy_chunks(path)
    return chunks + structured_catalog_chunks()


CHUNKERS = {"naive": naive_chunks, "structured": structured_chunks}


# ==========================================================================
# BM25 keyword search (step 3)
# ==========================================================================

STOPWORDS = set("""a an the is are was were be do does did i you we my our your me of for to in on
and or what which how can it its be with by at if that this there any much many get from as""".split())


def tokenize(text):
    """Lowercase word tokens. Identifiers like MS-VLV0200 also emit their parts and a
    compact form (msvlv0200), so 'MS-VLV-0200' and 'MS-VLV0200' match exactly."""
    out = []
    for tok in re.findall(r"[a-z0-9$]+(?:[-./,][a-z0-9]+)*", text.lower()):
        if tok in STOPWORDS:
            continue
        out.append(tok)
        parts = [p for p in re.split(r"[-./,]", tok) if p]
        if len(parts) > 1:
            out += [p for p in parts if p not in STOPWORDS]
            out.append("".join(parts))
    return out


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.tfs = [Counter(tokenize(d)) for d in docs]
        self.lengths = [sum(tf.values()) for tf in self.tfs]
        self.avg = sum(self.lengths) / max(len(docs), 1)
        df = Counter(term for tf in self.tfs for term in tf)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def search(self, query, k):
        terms = set(tokenize(query))
        scores = []
        for i, tf in enumerate(self.tfs):
            s = 0.0
            for t in terms:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (
                        f + self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg))
            if s > 0:
                scores.append((s, i))
        scores.sort(reverse=True)
        return scores[:k]


# ==========================================================================
# Index: chunks + vectors (Qdrant) + BM25
# ==========================================================================

class Index:
    def __init__(self, strategy):
        self.strategy = strategy
        self.collection = f"c5_{strategy}"
        self.chunks = CHUNKERS[strategy]()
        self.by_id = {c["id"]: c for c in self.chunks}
        self.bm25 = BM25([c["text"] for c in self.chunks])
        # topic -> {source: effective date}   (for step 6)
        self.topics = defaultdict(dict)
        for c in self.chunks:
            if c["topic"] and c["date"]:
                self.topics[c["topic"]][c["source"]] = c["date"]

    def check_ingested(self):
        db = vector_db()
        if not db.collection_exists(self.collection) or \
                db.count(self.collection).count != len(self.chunks):
            sys.exit("Index is missing or out of date. Run:  python challenge_05.py ingest")

    def dense(self, query, k):
        vector = next(iter(embedder().query_embed(query))).tolist()
        hits = vector_db().query_points(self.collection, query=vector, limit=k).points
        return [(h.score, self.by_id[str(h.id)]) for h in hits]

    def keyword(self, query, k):
        return [(s, self.chunks[i]) for s, i in self.bm25.search(query, k)]


_indexes = {}


def get_index(strategy):
    if strategy not in _indexes:
        _indexes[strategy] = Index(strategy)
        _indexes[strategy].check_ingested()
    return _indexes[strategy]


def ingest(_args):
    from qdrant_client.models import Distance, PointIdsList, PointStruct, VectorParams
    db = vector_db()
    for strategy, build in CHUNKERS.items():
        chunks = build()
        name = f"c5_{strategy}"
        if not db.collection_exists(name):
            db.create_collection(name, vectors_config=VectorParams(size=EMBED_DIM,
                                                                   distance=Distance.COSINE))
        existing, offset = {}, None
        while True:
            points, offset = db.scroll(name, limit=256, offset=offset, with_payload=["hash"])
            existing.update({str(p.id): p.payload.get("hash") for p in points})
            if offset is None:
                break
        changed = [c for c in chunks if existing.get(c["id"]) != c["hash"]]
        if changed:
            vectors = embedder().passage_embed([c["text"] for c in changed])
            db.upsert(name, points=[
                PointStruct(id=c["id"], vector=v.tolist(),
                            payload={"label": c["label"], "hash": c["hash"]})
                for c, v in zip(changed, vectors)])
        stale = [i for i in existing if i not in {c["id"] for c in chunks}]
        if stale:
            db.delete(name, points_selector=PointIdsList(points=stale))
        total = db.count(name).count
        sizes = [n_tokens(c["text"]) for c in chunks]
        print(f"{strategy:<11} chunks={len(chunks):<4} embedded={len(changed):<4} "
              f"unchanged={len(chunks) - len(changed):<4} removed={len(stale):<3} "
              f"stored={total:<4} tokens/chunk avg={sum(sizes) / len(sizes):.0f} max={max(sizes)}  "
              f"{'OK, no duplicates' if total == len(chunks) else 'MISMATCH'}")


# ==========================================================================
# Retrieval pipeline
# ==========================================================================

def rrf(*ranked_lists):
    """Reciprocal rank fusion: score = sum over lists of 1 / (60 + rank)."""
    scores, chunks = defaultdict(float), {}
    for ranked in ranked_lists:
        for rank, (_, chunk) in enumerate(ranked, start=1):
            scores[chunk["id"]] += 1 / (RRF_K + rank)
            chunks[chunk["id"]] = chunk
    return sorted(((s, chunks[i]) for i, s in scores.items()), key=lambda x: -x[0])


def load_rewrite_cache():
    return json.loads(REWRITE_CACHE.read_text()) if REWRITE_CACHE.exists() else {}


def rewrite_query(question, history):
    """Step 5: follow-up + history -> standalone search query. No history = no change."""
    if not history:
        return question
    key = hashlib.sha256(json.dumps([history, question]).encode()).hexdigest()
    cache = load_rewrite_cache()
    if key in cache:
        return cache[key]
    client, model = gpt()
    convo = "\n".join(f"{m['role']}: {m['content']}" for m in history)
    response = client.responses.create(
        model=model,
        instructions=(
            "Rewrite the user's latest message as ONE standalone search query for Mainspring "
            "Supply's policy documents and product catalog. Resolve references such as 'it', "
            "'that order', 'and for hoses?', 'what about bulk?' using the conversation. Keep SKUs, "
            "order numbers and figures exactly as written. Output only the query."),
        input=f"Conversation:\n{convo}\n\nLatest message: {question}",
    )
    query = response.output_text.strip().strip('"') or question
    cache[key] = query
    OUT_DIR.mkdir(exist_ok=True)
    REWRITE_CACHE.write_text(json.dumps(cache, indent=2))
    return query


def prefer_latest(top, index):
    """Step 6: if a topic in the results has several documents, put the newest first,
    pull it in if it is missing, and mark the older ones as superseded."""
    top = [dict(c) for c in top]
    for topic in {c["topic"] for c in top if c.get("topic")}:
        docs = index.topics.get(topic, {})
        if len(docs) < 2:
            continue
        newest = max(docs, key=docs.get)
        same = [i for i, c in enumerate(top) if c.get("topic") == topic]
        if not any(top[i]["source"] == newest for i in same):
            best = next(c for c in index.chunks if c["source"] == newest)
            top.insert(same[0], dict(best, score=None))
            top = top[:K]
            same = [i for i, c in enumerate(top) if c.get("topic") == topic]
        ordered = sorted((top[i] for i in same), key=lambda c: c["date"], reverse=True)
        for i, chunk in zip(same, ordered):
            if chunk["source"] != newest:
                chunk["superseded_by"] = f"{newest} (effective {docs[newest]})"
            top[i] = chunk
    return top


def retrieve(question, history=None, cfg=DEFAULT, trace=None):
    """Returns (search_query, top-K chunks). Each chunk dict gets a 'score'."""
    index = get_index(cfg.chunking)
    query = rewrite_query(question, history) if cfg.rewrite else question
    want = POOL if cfg.rerank else K

    if cfg.search == "dense":
        candidates = index.dense(query, want)
    elif cfg.search == "bm25":
        candidates = index.keyword(query, want)
    else:
        dense, keyword = index.dense(query, POOL), index.keyword(query, POOL)
        candidates = rrf(dense, keyword)[:want]
        if trace is not None:
            trace.update(dense=dense, bm25=keyword, fused=candidates)

    if cfg.rerank and candidates:
        scores = list(cross_encoder().rerank(query, [c["text"] for _, c in candidates]))
        candidates = sorted(zip(scores, (c for _, c in candidates)), key=lambda x: -x[0])
        if trace is not None:
            trace["reranked"] = candidates

    top = [dict(c, score=s) for s, c in candidates[:K]]
    if cfg.latest:
        top = prefer_latest(top, index)
    if trace is not None:
        trace.update(query=query, final=top)
    return query, top


# ==========================================================================
# Generation
# ==========================================================================

ANSWER_RULES = f"""You answer questions for Mainspring Supply, an industrial parts distributor,
using ONLY the context chunks provided. No outside knowledge, no guessing.
- End every factual sentence with the label of the chunk that supports it, exactly as written
  in the context, e.g. [03-warranty.md#1] or [catalog.csv#MS-VLV0200]. One label per bracket.
- If two documents conflict, follow the one with the LATEST effective date. Say explicitly that
  the newer document supersedes the older one ON THAT POINT (name both with their dates), and cite
  both. A newer document only overrides the specific points it actually states; on anything it
  does not mention, the older document still applies, so answer from the older one and say so.
- Show any arithmetic step by step. If the question's figures, tiers or currency differ from the
  documents, point that out instead of silently adopting them.
- You are read-only: you cannot cancel, change, place or look up live orders. If asked to act,
  say so, and give what the documents say on the topic.
- If a SKU or order number in the question differs from one in the context only by hyphens,
  spaces or case (e.g. MS-VLV-0200 vs MS-VLV0200), treat it as that item and state the correct form.
- If the context does not contain the answer, reply with exactly: {NOT_FOUND}"""


def build_context(chunks):
    parts = []
    for c in chunks:
        note = (f"\nNOTE: a newer document on this topic exists: {c['superseded_by']}. "
                f"It overrides this one only on points it actually states; everything else "
                f"here still applies.") if c.get("superseded_by") else ""
        parts.append(f"[{c['label']}]{note}\n{c['text'].strip()}")
    return "\n\n---\n\n".join(parts)


def generate(question, chunks, history=None):
    client, model = gpt()
    response = client.responses.create(
        model=model,
        instructions=ANSWER_RULES,
        input=[*(history or []), {"role": "user", "content":
               f"Context:\n{build_context(chunks)}\n\nQuestion: {question}"}],
    )
    return response.output_text.strip()


def is_abstain(answer):
    return answer.strip().rstrip(".").lower() == NOT_FOUND


def citation_report(answer, chunks):
    if is_abstain(answer):
        return "Citations: n/a (not in the documents)"
    cited = set(CITATION_RE.findall(answer))
    bad = sorted(cited - {c["label"] for c in chunks})
    if not cited:
        return "Citations: WARNING - no citations"
    if bad:
        return f"Citations: WARNING - not in retrieved context: {bad}"
    return f"Citations: OK - {len(cited)} chunk(s) cited, all retrieved"


# ==========================================================================
# Evaluation
# ==========================================================================

def matches(chunk, target):
    return chunk["source"] == target["source"] and target["contains"].lower() in chunk["text"].lower()


def score_case(case, top):
    targets = case["relevant"]
    found = sum(any(matches(c, t) for c in top) for t in targets)
    rank = next((i for i, c in enumerate(top, 1) if any(matches(c, t) for t in targets)), None)
    return found / len(targets), (1 / rank if rank else 0.0), rank


def check_golden(cases):
    """Every golden target must exist in every chunking, or the metric is meaningless."""
    problems = []
    for strategy in CHUNKERS:
        chunks = get_index(strategy).chunks
        for case in cases:
            for t in case["relevant"]:
                if not any(matches(c, t) for c in chunks):
                    problems.append(f"{case['id']} [{strategy}] no chunk contains {t}")
    if problems:
        sys.exit("Golden set errors:\n" + "\n".join(problems))


def evaluate(args):
    cases = json.loads(GOLDEN.read_text())
    check_golden(cases)
    types = sorted({c["type"] for c in cases})
    rows, details = [], []

    for name, cfg in STEPS:
        recalls, rrs, by_type = [], [], defaultdict(list)
        for case in cases:
            query, top = retrieve(case["question"], case.get("history"), cfg)
            recall, rr, rank = score_case(case, top)
            recalls.append(recall)
            rrs.append(rr)
            by_type[case["type"]].append(recall)
            details.append({"step": name, "id": case["id"], "question": case["question"],
                            "query": query, "recall": recall, "rank": rank,
                            "retrieved": [c["label"] for c in top]})
            if args.debug and recall < 1:
                print(f"  MISS {name[:2]} {case['id']} rank={rank} q={query!r} "
                      f"got={[c['label'] for c in top]}")
        rows.append((name, sum(recalls) / len(recalls), sum(rrs) / len(rrs),
                     {t: sum(v) / len(v) for t, v in by_type.items()}))

    counts = Counter(c["type"] for c in cases)
    header = (f"| Step | recall@{K} | MRR | Δ recall | "
              + " | ".join(f"{t} ({counts[t]})" for t in types) + " |")
    lines = [header, "|" + "---|" * (4 + len(types))]
    previous = None
    for name, recall, mrr, per_type in rows:
        delta = "" if previous is None else f"{recall - previous:+.3f}"
        lines.append(f"| {name} | {recall:.3f} | {mrr:.3f} | {delta} | "
                     + " | ".join(f"{per_type[t]:.2f}" for t in types) + " |")
        previous = recall
    table = "\n".join(lines)

    final_recall = rows[-1][1]
    verdict = (f"recall@{K} = {final_recall:.3f} -> "
               f"{'PASS' if final_recall >= 0.85 else 'FAIL'} (target >= 0.85)")
    print(f"\nABLATION  ({len(cases)} golden questions, recall@{K} and MRR@{K})\n")
    print(table)
    print("\n" + verdict)

    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / "ablation.md").write_text(
        f"# Ablation: {len(cases)} golden questions\n\n{table}\n\n{verdict}\n")
    with open(OUT_DIR / "eval_details.jsonl", "w") as f:
        for d in details:
            f.write(json.dumps(d) + "\n")
    print(f"Written: {OUT_DIR / 'ablation.md'}, {OUT_DIR / 'eval_details.jsonl'}")


JUDGE_RULES = """You grade a RAG answer for FAITHFULNESS to its context.
Faithful = every factual claim in the answer is supported by the context. Arithmetic counts as
supported if it is computed correctly from numbers in the context or question. A citation that
points to a chunk which does not support its claim makes the answer unfaithful.
Return ONLY a JSON object:
{"verdict": "faithful" | "unfaithful", "unsupported_claims": ["..."], "reason": "one sentence"}"""


def judge(question, chunks, answer):
    client, model = claude()
    message = client.messages.create(
        model=model, max_tokens=600, system=JUDGE_RULES,
        messages=[{"role": "user", "content":
                   f"CONTEXT:\n{build_context(chunks)}\n\nQUESTION: {question}\n\nANSWER:\n{answer}"}],
    )
    text = "".join(b.text for b in message.content if b.type == "text")
    found = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(found.group(0)) if found else {"verdict": "judge_error", "reason": text[:200]}
    except json.JSONDecodeError:
        return {"verdict": "judge_error", "reason": text[:200]}


def faithfulness(args):
    cases = json.loads(GOLDEN.read_text())[: args.limit]
    retrieved = [(case, retrieve(case["question"], case.get("history"))[1]) for case in cases]

    def work(item):
        case, chunks = item
        answer = generate(case["question"], chunks, case.get("history"))
        verdict = {"verdict": "abstained"} if is_abstain(answer) else judge(case["question"], chunks, answer)
        return {"id": case["id"], "question": case["question"], "answer": answer,
                "retrieved": [c["label"] for c in chunks], **verdict}

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(work, retrieved))

    OUT_DIR.mkdir(exist_ok=True)
    path = OUT_DIR / "faithfulness.jsonl"
    with open(path, "w") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    tally = Counter(r["verdict"] for r in results)
    answered = tally["faithful"] + tally["unfaithful"]
    print(f"\nFAITHFULNESS (judge: Claude, answers: GPT, {len(results)} golden questions)")
    print(f"  faithful    : {tally['faithful']}/{answered} answered "
          f"= {tally['faithful'] / max(answered, 1):.1%}")
    print(f"  unfaithful  : {tally['unfaithful']}")
    print(f"  abstained   : {tally['abstained']}  (said '{NOT_FOUND}' on an answerable question)")
    print(f"  judge errors: {tally['judge_error']}")
    for r in results:
        if r["verdict"] in ("unfaithful", "abstained", "judge_error"):
            print(f"\n  [{r['verdict']}] {r['id']} {r['question']}\n    answer: {r['answer'][:300]}")
            if r.get("unsupported_claims"):
                print(f"    unsupported: {r['unsupported_claims']}")
    print("\nMANUAL SPOT CHECK - read these 3 and decide if you agree with the judge:")
    for r in random.Random(7).sample(results, min(3, len(results))):
        print(f"\n  {r['id']} [{r['verdict']}] {r['question']}\n    {r['answer'][:400]}")
    print(f"\nAll answers + verdicts: {path}")


# ==========================================================================
# ask / chat
# ==========================================================================

def print_trace(trace):
    def show(title, items, n=8):
        print(f"  {title}")
        for score, c in items[:n]:
            print(f"    {score:8.4f}  {c['label']}")
    print("\n--- retrieval debug ---")
    print(f"  search query: {trace['query']!r}")
    if "dense" in trace:
        show("dense (cosine):", trace["dense"])
        show("bm25:", trace["bm25"])
        show("fused (RRF):", trace["fused"])
    if "reranked" in trace:
        show("reranked (cross-encoder):", trace["reranked"])
    print(f"  final top {K}:")
    for c in trace["final"]:
        score = "  pulled in" if c["score"] is None else f"{c['score']:8.4f}"
        note = f"   SUPERSEDED by {c['superseded_by']}" if c.get("superseded_by") else ""
        print(f"    {score}  {c['label']}  ({c.get('section') or ''}){note}")
    print("-----------------------\n")


def respond(question, history, debug):
    trace = {}
    _, chunks = retrieve(question, history, DEFAULT, trace)
    if debug:
        print_trace(trace)
    answer = generate(question, chunks, history)
    print(answer + "\n")
    print(citation_report(answer, chunks))
    return answer


def ask(args):
    respond(" ".join(args.question), None, args.debug)


def chat(args):
    print("Desk (advanced RAG). Commands: /reset, /exit\n")
    history = []
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.lower() in ("/exit", "exit"):
            break
        if question.lower() == "/reset":
            history = []
            print("History cleared.\n")
            continue
        print("\nDesk: ", end="")
        answer = respond(question, history, args.debug)
        print()
        history += [{"role": "user", "content": question},
                    {"role": "assistant", "content": answer}]


def main():
    parser = argparse.ArgumentParser(description="Challenge 5: advanced RAG, measured")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("ingest", help="chunk + embed (idempotent)").set_defaults(func=ingest)
    p = sub.add_parser("eval", help="ablation table over the golden set")
    p.add_argument("--debug", action="store_true", help="print every miss")
    p.set_defaults(func=evaluate)
    p = sub.add_parser("faithfulness", help="LLM-judged answer faithfulness")
    p.add_argument("--limit", type=int, default=None)
    p.set_defaults(func=faithfulness)
    p = sub.add_parser("ask", help="answer one question")
    p.add_argument("question", nargs="+")
    p.add_argument("--debug", action="store_true", help="show every retrieval stage + scores")
    p.set_defaults(func=ask)
    p = sub.add_parser("chat", help="multi-turn chat")
    p.add_argument("--debug", action="store_true")
    p.set_defaults(func=chat)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
