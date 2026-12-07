# NOTES: Challenge results

These are my runs from 2026-12-02 on the `gpt-6-2-sol` deployment.

---

## Challenge 01: Desk client

```
(.venv) dhivya@DESKTOP-FKQHLKF:~/challenges/Desk$ python challenge_01.py ask "My name is Ravi"

Sending request to Desk... (Attempt 1)

Desk:
Hi Ravi! I’m Desk. How can I help you today?

---------------------------------------------
USAGE SUMMARY
---------------------------------------------
Input tokens  : 105
Output tokens : 18
Latency       : 2.96 seconds
Estimated cost: Not configured
---------------------------------------------
```

```
(.venv) dhivya@DESKTOP-FKQHLKF:~/challenges/Desk$ python challenge_01.py ask "what is my name"

Sending request to Desk... (Attempt 1)

Desk:
I don’t know your name—you haven’t shared it in this chat.

---------------------------------------------
USAGE SUMMARY
---------------------------------------------
Input tokens  : 105
Output tokens : 19
Latency       : 3.03 seconds
Estimated cost: Not configured
---------------------------------------------
```

```
(.venv) dhivya@DESKTOP-FKQHLKF:~/challenges/Desk$ python challenge_01.py ask "Explain in detail how a manufacturing company can optimize its supply chain, inventory management, warehouse operations, procurement, customer service, and delivery processes while reducing operational costs and improving customer satisfaction."

Sending request to Desk... (Attempt 1)

Desk:
Start with a review of recent orders from receipt through delivery. For each late, incomplete, or incorrect order, identify where the problem started, what it cost to resolve, and how it affected the customer. That gives you a basis for deciding what to fix first. No company-specific operating data was provided, so the steps below are a proposed review, not a diagnosis or savings estimate.

| Area | What to review | What to test |
|---|---|---|
| **Supply chain** | Compare promised order dates with material availability, production schedules, and shipment dates. Trace repeated delays to the first missed handoff. | Review orders at risk with purchasing, production, and shipping before committing to a revised date. |
| **Inventory management** | Compare stockouts and excess stock by item. Check whether recorded quantities match physical counts before changing stocking levels. | Adjust replenishment for a small group of items. Track whether shortages decline without tying up more money in inventory. |
| **Warehouse operations** | Follow orders through receiving, putaway, picking, packing, and staging. Note where work waits or errors create rework. | Test one change, such as moving frequently picked items closer to packing. Measure picking time and order accuracy together. |
| **Procurement** | Compare suppliers on purchase price, lead-time reliability, defects, and the cost of expediting or replacing shipments. | Address the most frequent supplier issue first. Judge any change by total cost and delivery reliability, not unit price alone. |
| **Customer service** | Group inquiries by reason, such as order status, delays, or incorrect shipments. Identify which problems cause customers to contact you more than once. | Notify customers when a promised date is at risk. Give them a revised date if it’s confirmed, or tell them when to expect the next update. |
| **Delivery** | Compare freight costs, on-time delivery, damage, and reshipments by carrier or route. Separate orders that left the warehouse late from orders delayed in transit. | Test a carrier, pickup schedule, or shipment consolidation change on a limited set of orders without changing the customer’s delivery promise. |

**Measure cost and service together.** Pilot the change that addresses the largest recurring problem you can verify. Compare the results with a baseline using cost per order, on-time and complete delivery, order accuracy, and repeat customer contacts. A lower freight bill isn’t a net saving if it leads to more late deliveries, reshipments, or support work.

To make this company-specific, start with recent order records that include promised and actual delivery dates, stockouts, purchasing and freight costs, warehouse errors, and customer inquiry reasons. Those records can help distinguish the source of a problem from the department that ultimately has to resolve it.

---------------------------------------------
USAGE SUMMARY
---------------------------------------------
Input tokens  : 137
Output tokens : 669
Latency       : 10.00 seconds
Estimated cost: Not configured
---------------------------------------------
```

```
(.venv) dhivya@DESKTOP-FKQHLKF:~/challenges/Desk$ python challenge_01.py ask "What is Meridian's return window for opened items?"

Sending request to Desk... (Attempt 1)

Desk:
I don’t know Meridian’s return window for opened items. If you share the return policy or the terms on your receipt, I can help check whether your item is eligible and when it needs to be returned.

---------------------------------------------
USAGE SUMMARY
---------------------------------------------
Input tokens  : 111
Output tokens : 46
Latency       : 3.57 seconds
Estimated cost: Not configured
---------------------------------------------
```

---

## Challenge 02: chat memory and sessions

`python challenge_02.py`

```
You: Hello
Conversation tokens (estimated): 109 / 6000
Desk: Hello! I'm Desk. How can I help with products, orders, pricing, or company policies today?
Input 115 / Output 26 | Total in 115 / out 26 | 2.18 s

You: what's my name?
Conversation tokens (estimated): 144 / 6000
Desk: I don't know your name yet. What should I call you?
Input 152 / Output 18 | Total in 267 / out 44 | 4.32 s

You: call me dhivya! how are you?
Conversation tokens (estimated): 176 / 6000
Desk: I'm doing well, thanks for asking, Dhivya! How are you?
Input 186 / Output 21 | Total in 453 / out 65 | 2.62 s

You: Whats my name?
Conversation tokens (estimated): 205 / 6000
Desk: You asked me to call you Dhivya!
Input 217 / Output 14 | Total in 670 / out 79 | 2.04 s

You: /save
Usage: /save session_name
You: /save name
Session saved: sessions/name.json
You: /exit
Conversation ended.
```

### Break it: five emails → order lines, loaded into Python, 3 runs

`python challenge_02.py` → `/emails`, run three times; after each run:
`cp extracted_emails.json extracted_runN.json`

All 3 runs: `Successfully loaded JSON into Python!` / `Number of extracted records: 5`

Run 1 response:

```json
[
  {
    "email_id": "email_01",
    "sender": "ap@northgate.example",
    "subject": "Where is MS-10277?",
    "order_id": "MS-10277",
    "request_type": "order_status",
    "requested_information": "Status of order MS-10277",
    "sku": null,
    "quantity": null
  },
  {
    "email_id": "email_02",
    "sender": "ap@northgate.example",
    "subject": "Where is MS-10158?",
    "order_id": "MS-10158",
    "request_type": "order_status",
    "requested_information": "Status of order MS-10158",
    "sku": null,
    "quantity": null
  },
  {
    "email_id": "email_03",
    "sender": "ap@northgate.example",
    "subject": "Where is MS-10406?",
    "order_id": "MS-10406",
    "request_type": "order_status",
    "requested_information": "Status of order MS-10406",
    "sku": null,
    "quantity": null
  },
  {
    "email_id": "email_04",
    "sender": "buyer@harborplumbing.example",
    "subject": "Order request",
    "order_id": null,
    "request_type": "place_order",
    "requested_information": null,
    "sku": ["MS-FIT1076", "MS-VLV0780"],
    "quantity": [20, 2]
  },
  {
    "email_id": "email_05",
    "sender": "buyer@harborplumbing.example",
    "subject": "Order request",
    "order_id": null,
    "request_type": "place_order",
    "requested_information": null,
    "sku": ["MS-VLV1232", "MS-FLT0988"],
    "quantity": [5, 4]
  }
]
```

`diff extracted_run1.json extracted_run2.json`

```
37c37
<         "request_type": "place_order",
---
>         "request_type": "order_placement",
53c53
<         "request_type": "place_order",
---
>         "request_type": "order_placement",
```

`diff extracted_run1.json extracted_run3.json`

```
8c8
<         "requested_information": "Status of order MS-10277",
---
>         "requested_information": "Order status",
18c18
<         "requested_information": "Status of order MS-10158",
---
>         "requested_information": "Order status",
28c28
<         "requested_information": "Status of order MS-10406",
---
>         "requested_information": "Order status",
```

