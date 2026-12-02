"""Challenge 4: Naive RAG over the policy documents.

Run from the Desk folder with the venv active:
    python challenge_04.py ingest               chunk -> embed -> store policies/ in Qdrant (idempotent)
    python challenge_04.py ask "question"       embed question -> top 4 chunks -> cited answer
    python challenge_04.py ask --debug "..."    also print retrieved chunks + similarity scores
    python challenge_04.py chat [--debug]       multi-turn chat (retrieval uses ONLY the latest message: naive)
    python challenge_04.py eval [--debug]       retrieval quality as numbers (hit@1, recall@4, MRR)
(./desk <command> is a shortcut for the same thing.)

Pieces:
  chunking    fixed-size token windows (500 tokens, 50 overlap) via tiktoken
  embeddings  BAAI/bge-small-en-v1.5, run locally with fastembed (384-dim, CPU)
  vector DB   Qdrant in local mode, stored in Desk/.desk_db (no server needed)
  generation  GPT deployment from .env, answering ONLY from the retrieved chunks
"""
import argparse
import hashlib
import json
import os
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # /home/dhivya/challenges
POLICY_DIR = ROOT / "seed" / "policies"
DB_DIR = Path(__file__).resolve().parent / ".desk_db"
COLLECTION = "policies"

CHUNK_TOKENS = 500
OVERLAP_TOKENS = 50
TOP_K = 4
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
EMBED_DIM = 384

NOT_FOUND = "not in the documents"
CITATION_RE = re.compile(r"\[([^\[\]\s#]+#\d+)\]")   # [03-warranty.md#1]


# --------------------------------------------------------------------------
# Shared helpers (heavy imports are lazy so `desk --help` is instant)
# --------------------------------------------------------------------------

_embedder = None


def embedder():
    global _embedder
    if _embedder is None:
        from fastembed import TextEmbedding
        _embedder = TextEmbedding(EMBED_MODEL)
    return _embedder


def vector_db():
    from qdrant_client import QdrantClient
    return QdrantClient(path=str(DB_DIR))


def gpt():
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv(ROOT / ".env")
    client = OpenAI(
        base_url=f"{os.environ['FOUNDRY_RESOURCE_ENDPOINT'].rstrip('/')}/openai/v1/",
        api_key=os.environ["FOUNDRY_API_KEY"],
        timeout=120,
        max_retries=6,
    )
    return client, os.environ["GPT_DEPLOYMENT"]


# --------------------------------------------------------------------------
# 1. Chunk
# --------------------------------------------------------------------------

def chunk_text(text: str) -> list[str]:
    """Fixed-size token windows: 500 tokens each, consecutive chunks share 50 tokens."""
    import tiktoken
    enc = tiktoken.get_encoding("cl100k_base")
    tokens = enc.encode(text)
    step = CHUNK_TOKENS - OVERLAP_TOKENS
    chunks = []
    for start in range(0, max(len(tokens), 1), step):
        chunks.append(enc.decode(tokens[start:start + CHUNK_TOKENS]))
        if start + CHUNK_TOKENS >= len(tokens):
            break
    return chunks


def build_chunks() -> list[dict]:
    """All policy files -> list of chunk records with a stable id and citation label."""
    records = []
    for path in sorted(POLICY_DIR.glob("*.md")):
        for n, text in enumerate(chunk_text(path.read_text(encoding="utf-8")), start=1):
            label = f"{path.name}#{n}"
            records.append({
                # Same file + same chunk number -> same id, so re-ingest overwrites
                # instead of duplicating.
                "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"desk/{label}")),
                "citation": label,
                "source": path.name,
                "chunk": n,
                "text": text,
                # Changes if the text or the embedding model changes -> re-embed.
                "hash": hashlib.sha256(f"{EMBED_MODEL}\n{text}".encode()).hexdigest(),
            })
    return records


# --------------------------------------------------------------------------
# 2. Embed + store   (desk ingest)
# --------------------------------------------------------------------------

