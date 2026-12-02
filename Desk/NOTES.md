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
  email_06  ok  attempts=1  return+other                 items=0  conf=0.95
  email_07  ok  attempts=1  status                       items=0  conf=1.00
  email_08  ok  attempts=1  return+other                 items=0  conf=0.94
  email_09  ok  attempts=1  complaint+return+other       items=0  conf=0.93
  email_10  ok  attempts=1  complaint                    items=1  conf=0.98
  email_11  ok  attempts=1  order+status+other           items=1  conf=1.00
  email_12  ok  attempts=1  complaint                    items=0  conf=0.98
  email_13  ok  attempts=1  complaint                    items=0  conf=0.98
  email_14  ok  attempts=1  status                       items=0  conf=1.00
  email_15  ok  attempts=1  order+other                  items=1  conf=1.00
  email_16  ok  attempts=1  other                        items=0  conf=0.98
  email_17  ok  attempts=1  complaint+other              items=0  conf=1.00
  email_18  ok  attempts=1  complaint+order              items=1  conf=0.99
  email_19  ok  attempts=1  order                        items=3  conf=0.99
  email_20  ok  attempts=1  order+status                 items=2  conf=0.98
  email_21  ok  attempts=1  order                        items=2  conf=1.00
  email_22  ok  attempts=1  other                        items=0  conf=0.99
  email_23  ok  attempts=1  complaint+return+other       items=0  conf=0.87
  email_24  ok  attempts=1  order                        items=2  conf=1.00
  email_25  ok  attempts=1  return+order+status+other    items=2  conf=0.99
  email_26  ok  attempts=1  order                        items=2  conf=0.99
  email_27  ok  attempts=1  order                        items=2  conf=1.00
  email_28  ok  attempts=1  status                       items=0  conf=1.00
  email_29  ok  attempts=1  complaint                    items=0  conf=0.98
  email_30  ok  attempts=1  complaint+return+order+other items=3  conf=0.97

Emails processed     : 30
Valid (schema OK)    : 30  (of which repaired: 0)
needs_review         : 0
Accounted for        : 30/30 (100%)
Tokens in / out      : 29312 / 4702  (avg 1134 per email)
Cost                 : set INPUT_COST_PER_1M / OUTPUT_COST_PER_1M in .env
```

---

## Challenge 04: naive RAG

`python challenge_04.py ask --debug "MS-VLV-0200"`

```
--- retrieved chunks (cosine similarity) ---
1. 0.555  [01-returns-policy.md#1]
2. 0.545  [11-damaged-freight.md#1]
3. 0.519  [03-warranty.md#1]
4. 0.519  [07-bulk-pricing.md#1]

not in the documents
Citations: n/a (answer not in the documents)
```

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
