"""Challenge 3 break-it: check the SKUs the model filled in against catalog.csv.

Run after challenge_03.py:
    python check_skus.py
"""
import csv
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMAILS = HERE.parent / "seed" / "emails"
CATALOG = HERE.parent / "seed" / "catalog.csv"
RESULTS = HERE / "output" / "results.jsonl"
SKU_IN_TEXT = re.compile(r"MS-[A-Z]{3}[0-9]{4}")

catalog = {row["sku"] for row in csv.DictReader(open(CATALOG, encoding="utf-8"))}

# 1. Emails that describe products in words (no SKU written anywhere in the email)
print("Emails with no SKU written (products described in words):")
word_emails = []
for path in sorted(EMAILS.glob("email_*.txt")):
    if not SKU_IN_TEXT.search(path.read_text(encoding="utf-8")):
        word_emails.append(path.stem)
print("  " + ", ".join(word_emails))

# 2. Every SKU the model filled in, checked against the catalog and the email text
print("\nLine items extracted by the model:")
filled = not_in_catalog = not_in_email = 0
for line in open(RESULTS, encoding="utf-8"):
    record = json.loads(line)
    if not record["data"]:
        continue
    text = (EMAILS / f"{record['email_id']}.txt").read_text(encoding="utf-8")
    for item in record["data"]["line_items"]:
        sku = item["sku"]
        if sku is None:
            print(f"  {record['email_id']}  sku=None         description: {item['description']}")
            continue
        filled += 1
        exists = sku in catalog
        written = sku in text
        not_in_catalog += not exists
        not_in_email += not written
        flag = "" if exists and written else "   <-- CHECK"
        print(f"  {record['email_id']}  sku={sku:<11}  in_catalog={exists!s:<5}  "
              f"written_in_email={written!s:<5}{flag}")

print("\n" + "-" * 50)
print(f"SKUs filled in by the model     : {filled}")
print(f"SKUs NOT in catalog.csv         : {not_in_catalog}")
print(f"SKUs not written in the email   : {not_in_email}  (model guessed from a description)")