def ingest(_args):
    from qdrant_client.models import Distance, PointIdsList, PointStruct, VectorParams

    records = build_chunks()
    db = vector_db()
    if not db.collection_exists(COLLECTION):
        db.create_collection(COLLECTION, vectors_config=VectorParams(size=EMBED_DIM,
                                                                     distance=Distance.COSINE))

    # What is already stored? (id -> content hash)
    existing = {}
    offset = None
    while True:
        points, offset = db.scroll(COLLECTION, limit=256, offset=offset, with_payload=["hash"])
        existing.update({str(p.id): p.payload.get("hash") for p in points})
        if offset is None:
            break

    changed = [r for r in records if existing.get(r["id"]) != r["hash"]]
    unchanged = len(records) - len(changed)

    if changed:
        vectors = list(embedder().passage_embed([r["text"] for r in changed]))
        db.upsert(COLLECTION, points=[
            PointStruct(id=r["id"], vector=v.tolist(),
                        payload={k: r[k] for k in ("citation", "source", "chunk", "text", "hash")})
            for r, v in zip(changed, vectors)
        ])

    # Chunks that no longer exist (file deleted or shortened) are removed.
    current_ids = {r["id"] for r in records}
    stale = [i for i in existing if i not in current_ids]
    if stale:
        db.delete(COLLECTION, points_selector=PointIdsList(points=stale))

    total = db.count(COLLECTION).count
    files = len({r["source"] for r in records})
    print(f"Files                : {files} in {POLICY_DIR}")
    print(f"Chunks               : {len(records)}  ({CHUNK_TOKENS} tokens, {OVERLAP_TOKENS} overlap)")
    print(f"Embedded / upserted  : {len(changed)} new or changed")
    print(f"Skipped (unchanged)  : {unchanged}")
    print(f"Removed (stale)      : {len(stale)}")
    print(f"Points in collection : {total}  "
          f"({'OK, no duplicates' if total == len(records) else 'MISMATCH'})")


# --------------------------------------------------------------------------
# 3. Retrieve
# --------------------------------------------------------------------------

def retrieve(question: str, k: int = TOP_K) -> list[dict]:
    db = vector_db()
    if not db.collection_exists(COLLECTION) or db.count(COLLECTION).count == 0:
        sys.exit("The vector database is empty. Run:  desk ingest")
    query_vector = next(iter(embedder().query_embed(question))).tolist()
    hits = db.query_points(COLLECTION, query=query_vector, limit=k, with_payload=True).points
    return [{"score": h.score, **h.payload} for h in hits]


def print_debug(chunks: list[dict]):
    print("\n--- retrieved chunks (cosine similarity) ---")
    for rank, c in enumerate(chunks, start=1):
        preview = " ".join(c["text"].split())[:110]
        print(f"{rank}. {c['score']:.3f}  [{c['citation']}]  {preview}...")
    print("--------------------------------------------\n")


# --------------------------------------------------------------------------
# 4. Generate with citations
# --------------------------------------------------------------------------

INSTRUCTIONS = f"""You answer questions about Mainspring Supply's policies.
Use ONLY the context chunks below. Do not use outside knowledge and do not guess.
- Every sentence that states a fact must end with the citation of the chunk it came from,
  written exactly as the chunk's label in square brackets, e.g. [03-warranty.md#1].
  One label per bracket; for two sources write [a.md#1] [b.md#1].
- Only use labels that appear in the context.
- If the context does not contain the answer, reply with exactly: {NOT_FOUND}
"""


def build_context(chunks: list[dict]) -> str:
    return "\n\n".join(f"[{c['citation']}]\n{c['text'].strip()}" for c in chunks)


def answer(question: str, chunks: list[dict], history: list[dict] | None = None) -> str:
    client, model = gpt()
    prompt = f"Context:\n{build_context(chunks)}\n\nQuestion: {question}"
    response = client.responses.create(
        model=model,
        instructions=INSTRUCTIONS,
        input=[*(history or []), {"role": "user", "content": prompt}],
    )
    return response.output_text.strip()


