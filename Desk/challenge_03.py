"""Challenge 3: prose -> data that validates against a schema, every time.

For every email in seed/emails:
  1. call the model in strict JSON-schema (structured-output) mode
  2. validate the reply with the OrderRequest Pydantic model
  3. on failure, re-prompt WITH the validation error (max 2 repair attempts)
  4. still failing -> needs_review pile

Writes  Desk/output/results.jsonl       (one line per email, status ok | needs_review)
        Desk/output/needs_review.jsonl  (only the failures, with errors + last raw reply)

Usage:  python challenge_03.py                 # all 30 emails, GPT_DEPLOYMENT model
        python challenge_03.py --model NAME    # another deployment (writes output/NAME/)
        python challenge_03.py --limit 5       # quick test on the first 5 emails
"""
import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import ValidationError

from schema import OrderRequest, strict_json_schema

ROOT = Path(__file__).resolve().parents[1]           # /home/dhivya/challenges
EMAIL_FOLDER = ROOT / "seed" / "emails"
OUTPUT_FOLDER = Path(__file__).resolve().parent / "output"
MAX_REPAIRS = 2

load_dotenv(ROOT / ".env")

client = OpenAI(
    base_url=f"{os.environ['FOUNDRY_RESOURCE_ENDPOINT'].rstrip('/')}/openai/v1/",
    api_key=os.environ["FOUNDRY_API_KEY"],
    timeout=120,
    max_retries=6,  # network/5xx retries are the SDK's job; schema repairs are ours
)

# Cost per 1M tokens (set in .env; 0 = unknown)
INPUT_COST = float(os.getenv("INPUT_COST_PER_1M") or 0)
OUTPUT_COST = float(os.getenv("OUTPUT_COST_PER_1M") or 0)

INSTRUCTIONS = """You extract structured order data from customer emails for Mainspring Supply,
an industrial parts distributor. Fill the OrderRequest schema exactly as its field descriptions say.
Rules:
- Use only information written in the email. Never invent SKUs, order numbers, names or dates.
- A product described in words gets sku=null and the customer's words in description.
- Record every intent: the primary one in `intent` (priority complaint > return > order > status > other),
  all others in `additional_intents`.
- Quantities are integers or null; never words."""

# Strict structured-output format, generated from the Pydantic model
RESPONSE_FORMAT = {
    "type": "json_schema",
    "name": "OrderRequest",
    "schema": strict_json_schema(),
    "strict": True,
}


def format_errors(error: ValidationError) -> str:
    """Short, model-readable list of validation errors."""
    lines = []
    for e in error.errors():
        where = ".".join(str(p) for p in e["loc"]) or "(root)"
        lines.append(f"- {where}: {e['msg']}")
    return "\n".join(lines)


def extract(email_id: str, email_text: str, model: str) -> dict:
    """One email -> validated OrderRequest, with up to MAX_REPAIRS repair attempts."""
    conversation = [{"role": "user", "content": f"Email ID: {email_id}\n\n{email_text}"}]
    usage = {"input_tokens": 0, "output_tokens": 0}
    errors = []
    raw = ""
    start = time.perf_counter()

    for attempt in range(1, MAX_REPAIRS + 2):  # 1 first try + 2 repairs
        try:
            response = client.responses.create(
                model=model,
                instructions=INSTRUCTIONS,
                input=conversation,
                text={"format": RESPONSE_FORMAT},
            )
        except Exception as api_error:  # SDK already retried; give up on this email
            errors.append(f"attempt {attempt}: API error: {api_error}")
            break

        if response.usage:
            usage["input_tokens"] += response.usage.input_tokens
            usage["output_tokens"] += response.usage.output_tokens
        raw = response.output_text or ""

        try:
            data = OrderRequest.model_validate_json(raw)  # parse + validate in one step
            return {
                "email_id": email_id,
                "status": "ok",
                "attempts": attempt,
                "data": data.model_dump(),
                "errors": errors,          # earlier failed attempts, if any were repaired
                "usage": usage,
                "latency_s": round(time.perf_counter() - start, 2),
            }
        except ValidationError as error:
            message = format_errors(error)
            errors.append(f"attempt {attempt}:\n{message}")
            # Repair: show the model its own reply and exactly what was wrong
            conversation += [
                {"role": "assistant", "content": raw or "(empty reply)"},
                {"role": "user", "content":
                    f"Your JSON failed validation:\n{message}\n"
                    "Return a corrected JSON object for the same email."},
            ]

    return {
        "email_id": email_id,
        "status": "needs_review",
        "attempts": len(errors),
        "data": None,
        "errors": errors,
        "last_output": raw,
        "usage": usage,
        "latency_s": round(time.perf_counter() - start, 2),
    }


