"""Challenge 3: field-level accuracy against the 15 hand labels.

Usage:  python accuracy.py                    # scores output/results.jsonl
        python accuracy.py --dir output/NAME  # scores another model's run

Emails that landed in needs_review count as wrong on every field.
Line-item descriptions are free text, so they are not scored; line items are
scored by count, SKUs, quantities and units (order-independent).
"""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def items_key(record, field):
    """Order-independent list of one line-item field ('-' stands in for null)."""
    return sorted("-" if i[field] is None else str(i[field]) for i in record["line_items"])


# field name -> function that pulls a comparable value out of a record
FIELDS = {
    "customer.name":       lambda r: (r["customer"]["name"] or "").strip().lower() or None,
    "customer.email":      lambda r: (r["customer"]["email"] or "").strip().lower() or None,
    "intent (primary)":    lambda r: r["intent"],
    "additional_intents":  lambda r: sorted(r["additional_intents"]),
    "order_ids":           lambda r: sorted(r["order_ids"]),
    "line_items.count":    lambda r: len(r["line_items"]),
    "line_items.sku":      lambda r: items_key(r, "sku"),
    "line_items.quantity": lambda r: items_key(r, "quantity"),
    "line_items.unit":     lambda r: items_key(r, "unit"),
    "requested_date":      lambda r: r["requested_date"],
    "urgency":             lambda r: r["urgency"],
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default=str(HERE / "output"))
    args = parser.parse_args()

    results_path = Path(args.dir) / "results.jsonl"
    labels = {k: v for k, v in json.loads((HERE / "labels.json").read_text()).items()
              if not k.startswith("_")}
    results = {}
    for line in results_path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        results[r["email_id"]] = r

    # ---- validation summary over ALL emails ------------------------------
    ok = sum(r["status"] == "ok" for r in results.values())
    review = sum(r["status"] == "needs_review" for r in results.values())
    print(f"Results file   : {results_path}")
    print(f"Schema-valid   : {ok}/{len(results)}   needs_review: {review}   "
          f"accounted for: {ok + review}/{len(results)}\n")

    # ---- field-level accuracy over the labelled emails ------------------
    correct = {f: 0 for f in FIELDS}
    mistakes = []
    for email_id, expected in labels.items():
        r = results.get(email_id)
        got = r["data"] if r and r["status"] == "ok" else None
        for field, get in FIELDS.items():
            want = get(expected)
            have = get(got) if got else "<needs_review/missing>"
            if want == have:
                correct[field] += 1
            else:
                mistakes.append((email_id, field, want, have))

    n = len(labels)
    print(f"FIELD-LEVEL ACCURACY  ({n} hand-labelled emails)")
    print("-" * 46)
    for field, c in correct.items():
        print(f"{field:<22} {c:>3}/{n}   {c / n:6.1%}")
    total = sum(correct.values())
    print("-" * 46)
    print(f"{'ALL FIELDS':<22} {total:>3}/{n * len(FIELDS)}  {total / (n * len(FIELDS)):6.1%}")

    perfect = n - len({m[0] for m in mistakes})
    print(f"Emails with every field right: {perfect}/{n}")

    if mistakes:
        print("\nMISMATCHES (expected -> got)")
        for email_id, field, want, have in mistakes:
            print(f"  {email_id}  {field:<20} {want!r} -> {have!r}")


if __name__ == "__main__":
    main()