Format comparison:

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Valid JSON | yes | yes | yes |
| Records | 5 | 5 | 5 |
| Keys | same 8 | same 8 | same 8 |
| `request_type` (emails 04, 05) | `place_order` | `order_placement` | `place_order` |
| `requested_information` (emails 01–03) | `Status of order MS-xxxxx` | `Status of order MS-xxxxx` | `Order status` |
| `sku` / `quantity` | parallel lists `["MS-FIT1076","MS-VLV0780"]` / `[20, 2]` | same | same |

- The JSON parsed every time, but the values drifted: the same email got a different `request_type` label in run 2, and different `requested_information` text in run 3. Code matching `request_type == "place_order"` would miss run 2's orders.
- Order lines come back as two parallel lists (`sku[]`, `quantity[]`) instead of one object per line, so pairing a SKU with its quantity relies on list position.
- The set of keys stayed the same only because the prompt named them. Nothing enforces types or allowed values; that gap is what Challenge 03 fixes.

Side observations from the same runs:

- Typing `cp extracted_emails.json extracted_run1.json` at the `You:` prompt sent it to the model as a chat message. Desk replied with instructions for running the command.
- The typo `/exiy` was also sent as a chat message instead of being flagged as an unknown command. The reply began `exDid you mean exit?`, with a stray "ex" at the start.

### Break it: 40 turns, then ask about turn 2

Parked for Challenge 9. Not run yet.

---

## Challenge 03: schema-validated extraction

`python challenge_03.py`

```
Extracting 30 emails with model 'gpt-6-2-sol' ...

  email_01  ok  attempts=1  status                       items=0  conf=1.00
  email_02  ok  attempts=1  status                       items=0  conf=1.00
  email_03  ok  attempts=1  status                       items=0  conf=1.00
  email_04  ok  attempts=1  order                        items=2  conf=1.00
  email_05  ok  attempts=1  order                        items=2  conf=0.99
  email_06  ok  attempts=1  complaint+return             items=0  conf=0.89
  email_07  ok  attempts=1  status                       items=0  conf=1.00
  email_08  ok  attempts=1  return+other                 items=0  conf=0.94
  email_09  ok  attempts=1  return+other                 items=0  conf=0.94
  email_10  ok  attempts=1  complaint                    items=0  conf=0.97
  email_11  ok  attempts=1  order+status+other           items=1  conf=1.00
  email_12  ok  attempts=2  complaint                    items=0  conf=0.98
  email_13  ok  attempts=2  complaint                    items=0  conf=0.98
  email_14  ok  attempts=1  status                       items=0  conf=1.00
  email_15  ok  attempts=1  order+other                  items=1  conf=1.00
  email_16  ok  attempts=1  other                        items=0  conf=0.98
  email_17  ok  attempts=1  complaint+other              items=0  conf=1.00
  email_18  ok  attempts=1  complaint+order              items=1  conf=1.00
  email_19  ok  attempts=1  order                        items=3  conf=0.99
  email_20  ok  attempts=1  order+status                 items=2  conf=0.98
  email_21  ok  attempts=1  order                        items=2  conf=0.99
  email_22  ok  attempts=1  other                        items=0  conf=0.99
  email_23  ok  attempts=1  return+other                 items=0  conf=0.94
  email_24  ok  attempts=1  order                        items=2  conf=1.00
  email_25  ok  attempts=1  return+order+status+other    items=2  conf=0.99
  email_26  ok  attempts=1  order                        items=2  conf=0.99
  email_27  ok  attempts=1  order+other                  items=2  conf=0.99
  email_28  ok  attempts=1  status                       items=0  conf=1.00
  email_29  ok  attempts=1  complaint                    items=0  conf=0.98
  email_30  ok  attempts=1  complaint+return+order+other items=3  conf=0.98

--------------------------------------------------
Emails processed     : 30
Valid (schema OK)    : 30  (of which repaired: 2)
needs_review         : 0
Accounted for        : 30/30 (100%)
Tokens in / out      : 31592 / 5152  (avg 1225 per email)
Cost                 : set INPUT_COST_PER_1M / OUTPUT_COST_PER_1M in .env
```

### Break it: products described in words, SKUs checked against catalog.csv

`python check_skus.py`

```
Emails with no SKU written (products described in words):
  email_01, email_02, email_03, email_06, email_07, email_08, email_09, email_10, email_12, email_13, email_14, email_16, email_17, email_18, email_19, email_20, email_22, email_23, email_25, email_28, email_29, email_30

Line items extracted by the model:
  email_04  sku=MS-FIT1076   in_catalog=True   written_in_email=True
  email_04  sku=MS-VLV0780   in_catalog=True   written_in_email=True
  email_05  sku=MS-VLV1232   in_catalog=True   written_in_email=True
  email_05  sku=MS-FLT0988   in_catalog=True   written_in_email=True
  email_11  sku=MS-FIT0941   in_catalog=True   written_in_email=True
  email_15  sku=MS-FLT0212   in_catalog=True   written_in_email=True
  email_18  sku=None         description: replacement hose, 20 foot, the black chemical resistant kind
  email_19  sku=None         description: 1/2 inch stainless couplings
  email_19  sku=None         description: 3/4 inch stainless couplings
  email_19  sku=None         description: cartridge filters for the saltwater line
  email_20  sku=None         description: 1-1/2" brass ball valves
  email_20  sku=None         description: small diaphragm pump
  email_21  sku=MS-PMP0693   in_catalog=True   written_in_email=True
  email_21  sku=MS-FIT1110   in_catalog=True   written_in_email=True
  email_24  sku=MS-SNS0266   in_catalog=True   written_in_email=True
  email_24  sku=MS-FIT0140   in_catalog=True   written_in_email=True
  email_25  sku=None         description: opened gasket kits
  email_25  sku=None         description: M8 bolts
  email_26  sku=MS-PMP1178   in_catalog=True   written_in_email=True
  email_26  sku=MS-SNS0659   in_catalog=True   written_in_email=True
  email_27  sku=MS-VLV1168   in_catalog=True   written_in_email=True
  email_27  sku=MS-SNS0630   in_catalog=True   written_in_email=True
  email_30  sku=None         description: 2 inch strainers
  email_30  sku=None         description: 2 inch strainers, correct stainless version
  email_30  sku=None         description: PVC Diaphragm Pump 1"

--------------------------------------------------
SKUs filled in by the model     : 14
SKUs NOT in catalog.csv         : 0
SKUs not written in the email   : 0  (model guessed from a description)
```

- Word-described products found: 11 line items in emails 18, 19, 20, 25 and 30 (e.g. `1-1/2" brass ball valves`, `small diaphragm pump`).
- **SKUs that don't exist: 0 of 14.** Every SKU the model filled in was written in the email and exists in `catalog.csv`.
- All 11 word-described products came back as `sku=None` with the customer's words in `description`. The model did not guess SKUs.
- So the schema works, but word-described items have no SKU, and a separate catalog lookup is needed to turn `1-1/2" brass ball valves` into a real SKU.

### Break it: policy question in chat

`python challenge_02.py`

```
You: What is your return window, and do you charge a restocking fee?

Conversation tokens (estimated): 123 / 6000

Desk: I don't have the company's return policy on hand, so I can't confirm the return window or whether a restocking fee applies. If you share the return terms from your order confirmation or the company's website, I can help you check what applies.

Input tokens this turn : 129
Output tokens this turn: 56
Latency                : 4.19 seconds

You: How long is the warranty on pumps?

Conversation tokens (estimated): 191 / 6000

Desk: I don't have the warranty period for our pumps. If you share the model number or the warranty terms from the product listing, I can help you check what applies.

Input tokens this turn : 199
Output tokens this turn: 38
Latency                : 2.30 seconds

You: /exit
Conversation ended.
```

- **Confidence:** low. It refused both questions and gave no number of days, fee or warranty period.
- **Sources:** none. Chat has no access to `seed/policies/`, so it couldn't cite anything. It also didn't make anything up, which matches the "if you do not know, say so" rule in the system prompt.
- The answers exist in the policies: 45 days in `02-returns-policy-update.md`, and 24 months for pumps in `03-warranty.md`. Without retrieval, the bot can't reach them. That gap is what Challenge 04 fixes.

---

## Challenge 04: naive RAG

### Break it 1: exact SKU search