def main():
    parser = argparse.ArgumentParser(description="Challenge 3: schema-validated extraction")
    parser.add_argument("--model", default=os.environ["GPT_DEPLOYMENT"])
    parser.add_argument("--limit", type=int, default=None, help="only the first N emails")
    args = parser.parse_args()

    out_dir = OUTPUT_FOLDER if args.model == os.environ["GPT_DEPLOYMENT"] else OUTPUT_FOLDER / args.model
    out_dir.mkdir(parents=True, exist_ok=True)

    email_files = sorted(EMAIL_FOLDER.glob("email_*.txt"))[: args.limit]
    print(f"Extracting {len(email_files)} emails with model '{args.model}' ...\n")

    def work(path):
        return extract(path.stem, path.read_text(encoding="utf-8"), args.model)

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(work, email_files))  # keeps file order

    with open(out_dir / "results.jsonl", "w", encoding="utf-8") as all_file, \
         open(out_dir / "needs_review.jsonl", "w", encoding="utf-8") as review_file:
        for r in results:
            line = json.dumps(r, ensure_ascii=False) + "\n"
            all_file.write(line)
            if r["status"] == "needs_review":
                review_file.write(line)

    # ---- summary -------------------------------------------------------
    for r in results:
        d = r["data"]
        if d:
            intents = "+".join([d["intent"], *d["additional_intents"]])
            print(f"  {r['email_id']}  ok  attempts={r['attempts']}  {intents:<28} "
                  f"items={len(d['line_items'])}  conf={d['confidence']:.2f}")
        else:
            print(f"  {r['email_id']}  NEEDS_REVIEW  {r['errors'][-1].splitlines()[-1]}")

    ok = sum(r["status"] == "ok" for r in results)
    repaired = sum(r["status"] == "ok" and r["attempts"] > 1 for r in results)
    review = len(results) - ok
    tokens_in = sum(r["usage"]["input_tokens"] for r in results)
    tokens_out = sum(r["usage"]["output_tokens"] for r in results)
    cost = tokens_in / 1e6 * INPUT_COST + tokens_out / 1e6 * OUTPUT_COST

    print("\n" + "-" * 50)
    print(f"Emails processed     : {len(results)}")
    print(f"Valid (schema OK)    : {ok}  (of which repaired: {repaired})")
    print(f"needs_review         : {review}")
    print(f"Accounted for        : {ok + review}/{len(results)} "
          f"({'100%' if ok + review == len(results) else 'MISSING'})")
    print(f"Tokens in / out      : {tokens_in} / {tokens_out}  "
          f"(avg {(tokens_in + tokens_out) / max(len(results), 1):.0f} per email)")
    if INPUT_COST or OUTPUT_COST:
        print(f"Cost                 : ${cost:.4f}  (${cost / max(len(results), 1):.5f} per email)")
    else:
        print("Cost                 : set INPUT_COST_PER_1M / OUTPUT_COST_PER_1M in .env")
    print(f"Written              : {out_dir / 'results.jsonl'}")
    print(f"                       {out_dir / 'needs_review.jsonl'}")


if __name__ == "__main__":
    main()