def check_citations(reply: str, chunks: list[dict]) -> str:
    """Every cited label must be one of the retrieved chunks."""
    if reply.strip().rstrip(".").lower() == NOT_FOUND:
        return "Citations: n/a (answer not in the documents)"
    cited = CITATION_RE.findall(reply)
    retrieved = {c["citation"] for c in chunks}
    invalid = sorted(set(cited) - retrieved)
    if not cited:
        return "Citations: WARNING - the answer has no citations"
    if invalid:
        return f"Citations: WARNING - cites chunks that were not retrieved: {invalid}"
    return f"Citations: OK - {len(set(cited))} chunk(s) cited, all from the retrieved context"


def show_answer(question, chunks, reply):
    print(reply)
    print()
    print(check_citations(reply, chunks))
    cited = set(CITATION_RE.findall(reply))
    for c in chunks:
        if c["citation"] in cited:
            print(f"  [{c['citation']}]  {POLICY_DIR / c['source']}")


def ask(args):
    question = " ".join(args.question)
    chunks = retrieve(question)
    if args.debug:
        print_debug(chunks)
    show_answer(question, chunks, answer(question, chunks))


def chat(args):
    """Multi-turn chat. The model sees the history, but retrieval embeds only the
    latest message -- deliberately naive, so vague follow-ups show the weakness."""
    print("Desk policy chat. Commands: /reset, /exit\n")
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
        chunks = retrieve(question)
        if args.debug:
            print_debug(chunks)
        reply = answer(question, chunks, history)
        print("\nDesk: ", end="")
        show_answer(question, chunks, reply)
        print()
        history += [{"role": "user", "content": question},
                    {"role": "assistant", "content": reply}]


# --------------------------------------------------------------------------
# 5. Retrieval evaluation  (desk eval)
# --------------------------------------------------------------------------

def evaluate(args):
    """Retrieval-only metrics over a labelled question set (no LLM calls).
    hit@1    : the best chunk is a correct source
    recall@4 : a correct source is anywhere in the top 4 (what the model gets to see)
    MRR      : mean of 1/rank of the first correct chunk (0 if not in top 4)"""
    cases = json.loads((Path(__file__).resolve().parent / "rag_eval.json").read_text())
    hit1 = hit4 = rr_total = 0.0
    misses = []
    print(f"{'rank':>4}  {'top-1 score':>11}  question")
    for case in cases:
        chunks = retrieve(case["question"])
        sources = [c["source"] for c in chunks]
        rank = next((i for i, s in enumerate(sources, 1) if s in case["expected"]), None)
        hit1 += rank == 1
        hit4 += rank is not None
        rr_total += 1 / rank if rank else 0
        print(f"{rank or '-':>4}  {chunks[0]['score']:>11.3f}  {case['question']}")
        if args.debug or rank != 1:
            print(f"        expected {case['expected']}  got {sources}")
        if rank is None:
            misses.append(case["question"])
    n = len(cases)
    print("\n" + "-" * 40)
    print(f"Questions  : {n}   (corpus: {vector_db().count(COLLECTION).count} chunks)")
    print(f"hit@1      : {hit1 / n:.1%}")
    print(f"recall@{TOP_K}   : {hit4 / n:.1%}")
    print(f"MRR        : {rr_total / n:.3f}")
    if misses:
        print("Not retrieved at all:")
        for q in misses:
            print(f"  - {q}")


# --------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(prog="desk", description="Challenge 4: naive RAG over policies/")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ingest", help="chunk, embed and store policies/ (idempotent)").set_defaults(func=ingest)

    p_ask = sub.add_parser("ask", help="answer one question with citations")
    p_ask.add_argument("question", nargs="+")
    p_ask.add_argument("--debug", action="store_true", help="print retrieved chunks and scores")
    p_ask.set_defaults(func=ask)

    p_chat = sub.add_parser("chat", help="multi-turn chat over the policies")
    p_chat.add_argument("--debug", action="store_true")
    p_chat.set_defaults(func=chat)

    p_eval = sub.add_parser("eval", help="measure retrieval quality (hit@1, recall@4, MRR)")
    p_eval.add_argument("--debug", action="store_true")
    p_eval.set_defaults(func=evaluate)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