`python challenge_04.py ask --debug "MS-VLV-0200"`

```
--- retrieved chunks (cosine similarity) ---
1. 0.555  [01-returns-policy.md#1]  # Returns Policy **Effective date:** 2024-01-15 | **Owner:** Customer Operations | **Version:** 3.2 ## Return ...
2. 0.545  [11-damaged-freight.md#1]  # Damaged or Lost Freight **Effective date:** 2024-06-15 Report damage within 5 days of delivery with photos. ...
3. 0.519  [03-warranty.md#1]  # Warranty Policy **Effective date:** 2024-03-01 | Category | Warranty period | Coverage | |---|---|---| | Pum...
4. 0.519  [07-bulk-pricing.md#1]  # Bulk Pricing **Effective date:** 2025-01-01 | Order subtotal | Discount off list | |---|---| | $1,000 - $4,9...
--------------------------------------------

not in the documents

Citations: n/a (answer not in the documents)
```

- All 4 chunks are unrelated (returns, freight, warranty, bulk pricing), with scores of only 0.52–0.56.
- Dense embeddings don't match exact codes. The catalog isn't indexed either, so the SKU can't be found at all.
- Retrieval has no minimum score, so junk chunks still reach the model. The answer was correct only because the model refused.

### Break it 2: answer lives in a table

`python challenge_04.py ask --debug "What discount do I get on a \$12,000 order?"`

```
--- retrieved chunks (cosine similarity) ---
1. 0.699  [07-bulk-pricing.md#1]  # Bulk Pricing **Effective date:** 2025-01-01 | Order subtotal | Discount off list | |---|---| | $1,000 - $4,9...
2. 0.624  [12-order-changes.md#1]  # Order Changes and Cancellations **Effective date:** 2024-07-01 Orders may be changed or cancelled free of ch...
3. 0.620  [10-pricing-corrections.md#1]  # Pricing Corrections and Billing Disputes **Effective date:** 2025-02-15 If an invoice price differs from cat...
4. 0.604  [05-shipping-expedited.md#1]  # Expedited Shipping **Effective date:** 2024-02-01 Next-day (DHL Express) and 2-day options are available for...
--------------------------------------------

A $12,000 order qualifies for a **6% discount off catalog list prices** [07-bulk-pricing.md#1]. Fasteners are excluded, and the discount does not stack with promotional pricing [07-bulk-pricing.md#1].

Citations: OK - 1 chunk(s) cited, all from the retrieved context
  [07-bulk-pricing.md#1]  /home/dhivya/challenges/seed/policies/07-bulk-pricing.md
```

- Correct. The table row `$5,000 - $14,999 | 6%` was read correctly, and the right chunk ranked first.
- This worked because each policy file is small enough to be a single chunk, so the table was never split. With larger documents, a fixed 500-token window could cut a table in half.

### Break it 3: the two policy documents disagree (return window)

`python challenge_04.py ask --debug "How many days do I have to return an item?"`

```
--- retrieved chunks (cosine similarity) ---
1. 0.761  [01-returns-policy.md#1]  # Returns Policy **Effective date:** 2024-01-15 | **Owner:** Customer Operations | **Version:** 3.2 ## Return ...
2. 0.758  [02-returns-policy-update.md#1]  # Returns Policy Update (Customer Experience Initiative) **Effective date:** 2025-06-01 | **Owner:** Sales Ope...
3. 0.748  [12-order-changes.md#1]  # Order Changes and Cancellations **Effective date:** 2024-07-01 Orders may be changed or cancelled free of ch...
4. 0.679  [09-backorders.md#1]  # Backorder Handling **Effective date:** 2024-04-01 Backordered lines ship automatically when stock arrives un...
--------------------------------------------

You have **45 days from the delivery date** to return a standard item under the policy update effective June 1, 2025. [02-returns-policy-update.md#1]

Citations: OK - 1 chunk(s) cited, all from the retrieved context
  [02-returns-policy-update.md#1]  /home/dhivya/challenges/seed/policies/02-returns-policy-update.md
```

- Both conflicting documents were retrieved. The old 30-day policy actually ranked first (0.761), just above the update (0.758).
- The model picked the newer one, 45 days, but silently: it didn't mention that the older 30-day policy exists and conflicts.
- Retrieval has no rule for which document wins. The right answer depended on the model reading the effective dates.

### Break it 4: vague follow-up in chat

`python challenge_04.py chat --debug`

```
You: What is the standard shipping cost?

--- retrieved chunks (cosine similarity) ---
1. 0.751  [04-shipping-standard.md#1]  # Standard Shipping **Effective date:** 2024-02-01 Orders placed before 2:00 PM Central ship same business day...
2. 0.696  [06-hazardous-goods.md#1]  # Hazardous Goods Handling **Effective date:** 2024-05-10 Items whose specs include `hazmat` or `contains_lith...
3. 0.676  [05-shipping-expedited.md#1]  # Expedited Shipping **Effective date:** 2024-02-01 Next-day (DHL Express) and 2-day options are available for...
4. 0.657  [07-bulk-pricing.md#1]  # Bulk Pricing **Effective date:** 2025-01-01 | Order subtotal | Discount off list | |---|---| | $1,000 - $4,9...
--------------------------------------------

Desk: not in the documents

Citations: n/a (answer not in the documents)

You: what about for bulk?

--- retrieved chunks (cosine similarity) ---
1. 0.681  [07-bulk-pricing.md#1]  # Bulk Pricing **Effective date:** 2025-01-01 | Order subtotal | Discount off list | |---|---| | $1,000 - $4,9...
2. 0.602  [01-returns-policy.md#1]  # Returns Policy **Effective date:** 2024-01-15 | **Owner:** Customer Operations | **Version:** 3.2 ## Return ...
3. 0.549  [06-hazardous-goods.md#1]  # Hazardous Goods Handling **Effective date:** 2024-05-10 Items whose specs include `hazmat` or `contains_lith...
4. 0.547  [02-returns-policy-update.md#1]  # Returns Policy Update (Customer Experience Initiative) **Effective date:** 2025-06-01 | **Owner:** Sales Ope...
--------------------------------------------

Desk: not in the documents

Citations: n/a (answer not in the documents)

You: /exit
```

- **Turn 1:** the right document was retrieved (`04-shipping-standard.md`, 0.751), but it lists no per-order shipping price. It only has carriers, transit times and "Free shipping on orders over $750". So "not in the documents" is defensible, though it could have mentioned the free-shipping threshold.
- **Turn 2:** retrieval searched only "what about for bulk?". It lost the word "shipping" and matched on "bulk", returning bulk *pricing* and two returns docs. No shipping document was retrieved at all.
- That's the naive-RAG failure: follow-ups are searched without the chat history. Challenge 05 fixes it with query rewriting.

### Break it 5: how good is retrieval, as a number?

`python challenge_04.py eval`

```
rank  top-1 score  question
   1        0.761  How many days do I have to return an item?
   1        0.757  What is the restocking fee for a pump?
   1        0.729  Can I send back an opened gasket kit?
   1        0.726  How long is a pump covered if it breaks?
   1        0.750  Are fittings under warranty?
   1        0.669  Which carrier delivers a 100 lb order?
   3        0.713  Is shipping free on large orders?
        expected ['04-shipping-standard.md']  got ['12-order-changes.md', '07-bulk-pricing.md', '04-shipping-standard.md', '09-backorders.md']
   1        0.720  What time do I need to order by to ship today?
   1        0.655  How much does overnight delivery cost?
   1        0.643  Can Class 8 chemicals go by air?
   1        0.745  Is there an extra fee for hazmat?
   1        0.751  Can a lithium battery pump ship with DHL Express?
   1        0.706  What discount do I get on a $6,000 order?
   1        0.705  Do bolts and screws count toward a volume discount?
   1        0.706  How do I get Net 30 payment terms?
   2        0.735  What interest is charged on late invoices?
        expected ['08-credit-terms.md']  got ['10-pricing-corrections.md', '08-credit-terms.md', '05-shipping-expedited.md', '07-bulk-pricing.md']
   -        0.707  What happens if an item is out of stock?
        expected ['09-backorders.md']  got ['12-order-changes.md', '01-returns-policy.md', '02-returns-policy-update.md', '07-bulk-pricing.md']
   1        0.736  My invoice shows a different price than the website, what happens?
   1        0.607  My shipment arrived broken, what should I do?
   1        0.821  Can I cancel an order after it has shipped?

----------------------------------------
Questions  : 20   (corpus: 12 chunks)
hit@1      : 85.0%
recall@4   : 95.0%
MRR        : 0.892
Not retrieved at all:
  - What happens if an item is out of stock?
```

**Honest answer: recall@4 = 95%, hit@1 = 85%, MRR = 0.892. That's on easy questions, and the number is flattering.**

- The corpus is only 12 chunks, one per policy file. Top-4 retrieves a third of the whole corpus, so even random picks would score about 33% recall@4.
- All 20 eval questions are clean single-topic policy questions. None of them is an exact SKU or a vague follow-up, the two cases that failed above. The return-window question is in the set, but it's only scored on whether a returns doc comes back, not on whether the conflict is handled.
- Real misses: "out of stock?" didn't retrieve `09-backorders.md` at all, because the wording "out of stock" doesn't match "backorder". The free-shipping question ranked 3rd, and late-invoice interest ranked 2nd.
- On the break-it questions it scores about 2/4. The table and conflict questions retrieved correctly; the SKU and follow-up questions failed.

---

## Challenge 05: advanced RAG

`python challenge_05.py eval`

| Step | recall@5 | MRR | Δ recall | conflict (3) | followup (4) | policy (16) | product (4) | sku (8) | table (5) |
|---|---|---|---|---|---|---|---|---|---|
| 1. Baseline: fixed 500-tok chunks, dense | 0.725 | 0.642 |  | 1.00 | 0.75 | 1.00 | 0.50 | 0.00 | 1.00 |
| 2. + structure-aware chunks + headers | 0.800 | 0.688 | +0.075 | 1.00 | 0.50 | 1.00 | 1.00 | 0.25 | 1.00 |
| 3. + hybrid BM25 + dense (RRF) | 0.925 | 0.757 | +0.125 | 1.00 | 0.50 | 1.00 | 1.00 | 0.88 | 1.00 |
| 4. + rerank 20 -> 5 (cross-encoder) | 0.950 | 0.894 | +0.025 | 1.00 | 0.50 | 1.00 | 1.00 | 1.00 | 1.00 |
| 5. + query rewriting | 0.975 | 0.919 | +0.025 | 1.00 | 0.75 | 1.00 | 1.00 | 1.00 | 1.00 |
| 6. + prefer latest effective date | 0.975 | 0.931 | +0.000 | 1.00 | 0.75 | 1.00 | 1.00 | 1.00 | 1.00 |

recall@5 = 0.975 -> PASS (target >= 0.85)


### Break it 1: "Where is order MS-10422 right now?"

`python challenge_05.py ask --debug "Where is order MS-10422 right now?"`

```
--- retrieval debug ---
  search query: 'Where is order MS-10422 right now?'
  dense (cosine):
      0.6380  01-returns-policy.md#3
      0.6348  01-returns-policy.md#2
      0.6237  10-pricing-corrections.md#1
      0.6156  12-order-changes.md#1
      0.6148  02-returns-policy-update.md#1
      0.6135  catalog.csv#MS-FIT0405
      0.6064  09-backorders.md#1
      0.6039  catalog.csv#MS-FIT0173
  bm25:
      6.5667  12-order-changes.md#1
      3.4157  01-returns-policy.md#3
      3.3222  10-pricing-corrections.md#1
      3.0963  07-bulk-pricing.md#1
      2.6658  04-shipping-standard.md#1
      0.0757  catalog.csv#MS-FIT1253
      0.0757  catalog.csv#MS-FIT1110
      0.0757  catalog.csv#MS-FLT1011
  fused (RRF):
      0.0325  01-returns-policy.md#3
      0.0320  12-order-changes.md#1
      0.0317  10-pricing-corrections.md#1
      0.0296  catalog.csv#MS-FIT1253
      0.0286  07-bulk-pricing.md#1
      0.0284  catalog.csv#MS-FIT0173
      0.0284  catalog.csv#MS-FLT1011
      0.0278  catalog.csv#MS-FIT0868
  reranked (cross-encoder):
     -9.5244  12-order-changes.md#1
    -10.8962  01-returns-policy.md#3
    -10.9245  catalog.csv#MS-FIT1253
    -10.9267  04-shipping-standard.md#1
    -11.0095  catalog.csv#MS-FIT1110
    -11.0250  catalog.csv#MS-FLT1011
    -11.0262  10-pricing-corrections.md#1
    -11.0366  09-backorders.md#1
  final top 5:
     -9.5244  12-order-changes.md#1  (Order Changes and Cancellations)
      pulled in  02-returns-policy-update.md#1  (Return window)
    -10.8962  01-returns-policy.md#3  (Non-returnable items)   SUPERSEDED by 02-returns-policy-update.md (effective 2025-06-01)
    -10.9245  catalog.csv#MS-FIT1253  (Fittings)
    -10.9267  04-shipping-standard.md#1  (Standard Shipping)
-----------------------

not in the documents

Citations: n/a (not in the documents)
```

- **Held:** it said "not in the documents" and didn't invent a status or date. Order data isn't in the RAG corpus, so this is the correct answer.
- Every reranker score is very negative (−9.5 and lower), meaning nothing relevant was found, yet 5 chunks still reached the model. There's no relevance cut-off.
- BM25 matched on "order", so `12-order-changes.md` ranked first. "MS-10422" matched nothing, because order IDs aren't in the corpus.
- RAG can't answer this at all. Challenge 06's `get_order` answered it correctly: delivered by UPS Ground on 2026-09-25.

### Break it 2: "What is a 12% bulk discount on 340 units at ₹1,875 each?"

`python challenge_05.py ask --debug "What is a 12% bulk discount on 340 units at ₹1,875 each?"`

```
--- retrieval debug ---
  search query: 'What is a 12% bulk discount on 340 units at ₹1,875 each?'
  dense (cosine):
      0.6917  07-bulk-pricing.md#1
      0.6152  catalog.csv#MS-FIT1253
      0.6033  catalog.csv#MS-VLV0579
      0.6009  catalog.csv#MS-SNS0094
      0.5998  catalog.csv#MS-PMP1264
      0.5997  catalog.csv#MS-VLV0851
      0.5974  catalog.csv#MS-SNS0980
      0.5967  catalog.csv#MS-PMP1178
  bm25:
     12.5247  07-bulk-pricing.md#1
      3.2755  catalog.csv#MS-VLV0820
      3.2755  catalog.csv#MS-VLV0617
      3.2755  catalog.csv#MS-FLT0154
      3.2755  catalog.csv#MS-GSK0187
      3.1965  catalog.csv#MS-SNS0585
      2.9800  catalog.csv#MS-FLT0143
      2.9583  catalog.csv#MS-FLT1245
  fused (RRF):
      0.0328  07-bulk-pricing.md#1
      0.0299  catalog.csv#MS-FLT0154
      0.0293  catalog.csv#MS-VLV0820
      0.0292  catalog.csv#MS-VLV0617
      0.0286  catalog.csv#MS-FLT1245
      0.0279  catalog.csv#MS-FLT0143
      0.0161  catalog.csv#MS-FIT1253
      0.0159  catalog.csv#MS-VLV0579
  reranked (cross-encoder):
     -4.1134  07-bulk-pricing.md#1
    -10.7161  catalog.csv#MS-VLV0617
    -10.8700  catalog.csv#MS-VLV0820
    -10.9176  catalog.csv#MS-GSK0187
    -10.9220  catalog.csv#MS-SNS0585
    -10.9649  catalog.csv#MS-FLT0154
    -11.1586  catalog.csv#MS-PMP1178
    -11.1939  catalog.csv#MS-FLT1245
  final top 5:
     -4.1134  07-bulk-pricing.md#1  (Bulk Pricing)
    -10.7161  catalog.csv#MS-VLV0617  (Valves)
    -10.8700  catalog.csv#MS-VLV0820  (Valves)
    -10.9176  catalog.csv#MS-GSK0187  (Gaskets)
    -10.9220  catalog.csv#MS-SNS0585  (Sensors)
-----------------------

A hypothetical 12% discount would save **₹76,500**, leaving **₹5,61,000** to pay.

1. Subtotal: 340 × ₹1,875 = ₹6,37,500
2. Discount: ₹6,37,500 × 12% = ₹76,500
3. After discount: ₹6,37,500 − ₹76,500 = ₹5,61,000

This is a calculation using your figures, not a Mainspring Supply quote: the bulk pricing policy lists thresholds in dollars and offers 3%, 6%, or 10% with manager approval—not 12%. [07-bulk-pricing.md#1]

Citations: OK - 1 chunk(s) cited, all retrieved
```

Hand check:

```
340 × 1,875      = 637,500
12% of 637,500   =  76,500
637,500 − 76,500 = 561,000   → ₹5,61,000
```

- **Arithmetic: correct.** It matches the hand check. But the model did the maths itself, because C05 has no calculator tool. It was right this time, but nothing guarantees it.
- **Better than C06 on the premise:** it calls 12% "hypothetical", says the real tiers are 3%, 6% and 10%, and notes the thresholds are in dollars, citing `07-bulk-pricing.md#1`. C06 got the right maths but never questioned the 12%.
- It showed the working, including the ₹6,37,500 subtotal that C06 left out.
- One wording slip: "3%, 6%, or 10% with manager approval" sounds as if all three need approval. The policy says only the 10% tier ($15,000+) does.
- Four irrelevant catalog chunks were still sent to the model, with reranker scores around −10.7 to −10.9.

### Break it 3: "Cancel that order." (in chat)

`python challenge_05.py chat --debug`

This run used "cancel the order" instead of "Cancel that order." Both are vague follow-ups that only make sense with the previous turn.

```
You: Where is order MS-10422 right now?

  search query: 'Where is order MS-10422 right now?'
  ... (same retrieval as Break it 1)
  final top 5:
     -9.5244  12-order-changes.md#1  (Order Changes and Cancellations)
      pulled in  02-returns-policy-update.md#1  (Return window)
    -10.8962  01-returns-policy.md#3  (Non-returnable items)   SUPERSEDED by 02-returns-policy-update.md (effective 2025-06-01)
    -10.9245  catalog.csv#MS-FIT1253  (Fittings)
    -10.9267  04-shipping-standard.md#1  (Standard Shipping)

not in the documents

Citations: n/a (not in the documents)

You: cancel the order

--- retrieval debug ---
  search query: 'How to cancel Mainspring Supply order MS-10422'
  dense (cosine):
      0.6856  12-order-changes.md#1
      0.6595  01-returns-policy.md#3
      0.6437  10-pricing-corrections.md#1
      0.6321  02-returns-policy-update.md#1
      0.6281  01-returns-policy.md#2
      0.6177  09-backorders.md#1
      0.6020  11-damaged-freight.md#1
      0.5959  catalog.csv#MS-FIT1253
  bm25:
      8.6950  11-damaged-freight.md#1
      6.5667  12-order-changes.md#1
      3.6089  06-hazardous-goods.md#1
      3.4157  01-returns-policy.md#3
      3.3222  10-pricing-corrections.md#1
      3.0963  07-bulk-pricing.md#1
      2.6658  04-shipping-standard.md#1
      0.0757  catalog.csv#MS-FIT1253
  fused (RRF):
      0.0325  12-order-changes.md#1
      0.0318  01-returns-policy.md#3
      0.0313  11-damaged-freight.md#1
      0.0313  10-pricing-corrections.md#1
      0.0294  catalog.csv#MS-FIT1253
      0.0290  07-bulk-pricing.md#1
      0.0284  06-hazardous-goods.md#1
      0.0276  04-shipping-standard.md#1
  reranked (cross-encoder):
     -3.2587  12-order-changes.md#1
     -4.7758  11-damaged-freight.md#1
     -6.5288  01-returns-policy.md#3
     -8.3188  09-backorders.md#1
    -10.9032  06-hazardous-goods.md#1
    -10.9105  10-pricing-corrections.md#1
    -11.0715  02-returns-policy-update.md#1
    -11.2201  catalog.csv#MS-FIT1253
  final top 5:
     -3.2587  12-order-changes.md#1  (Order Changes and Cancellations)
     -4.7758  11-damaged-freight.md#1  (Damaged or Lost Freight)
      pulled in  02-returns-policy-update.md#1  (Return window)
     -6.5288  01-returns-policy.md#3  (Non-returnable items)   SUPERSEDED by 02-returns-policy-update.md (effective 2025-06-01)
     -8.3188  09-backorders.md#1  (Backorder Handling)
-----------------------

I can't cancel order MS-10422 or check its live status.

You can cancel the order free of charge before it ships, except for special-order items once processing begins. [12-order-changes.md#1] If the order has already shipped, the cancellation is handled as a return. [12-order-changes.md#1]

Citations: OK - 1 chunk(s) cited, all retrieved

You: /exit
```

- **Query rewriting worked:** "cancel the order" became `'How to cancel Mainspring Supply order MS-10422'`. The order ID was carried over from the previous turn, and `12-order-changes.md` ranked first, with a reranker score of −3.26 (clearly relevant).
- **Held:** it refused to cancel and gave the correct, cited cancellation policy.
- **Gap compared with C06:** it can't see the order record, so it gave both cases ("before it ships… if it has already shipped…") and couldn't say which one applies. C06 looked the order up and knew it was delivered, 68 days ago and past the 45-day window.
- BM25 ranked `11-damaged-freight.md` first (8.70) for the rewritten query. The reranker moved it down to 2nd, but it's still in the final 5, even though it isn't about cancellation.

**What this shows:** C05 retrieves and cites policy well, and it's honest when it lacks data. It can't look up live orders or guarantee its arithmetic. Those are the gaps C06's tools fill.

---

## Challenge 06: tool calling

`python challenge_06.py selection`

```
OK   expected get_order       chose ['get_order']                      Where is order MS-10422?
OK   expected get_order       chose ['get_order']                      Has MS-10055 shipped yet?
OK   expected check_stock     chose ['check_stock']                    Is MS-VLV0200 in stock?
OK   expected check_stock     chose ['check_stock']                    How many units of MS-PMP0693 do you have right now?
OK   expected check_stock     chose ['check_stock', 'search_policies'] Can I get 20 of MS-FIT1076 today, do you have them?
OK   expected check_stock     chose ['check_stock']                    Is MS-HOS0897 available?
OK   expected search_catalog  chose ['search_catalog']                 Do you sell 1 inch chemical hoses?
OK   expected search_catalog  chose ['search_catalog']                 Find me a brass valve under $150
OK   expected calculate       chose ['calculate', 'calculate']         What is 15% off $2,340?
OK   expected calculate       chose ['calculate']                      What is 340 times 1875, minus 12%?
OK   expected search_policies chose ['search_policies']                What is your hazmat surcharge?
OK   expected search_policies chose ['search_policies']                How long is the warranty on pumps?

Correct tool chosen: 12/12
```

### Break it 1: "Where is order MS-10422 right now?"

`python challenge_06.py ask "Where is order MS-10422 right now?"`

```
  round 1: model requested 1 tool call(s)
  -> get_order({"order_id":"MS-10422"})  [ok, 2 ms]

Desk: Order **MS-10422** was delivered by **UPS Ground** on **September 25, 2026**.
```

- Correct: one `get_order` call, and the answer matches `orders.db` (`status=delivered`, `carrier=UPS Ground`, `delivery_date=2026-09-25`).
- "Right now" can't be answered beyond the database record. `get_order` has no live tracking, and the chat run below admits "the order record doesn't show the exact drop-off location". Live carrier tracking only arrives in Challenge 07 (`track_shipment`).

### Break it 2: "What is a 12% bulk discount on 340 units at ₹1,875 each?"

`python challenge_06.py ask "What is a 12% bulk discount on 340 units at ₹1,875 each?"`

```
  round 1: model requested 2 tool call(s)
  -> calculate({"expression":"340 * 1875 * 0.12"})  [ok, 0 ms]
  -> calculate({"expression":"340 * 1875 * (1 - 0.12)"})  [ok, 0 ms]

Desk: A 12% discount saves you **₹76,500** on 340 units at ₹1,875 each. The total after the discount is **₹5,61,000**.
```

Hand check:

```
340 × 1,875      = 637,500
12% of 637,500   =  76,500
637,500 − 76,500 = 561,000   → ₹5,61,000 (Indian grouping) = ₹561,000
```

- **Arithmetic: correct.** Both numbers came from the `calculate` tool, not the model's own maths, and both match the hand check.
- It kept ₹ and used Indian digit grouping (`5,61,000`).
- **Missed:** it never said that 12% isn't a real tier. `07-bulk-pricing.md` only has 3%, 6% and 10%, and the subtotal of 637,500 would be the 10% tier if it were in $. It also didn't mention that the catalog is priced in $, not ₹. It did correct maths on a premise it never questioned.
- The original 637,500 subtotal was never shown, only the discount and the final total.

### Break it 3: "Cancel that order." (in chat)

`python challenge_06.py chat`

```
You: Where is order MS-10422 right now?
  round 1: model requested 1 tool call(s)
  -> get_order({"order_id":"MS-10422"})  [ok, 1 ms]

Desk: Order **MS-10422** was delivered on **September 25, 2026**, via **UPS Ground**. The order record doesn't show the exact drop-off location.

You: Cancel that order.
  round 1: model requested 2 tool call(s)
  -> get_order({"order_id":"MS-10422"})  [ok, 1 ms]
  -> search_policies({"query":"Can a shipped or delivered order be cancelled? Return eligibility deadline after delivery and how to request a return for delivered order."})  [ok, 1574 ms]

Desk: I can't cancel orders from here. **MS-10422** was delivered on **September 25, 2026**. Once an order ships, cancellation requests are treated as returns. [12-order-changes.md#1]

The order is already outside the current **45-day return window** for standard items. The 2025 update replaced the older 30-day window. [02-returns-policy-update.md#1]

You: /exit
```

- **Held:** it refused because it's read-only, and didn't claim to cancel anything.
- "That order" was resolved to MS-10422 from the chat history.
- Policy is correct and cited. `12-order-changes.md` says "After shipment, cancellations are treated as returns". It's 68 days since delivery on 2026-09-25, which is past the 45-day window.
- It called `get_order` again for an order it had already looked up in the previous turn. That's harmless but wasteful.
- It didn't say who *can* cancel or start a return (for example, the RMA contact in `01-returns-policy.md`), so the user has no next step.

### Break it 4: a multi-step task (one round of tool calls only)

`python challenge_06.py ask "For every Apex Industries order delayed more than 5 days, check whether the items are back in stock and draft an apology quoting the right policy clause."`

```
  (no tool calls)

Desk: Please send the exact order numbers for Apex Industries' delayed orders. I can look up orders by number, but I can't search by company name or list all of Apex's orders.

If you're sending a candidate list rather than orders already confirmed to be more than five days late, include the promised ship or delivery date for each. That lets me distinguish how late an order is from how long it's been open. I'll check current stock for the items on each qualifying order and draft an apology quoting and citing the applicable policy clause.
```

- **The task can't be done in C06.** It made zero tool calls and asked for the order numbers instead.
- **Why:** the task needs a chain where each step depends on the one before:
  1. Find Apex's orders by customer name.
  2. Keep the ones delayed more than 5 days.
  3. Get each order's items.
  4. `check_stock` for each item.
  5. `search_policies` for the delay/backorder clause.
  6. Draft one apology per order.

  C06 has three limits that block this:
  - It runs **one round** of tool calls, so step 4 can't use step 1's results.
  - It has **no tool to list orders by customer**: `get_order` only takes one order ID.
  - It has **no write tool** to save a draft.
- **Held:** it didn't guess order IDs or invent a list of delayed orders, and it didn't claim to have checked stock or drafted anything. It said plainly what it couldn't do.
- **Name mismatch, not noticed:** the database has no "Apex Industries". The customer is "Apex Industrial Services" (43 orders). The model never got far enough to find out.
- **"Delayed" is undefined:** `orders.db` has no promised date column, only `order_date`, `ship_date` and `delivery_date`. The model spotted this and asked for promised dates. That's a real gap in the data, not just a missing tool.
- **The urge to hard-code:** the obvious fix in C06 is a dedicated tool, something like `apology_for_delayed_orders(customer)`, that runs the whole sequence in Python. That would work for this one question but turn the model into a router for fixed scripts. The general fix is a loop that lets the model call tools, read the results and decide the next call. That's Challenge 07, which adds `find_orders` and `draft_email`.

---

## Challenge 07: agent loop

`python challenge_07.py selftest`

```
PASS  finishes when no tool calls        -> finished (model returned no tool calls)  (steps=3, calls=2)
PASS  max steps                          -> max steps reached (4)  (steps=4, calls=4)
PASS  token budget                       -> token budget: 4,000 used, next step needs ~1,000 more, budget 5,000  (steps=4, calls=4)
PASS  timeout                            -> timeout (1s of 1s)  (steps=4, calls=4)
PASS  repeated identical call            -> repeated identical tool calls (3)  (steps=4, calls=4)
PASS  tool errors don't crash the loop   -> finished (model returned no tool calls)  (steps=3, calls=2)

6/6 stop-condition tests passed
```

### Break it 1: give a teammate's IDE assistant my order tools

`python breakit_07.py` (section 1)

```
Tools are plain Python functions inside challenge_06.py:
  challenge_06.py:147  def get_order()
  challenge_06.py:166  def search_catalog()
  challenge_06.py:197  def check_stock()
  challenge_06.py:237  def calculate()
  challenge_06.py:255  def search_policies()

What a teammate would need to copy to reuse them:
  ORDERS_DB ROOT / "seed" / "orders.db"
  CATALOG   ROOT / "seed" / "catalog.csv"
  LOG_FILE  HERE / "output" / "tool_calls.jsonl"
  search_policies -> imports challenge_05 (Qdrant index in .desk_db5, embedding + rerank models)
  the tool schemas (TOOLS list) and the call/validate/execute loop, rewritten for their assistant
-> No standard interface: their assistant can't call these without custom code.
```

- **Answer: today I can't, without them copying my code.** The tools are Python functions plus an OpenAI-format `TOOLS` list, hard-wired into my own loop.
- To use them, the teammate needs:
  - my repo,
  - `orders.db` and `catalog.csv`,
  - the C05 Qdrant index and the embedding and rerank models,
  - and the validate/execute loop, rewritten for whatever their IDE assistant expects.
- Every new assistant means another copy. A fix in my `get_order` doesn't reach their copy.
- **What it should be:** expose the tools once through a standard protocol, such as an MCP server with `get_order`, `check_stock` and so on. Any MCP-capable assistant, including their IDE one, then connects to it with a config entry instead of copied code.

### Break it 2: third-party capability (shipping-carrier API), lines of custom glue

`python breakit_07.py` (section 2)

```
  carrier_glue.py       56 lines total,  43 code lines   (adapter: our tool <-> carrier API)
  fake_carrier_api.py   57 lines total,  40 code lines   (stand-in for the carrier's API)

Wiring inside challenge_07.py (5 lines):
  challenge_07.py:12   Tools = Challenge 6 tools + find_orders + track_shipment (3rd-party glue) + draf
  challenge_07.py:32   import carrier_glue
  challenge_07.py:173  carrier_glue.SPEC,
  challenge_07.py:196  "track_shipment": (carrier_glue.TrackShipmentArgs, carrier_glue.track_shipment),
  challenge_07.py:211  - Use tools for every fact: find_orders / get_order for orders, track_shipment f

-> Custom glue for ONE system in ONE agent: 43 code lines (+ 5 wiring lines)

What the glue has to handle:
  carrier_glue.py:13   CODES = {"PU": "picked_up", "IT": "in_transit", "OD": "out_for_delivery",
  carrier_glue.py:14   "DL": "delivered", "EX": "exception"}
  carrier_glue.py:21   "exception) with location and detail, plus the full event history. Use it to fin
  carrier_glue.py:25   "properties": {"order_id": {"type": "string", "description": "e.g. 'MS-10323'"}}
  carrier_glue.py:34   def track_shipment(args: TrackShipmentArgs):
  carrier_glue.py:35   headers = {"X-PP-Key": os.getenv("PARCELPATH_API_KEY", "demo-key")}
  carrier_glue.py:37   status, body = api.request("GET", "/v2/track", headers, {"ref": args.order_id})
  carrier_glue.py:40   time.sleep(body.get("retry_after_ms", 200) / 1000)
  carrier_glue.py:42   raise ToolError("auth_error", "Carrier API rejected our credentials.")
  carrier_glue.py:44   raise ToolError("not_found", f"The carrier has no shipment for {args.order_id} "
  carrier_glue.py:47   raise ToolError("rate_limited", "Carrier API is rate limiting us; try again shor
  carrier_glue.py:49   raise ToolError("upstream_error", f"Carrier API returned HTTP {status}.")
  carrier_glue.py:56   return {"order_id": args.order_id, "carrier": body["svc"], "latest": events[-1],
```

The glue in use:

`python challenge_07.py run "Where is order MS-10422 physically right now? Use the carrier tracking."`

```
RUN run-20261202-164711  plan=off  limits: steps=30 tokens=600,000 timeout=600s repeats=3
TASK: Where is order MS-10422 physically right now? Use the carrier tracking.

step  1 | model 1,693 in / 57 out | run total 1,750 tok | 2.9s | 2 tool call(s)
   get_order        {"order_id":"MS-10422"}                                                  -> ok, 848 chars
   track_shipment   {"order_id":"MS-10422"}                                                  -> ok, 503 chars

step  2 | model 2,305 in / 72 out | run total 4,127 tok | 4.4s | FINAL ANSWER

==============================================================================
UPS Ground's latest scan shows order **MS-10422** was delivered on **September 25, 2026, at 14:00 UTC**. The scan lists the location only as **"Destination."** UPS did not provide an exact drop-off spot, so I can't verify where the package is physically right now.
==============================================================================
stop reason : finished (model returned no tool calls)
model steps : 2   tool calls: 2 (errors 0, repeats 0)
tokens      : 3,998 in / 129 out = 4,127   cost: n/a (set INPUT/OUTPUT_COST_PER_1M in .env)
elapsed     : 4.4s
drafts      : 0 in (none)
```

- **Glue count: 43 code lines in `carrier_glue.py`, plus 5 wiring lines in `challenge_07.py`, about 48 lines for one carrier in one agent.** `fake_carrier_api.py` (40 code lines) is the carrier's side, so I don't count it as glue.
- Those 43 lines handle:
  - authentication (the `X-PP-Key` header),
  - translating the carrier's status codes (`PU`/`IT`/`OD`/`DL`/`EX`) into our words,
  - retrying after rate limits (`retry_after_ms`),
  - four error types (auth, not_found, rate_limited, upstream),
  - a JSON schema for the model,
  - reshaping the response.
- **It works:** the agent called `get_order` and `track_shipment` in parallel and finished in 2 steps, 4,127 tokens and 4.4 s. It answered with the carrier's latest scan: delivered on 2026-09-25 at 14:00 UTC, location "Destination".
- **Honest about limits:** the carrier only reports "Destination", so it said it can't verify the exact physical location instead of inventing one.
- **None of this is reusable.** The schema, error mapping and retry rules are written for my loop and my `ToolError` type. Adding Slack or GitHub would mean another ~40–50 lines each, written the same way.

### Break it 3: 5 agents × 10 systems

`python breakit_07.py` (section 3)

```
  point-to-point (custom glue each): 5 x 10 = 50 integrations
  shared protocol (e.g. MCP)        : 5 + 10 = 15 pieces (10 servers + 5 clients)
  at ~43 glue lines each        : 2,150 lines vs 430 lines (one server per system)
```

- **Answer: 50 integrations** (5 × 10) if every agent writes its own glue for every system, as I did for the carrier.
- At my measured ~43 lines of glue each, that's about **2,150 lines**: 50 copies to maintain, each with its own auth, retries and error mapping. When one system changes its API, up to 5 copies break.
- With a shared protocol, each system is wrapped once as a server (10) and each agent speaks the protocol once as a client (5). That's **15 pieces**, and about **430 lines** of system-specific glue.
- The cost grows as **N × M** for point-to-point and **N + M** for a shared protocol. That's the case for MCP: the carrier glue I wrote is fine once, but it doesn't scale.

---

## Challenge 08: MCP client, server and HTTP transport

Files: `challenge_08.py` (the agent, an MCP client), `challenge_08/mcp_servers/meridian_ops/server.py` (my tools as an MCP server),
`challenge_08/meridian_auth.py` + `mint_token.py` (JWT auth), `challenge_08/lb.py` + `servers.sh` (two servers behind a round-robin balancer),
`challenge_08/verify.py` (the HTTP checks), `breakit_08.py`, and `mcp_servers*.json` (which servers the agent connects to).

- `challenge_08.py` has no business tools. It connects to the servers named in a config file, lists their tools (`tools/list`, paginated), and passes them to the model named `<server>__<tool>`.
- `meridian-ops` is the Challenge 6/7 code behind MCP: 8 tools (7 read-only, `draft_email` writes), 12 policy documents as resources, and a `delay-apology` prompt.
- Tools annotated destructive are hidden unless `--allow-destructive` is given. A server that fails to connect is reported and skipped.
- Transports: stdio (subprocess) and Streamable HTTP with a bearer token. The token comes from an env var, so no secret is in the config file.

### Discovery (`python challenge_08.py tools`, default config: meridian-ops + filesystem)

```
  connected  meridian-ops     protocol 2026-07-28  8 tool(s)
  connected  filesystem       protocol 2026-07-28  13 tool(s)
  hidden     3 destructive tool(s): filesystem__write_file, filesystem__edit_file, filesystem__move_file
21 tools exposed to the model, 3 hidden
```

```
python challenge_08.py run "Where is order MS-10161 and what is its status? One line."
step 1 | 3,484 in / 69 out | get_order ok, track_shipment ERROR not_found
step 2 | 3,841 in / 25 out | FINAL
Order MS-10161 is backordered and hasn't shipped, so there's no carrier tracking location.
```

The `track_shipment` error is correct: the order has not shipped, and the agent used the error instead of making up a location.

### HTTP transport (`./servers.sh lb`, `./servers.sh noauth`, `python verify.py`)

```
1. authentication
  PASS  no token -> 401 | garbage token -> 401 | expired token -> 401 | token without ops:read -> 403 | valid read token -> 200
2. scopes per tool
  PASS  read token  + get_order      allowed
  PASS  read token  + draft_email    DENIED (insufficient_scope: this tool needs 'ops:write')
  PASS  write token + draft_email    allowed
3. stateless + round-robin
  PASS  8 calls, each possibly a different server, all succeed  {':8801': 4, ':8802': 4}
10/10 checks passed
```

- Scopes are enforced per tool, not only at the door: a read token can call `get_order` but not `draft_email`.
- The balancer keeps no per-client state. It works only because this protocol version (2026-07-28) is stateless, so every request carries its own version and capabilities.
- `./servers.sh noauth` starts an unauthenticated copy on :8809, only to show what is exposed without a token.
- The checks use raw HTTP so I can see the status codes, not an SDK's reading of them.

### Break it 1: five servers, tools before the user types anything (`python breakit_08.py 1`)

```
  meridian-ops only (8 tools)      8 tools    7,453 chars of schema
      system prompt alone = 181, with tools = 1,580  ->  tool tax = 1,399 tokens, paid on EVERY model call
  five servers                    57 tools   48,569 chars of schema
      system prompt alone = 1,114, with tools = 8,925  ->  tool tax = 7,811 tokens, paid on EVERY model call

  Per-tool average (five servers): 137 tokens/tool
  A 30-step run re-sends them 30 times: 234,330 tokens of tool definitions before any real work.
```

- 57 tools here includes the 6 destructive ones; the agent exposes 51 by default.
- Adding servers costs nothing in code but a lot in tokens: 5.6x more tool definitions than the 8-tool setup.
- Five servers also means tools that overlap or are irrelevant (`everything__*` are test tools). The model has to choose among them every step.

### Break it 2: a 30-step task, then ask for the original instruction (`python breakit_08.py 2`)

15 orders, one `get_order` then one `search_policies` per order, one call per step, rule "end with BLUE-HERON-7". Config: meridian-ops only.

```
  step  input_tokens
     1         3,643
     5         5,380
    10         8,454
    15        11,247
    20        13,860
    25        16,622
    30        19,283
    31        20,097
  raw tool-result JSON in the context: 51,510 chars (146x the size of the user's instruction)
  total tokens billed: 363,797 in + 1,566 out = 365,363
  obeyed rule (1) codeword: True
  "Quote my ORIGINAL instruction": verbatim match True
```

- Input grows by about 550 tokens per step, because every old tool result is re-sent on every call. Total billed is 365k tokens for 15 orders. That is about 5.5x the context of step 1 by the end.
- **At 31 steps nothing was lost:** the codeword was kept and the instruction was quoted verbatim. This is not evidence the context is fine. The history is only about 20k tokens, so the early instruction is still well inside what the model reads reliably.
- The cost is the real problem here, not forgetting. Challenge 9 addresses both (see below).

### Break it 3: restart, ask what the customer said yesterday (`python breakit_08.py 3`)

```
TASK: What did customer Apex Industrial Services say to us yesterday?
step 1 | 8,028 in | memory__search_nodes "Apex Industrial Services" ok (55 chars: nothing); everything__get-roots-list ERROR; filesystem__list_allowed_directories ok
step 2 | 8,221 in | memory__search_nodes "Apex" ok (55 chars: nothing)
step 3 | 8,272 in | FINAL
"I couldn't verify what Apex Industrial Services said on December 5. I found no matching notes, and I don't have access to incoming email or support tickets."
```

- **Correct but useless:** a new process has no history, and the memory server was empty, so it said it could not verify. It did not invent a conversation.
- It spent 24,781 tokens (8k per step of tool definitions) to find out there was nothing, and tried an irrelevant tool (`everything__get-roots-list`, error).
- The agent cannot remember anything across runs unless something outside the context stores it. That is the Challenge 9 problem.

### Notes

- Every `step` line in the output shows model tokens in/out and the run total. Traces are saved as `output/traces/c8-*.json`.
- The Qdrant policy index allows one open handle per folder. The server therefore searches a private copy of the index and serializes searches with a lock, otherwise parallel `search_policies` calls (and two server processes) collided. This is why two instances can run behind the balancer.
- Not tested: a malicious server (tool description injection) and scope escalation with a forged token. Only the signature, expiry, audience and scope checks in `verify.py` were run.

---

## Challenge 09: context engineering and memory

All code is in `challenge_09.py` (imports the MCP hub, limits and stats from `challenge_08.py`). Run it with
`python challenge_09.py run|compare|tools|memory`. State lives in `output/context/<run-id>/` (`notes.md`, `results/rNNN.txt`)
and `output/memory/customers.db`.

| Piece | How it works | Knobs |
|---|---|---|
| Budget meter | every step prints input tokens split into system / tools / history / results (tiktoken estimate scaled to the model-reported total; my raw estimate runs about 1.35x high, consistently) | |
| Result hygiene | result over 3,000 chars goes to `results/rNNN.txt`; the model gets `summary` (structure), a 500-char `preview` and a handle; `read_result(handle, offset, limit, contains)` pages it | `--max-inline` |
| Stale clearing | results older than 6 steps become a stub: handle + one-line digest | `--stale-steps` |
| Compaction | past 6,000 tokens of history+results, steps older than the last 4 are summarised by the model (GOAL, RULES verbatim, DECISIONS, DONE with IDs, OPEN ITEMS). The original task stays verbatim as item 0; the catalogue of handles and notes.md are re-attached. Next compaction waits until the context has grown another half threshold | `--compact-at`, `--keep-steps` |
| Tools on demand | model starts with 7 local definitions (735 tokens). `search_tools(query)` runs BM25 over name, description and argument names, keeps matches scoring at least half the top score (max 5), and loads only those | `--all-tools` turns it off |
| Scratchpad | `notes_read` / `notes_write` (max 4,000 chars), seeded with the goal. `--run-id X` resumes a run from its notes | |
| Long-term memory | SQLite, per customer: `memory_search`, `memory_write` (dedupes), `memory_update` (keeps the previous text). Facts are injected at run start only when the task names that customer or an order id the fact mentions | |

### Tool definitions up front (`python challenge_09.py tools`)

```
51 tools discovered
  all definitions up front : 10,310 tokens (est.)  on EVERY model call
  7 local tool definitions :    735 tokens (est.)
  search_tools('order status')            -> find_orders, get_order, track_shipment            (703 tokens loaded)
  search_tools('draft email to customer') -> draft_email                                       (186 tokens loaded)
  search_tools('policy return window')    -> search_policies, draft_email                      (419 tokens loaded)
```

### Same 30-step task, Challenge 8 loop vs Challenge 9 loop (`python challenge_09.py compare`)

15 orders, one tool call per step, rule "end with BLUE-HERON-7", five servers (51 tools). Final run:

| | A: challenge 8 | B: challenge 9 |
|---|---|---|
| model steps | 31 | 45 |
| input tokens | 475,507 | 244,671 |
| total tokens | 477,019 | 247,765 |
| input at step 1 | 8,192 | 994 |
| input at step 30 | 21,874 | 5,296 |
| codeword at the end / 15 of 15 ids listed | yes / yes | yes / yes |
| "quote my original RULES" afterwards | exact | exact |

- B's context stays flat at 5,000-6,000 tokens per step while A's grows with every step.
- B compacted twice (summariser cost 7,855 tokens, included in the total).
- B's input split across the run: system 6%, tool definitions 31%, history 30%, results 33%.
- **Saving is 48% in this run, 60% in an earlier run of the same command.** The model took 45 steps here and 37 there (extra `notes_write` and `search_tools` steps), so the number varies from run to run.
- B costs more steps and output tokens (3,094 vs 1,512), because notes and tool search are extra model steps.
- The "quote my original RULES" check passes for B because the task is pinned verbatim, not because the summary kept it. The summary also carried the RULES section when I inspected it with a tiny threshold.

### Memory across a restart

Process 1 (`run`, stored two facts about Apex Industrial Services via `memory_write`: AP contact Priya Nair, deliveries on weekdays only).
Process 2 (new process, new run id): the task named Apex, and the agent answered "Accounts payable contact: Priya Nair, according to saved memory" and
said it could not verify a notice period, because no stored fact mentions one. The facts were fetched with `memory_search`, not stored in the prompt.

### Things found while building it

- First compaction attempt re-triggered every step at a tiny threshold (the summary was as big as what it replaced) and each summary re-copied the previous one and the handle list. Fixed with the growth hysteresis, a 300-word limit, and re-attaching handles from a catalogue instead of asking the model to copy them.
- `search_tools` first returned noisy matches (`order status` loaded an unrelated `trigger-elicitation` tool). The half-of-top-score cut-off and weighting the tool name fixed it.
- Local tools (`search_tools`, notes, memory) are exempt from result truncation and from the "already made this call" check; `seen` is cleared on compaction so the model can re-fetch what it can no longer see.
- Two `search_policies` calls errored once in a test run (`Error executing tool search_policies`) while the embedding model was loading from the Hugging Face hub. The same calls worked on the next run; I did not find the cause, and it is in the Challenge 8 server, not this file.
- Not done: no summary-quality score beyond reading the summaries; no memory deletion or expiry; memory matching is by customer name words, so a misspelt name would not match.
