#!/usr/bin/env python3
"""Generate synthetic seed data for the Mainspring Supply (MS) challenges.

Outputs (next to this script): catalog.csv, orders.db, policies/, emails/,
planted_mismatches.json (ground truth for Challenge 12). Deterministic (seeded).
"""
import csv, json, random, sqlite3, datetime as dt
from pathlib import Path

random.seed(42)
ROOT = Path(__file__).parent

# ---------------------------------------------------------------- catalog
CATS = {
    "VLV": ("Valves", ["Ball Valve", "Gate Valve", "Check Valve", "Globe Valve", "Butterfly Valve"], (18, 420)),
    "FIT": ("Fittings", ["Elbow 90", "Tee", "Coupling", "Reducer", "Union", "Nipple"], (2, 60)),
    "PMP": ("Pumps", ["Centrifugal Pump", "Diaphragm Pump", "Gear Pump", "Submersible Pump"], (150, 2400)),
    "SNS": ("Sensors", ["Pressure Sensor", "Temperature Probe", "Flow Meter", "Level Switch"], (35, 650)),
    "FST": ("Fasteners", ["Hex Bolt", "Lock Nut", "Flat Washer", "Socket Screw", "Threaded Rod"], (0.1, 25)),
    "HOS": ("Hoses", ["Braided Hose", "Suction Hose", "Air Hose", "Chemical Hose"], (12, 220)),
    "GSK": ("Gaskets", ["Flange Gasket", "O-Ring Kit", "Spiral Wound Gasket"], (1.5, 80)),
    "FLT": ("Filters", ["Inline Filter", "Cartridge Filter", "Strainer", "Bag Filter"], (8, 300)),
}
MATERIALS = ["Brass", "Stainless 316", "Stainless 304", "Carbon Steel", "PVC", "Bronze", "Cast Iron", "Nylon"]
SIZES = ['1/4"', '1/2"', '3/4"', '1"', '1-1/2"', '2"', '3"', '4"']
PRESS = [150, 300, 600, 1000]

catalog = []
counter = {k: 0 for k in CATS}
n = 0
while n < 200:
    code = list(CATS)[n % len(CATS)]
    cname, kinds, (lo, hi) = CATS[code]
    counter[code] += 1
    sku = f"MS-{code}{counter[code] * 100 // 1:04d}" if False else f"MS-{code}{counter[code]*50 + random.randint(0,49):04d}"
    kind, mat, size = random.choice(kinds), random.choice(MATERIALS), random.choice(SIZES)
    price = round(random.uniform(lo, hi), 2)
    specs = {"material": mat, "size": size, "pressure_psi": random.choice(PRESS)}
    if code in ("PMP", "SNS"):
        specs["voltage"] = random.choice(["24VDC", "120VAC", "240VAC"])
    if code == "HOS" and random.random() < 0.4 or (code == "FLT" and random.random() < 0.1):
        specs["hazmat"] = "Class 8 corrosive compatible"
    if code == "PMP" and random.random() < 0.3:
        specs["contains_lithium_battery"] = True
    catalog.append(dict(sku=sku, name=f"{mat} {kind} {size}", category=cname,
                        unit_price=price, stock=random.choice([0, 0, 3, 12, 40, 150, 600, 2500]),
                        specs=json.dumps(specs)))
    n += 1
# ensure unique SKUs
seen = set()
for p in catalog:
    while p["sku"] in seen:
        p["sku"] = p["sku"][:-4] + f"{int(p['sku'][-4:]) + 1:04d}"
    seen.add(p["sku"])
# the example SKU from the brief
catalog[0]["sku"] = "MS-VLV0200"
catalog[0]["name"] = "Brass Ball Valve 1-1/2\""; catalog[0]["specs"] = json.dumps({"material": "Brass", "size": "1-1/2\"", "pressure_psi": 300})
catalog[0]["stock"] = 150
by_sku = {p["sku"]: p for p in catalog}

with open(ROOT / "catalog.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["sku", "name", "category", "unit_price", "stock", "specs"])
    w.writeheader(); w.writerows(catalog)

# ---------------------------------------------------------------- orders
CUSTOMERS = ["Harbor Plumbing Co", "Northgate Mechanical", "Blue Ridge Utilities", "Apex Industrial Services",
             "Lakeside Water District", "Cobalt Process Systems", "Redwood Builders", "Summit HVAC",
             "Pioneer Farms Coop", "Delta Marine Works", "Ironclad Fabrication", "Greenfield Brewing",
             "Orion Chemical Handling", "Maple Street Hardware", "Keystone Facilities"]
CARRIERS = ["UPS Ground", "FedEx Freight", "XPO LTL", "DHL Express", "Local Courier"]
STATUSES = ["delivered"] * 6 + ["shipped", "processing", "backordered", "cancelled", "returned"]

db = ROOT / "orders.db"
if db.exists():
    db.unlink()
con = sqlite3.connect(db)
con.executescript("""
CREATE TABLE orders(id TEXT PRIMARY KEY, customer TEXT, status TEXT, order_date TEXT,
                    ship_date TEXT, delivery_date TEXT, carrier TEXT, total REAL);
CREATE TABLE order_items(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT REFERENCES orders(id),
                         sku TEXT, qty INTEGER, unit_price REAL, line_total REAL);
""")
items_all = []
for i in range(500):
    oid = f"MS-{10001 + i}"
    od = dt.date(2025, 9, 1) + dt.timedelta(days=int(i * 0.9) + random.randint(0, 2))
    status = random.choice(STATUSES)
    ship = od + dt.timedelta(days=random.randint(1, 4)) if status in ("delivered", "shipped", "returned") else None
    deliv = ship + dt.timedelta(days=random.randint(2, 7)) if ship and status in ("delivered", "returned") else None
    carrier = random.choice(CARRIERS) if ship else None
    lines = []
    for p in random.sample(catalog, random.randint(1, 5)):
        qty = random.choice([1, 2, 5, 10, 25, 50, 100])
        lines.append([oid, p["sku"], qty, p["unit_price"], round(qty * p["unit_price"], 2)])
    items_all.append([oid, lines])
    con.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?)",
                (oid, random.choice(CUSTOMERS), status, od.isoformat(),
                 ship.isoformat() if ship else None, deliv.isoformat() if deliv else None, carrier, 0))

# plant 10 pricing mismatches (line price differs from catalog price)
planted = []
picks = random.sample(range(500), 10)
for k, idx in enumerate(picks):
    oid, lines = items_all[idx]
    line = lines[0]
    cat_price = by_sku[line[1]]["unit_price"]
    kind = ["undercharged_10pct", "overcharged_15pct", "stale_old_price", "typo_decimal_shift", "undercharged_25pct"][k % 5]
    factor = {"undercharged_10pct": 0.90, "overcharged_15pct": 1.15, "stale_old_price": 0.82,
              "typo_decimal_shift": 10.0, "undercharged_25pct": 0.75}[kind]
    bad = round(cat_price * factor, 2)
    line[3], line[4] = bad, round(line[2] * bad, 2)
    planted.append(dict(order_id=oid, sku=line[1], qty=line[2], catalog_price=cat_price,
                        charged_price=bad, kind=kind,
                        delta_total=round(line[2] * (bad - cat_price), 2)))

for oid, lines in items_all:
    con.executemany("INSERT INTO order_items(order_id,sku,qty,unit_price,line_total) VALUES(?,?,?,?,?)", lines)
    con.execute("UPDATE orders SET total=? WHERE id=?", (round(sum(l[4] for l in lines), 2), oid))
con.commit(); con.close()
(ROOT / "planted_mismatches.json").write_text(json.dumps(planted, indent=2))

# ---------------------------------------------------------------- policies
POL = ROOT / "policies"; POL.mkdir(exist_ok=True)
docs = {}
docs["01-returns-policy.md"] = """# Returns Policy
**Effective date:** 2024-01-15 | **Owner:** Customer Operations | **Version:** 3.2

## Return window
Standard items may be returned within **30 days** of the delivery date, in original packaging.

## Restocking fees
| Category | Restocking fee |
|---|---|
| Fittings, Fasteners, Gaskets | 10% |
| Valves, Hoses, Filters | 15% |
| Pumps, Sensors | 20% |

## Non-returnable items
Custom-cut hoses, opened gasket kits, and any item marked "special order".
Returns require an RMA number issued by support@mainspringsupply.example.
"""
docs["02-returns-policy-update.md"] = """# Returns Policy Update (Customer Experience Initiative)
**Effective date:** 2025-06-01 | **Owner:** Sales Operations | **Version:** 4.0

## Return window
Standard items may be returned within **45 days** of the delivery date.
Restocking fees are reduced to a flat **10%** on all categories except Pumps (15%).

Note: Customer Operations has not yet retired the 2024 policy document (v3.2).
Returns of custom-cut hoses remain non-returnable.
"""
docs["03-warranty.md"] = """# Warranty Policy
**Effective date:** 2024-03-01

| Category | Warranty period | Coverage |
|---|---|---|
| Pumps | 24 months | Parts and labor credit |
| Sensors | 12 months | Replacement |
| Valves | 12 months | Replacement |
| Hoses, Filters, Gaskets | 90 days | Replacement |
| Fasteners, Fittings | None | Defects reported within 14 days of delivery |

Warranty is void for use outside rated pressure or with incompatible media.
"""
docs["04-shipping-standard.md"] = """# Standard Shipping
**Effective date:** 2024-02-01

Orders placed before 2:00 PM Central ship same business day when in stock.

| Order weight | Carrier | Typical transit |
|---|---|---|
| Under 50 lb | UPS Ground | 2-5 business days |
| 50-150 lb | FedEx Freight | 3-6 business days |
| Over 150 lb or pallet | XPO LTL | 4-8 business days |

Free shipping on orders over $750 (continental US, parcel only).
"""
docs["05-shipping-expedited.md"] = """# Expedited Shipping
**Effective date:** 2024-02-01

Next-day (DHL Express) and 2-day options are available for parcel-size orders under 50 lb.
Expedited surcharge: $35 flat for next-day, $18 for 2-day. Not available for hazardous goods.
Cutoff for next-day: 12:00 PM Central.
"""
docs["06-hazardous-goods.md"] = """# Hazardous Goods Handling
**Effective date:** 2024-05-10

Items whose specs include `hazmat` or `contains_lithium_battery` must ship ground only.
- Hazmat surcharge: $45 per shipment.
- Air shipment is prohibited for Class 8 materials.
- Lithium-battery pumps ship with UN3481 documentation and cannot go via DHL Express.
- Customers must supply a receiving contact with hazmat training for orders over 100 lb.
"""
docs["07-bulk-pricing.md"] = """# Bulk Pricing
**Effective date:** 2025-01-01

| Order subtotal | Discount off list |
|---|---|
| $1,000 - $4,999 | 3% |
| $5,000 - $14,999 | 6% |
| $15,000+ | 10% (requires manager approval) |

Discounts apply to catalog list price and do not stack with promotional pricing.
Fasteners are excluded from bulk discounts.
"""
docs["08-credit-terms.md"] = """# Credit Terms
**Effective date:** 2024-09-01

Approved accounts receive **Net 30** terms. New accounts are prepay for the first 3 orders.
Late invoices accrue 1.5% per month. Credit limit increases require two years of trade references.
Accounts over 60 days past due are placed on shipping hold.
"""
docs["09-backorders.md"] = """# Backorder Handling
**Effective date:** 2024-04-01

Backordered lines ship automatically when stock arrives unless the customer cancels.
Partial shipments are permitted; freight is charged only on the first shipment.
Supplier lead times are posted weekly; default estimate is 14 days.
"""
docs["10-pricing-corrections.md"] = """# Pricing Corrections and Billing Disputes
**Effective date:** 2025-02-15

If an invoice price differs from catalog price at time of order, Billing must issue a credit
or a supplemental invoice within 10 business days. Differences under $5.00 total are waived.
Undercharges over 90 days old are not collected.
"""
docs["11-damaged-freight.md"] = """# Damaged or Lost Freight
**Effective date:** 2024-06-15

Report damage within 5 days of delivery with photos. Lost parcels are declared lost after
7 business days past estimated delivery; replacement ships at no charge.
LTL damage claims are filed by Mainspring Supply with the carrier on the customer's behalf.
"""
docs["12-order-changes.md"] = """# Order Changes and Cancellations
**Effective date:** 2024-07-01

Orders may be changed or cancelled free of charge until status is `shipped`.
After shipment, cancellations are treated as returns under the Returns Policy.
Special-order items cannot be cancelled after processing begins.
"""
for name, body in docs.items():
    (POL / name).write_text(body)

# ---------------------------------------------------------------- emails
EM = ROOT / "emails"; EM.mkdir(exist_ok=True)
con = sqlite3.connect(db)
orders = con.execute("SELECT id, customer, status FROM orders").fetchall()
def sample_order(status=None):
    pool = [o for o in orders if (status is None or o[2] == status)]
    return random.choice(pool)
def prod(cat=None):
    pool = [p for p in catalog if cat is None or p["category"] == cat]
    return random.choice(pool)

emails = []
def add(frm, subj, body, tag):
    emails.append((frm, subj, body, tag))

# order requests (6): clean SKUs
for _ in range(6):
    a, b = prod(), prod()
    add("buyer@harborplumbing.example", "Order request",
        f"Hi,\n\nPlease place an order for {random.choice([5,10,20])} x {a['sku']} and {random.choice([2,4,8])} x {b['sku']}. "
        f"Ship to our usual address. Net 30 please.\n\nThanks,\nDana", "order_request")
# status questions (6)
for _ in range(6):
    o = sample_order()
    add("ap@northgate.example", f"Where is {o[0]}?",
        f"Hello, can you tell me the status of order {o[0]}? We need to schedule receiving.\n\nRegards,\nPriya", "status")
# returns (4)
for _ in range(4):
    o = sample_order("delivered")
    add("ops@bluebridge.example", f"Return for {o[0]}",
        f"We received order {o[0]} and want to return part of it, it was the wrong size. "
        f"How long do we have, and is there a restocking fee?\n\n- Marcus", "return")
# complaints (4)
for _ in range(4):
    o = sample_order("delivered")
    add("manager@apexindustrial.example", f"UNACCEPTABLE - {o[0]}",
        f"Order {o[0]} arrived with a damaged box and one item looks cracked. This is the second time. "
        f"I want a replacement or credit today.\n\nTom Reyes", "complaint")
# policy / hazmat questions (2)
add("safety@orionchem.example", "Hazmat shipping question",
    "Can your chemical hoses go by air? Also is there an extra fee for Class 8 stuff?\n\nElena", "policy")
add("buyer@summithvac.example", "Bulk discount?",
    f"If I order $6,000 of valves and fittings, what discount do we get? Do fasteners count?\n\nJon", "policy")
# messy (8): words not SKUs, multiple intents
brass = [p for p in catalog if "Brass Ball Valve" in p["name"]]
bv = brass[0] if brass else prod("Valves")
pump = prod("Pumps"); filt = prod("Filters"); o1 = sample_order("delivered"); o2 = sample_order("shipped"); o3 = sample_order()
add("joe@maplestreethw.example", "stuff + question",
    f"hey need 12 of those brass ball valves, the {bv['name'].split()[-1]} ones you sent last time, and whatever "
    f"you have for a small diaphragm pump. also where's my last order {o2[0]}?? been a week", "messy")
add("karen@redwood.example", "re: re: return and reorder",
    f"Returning the 2 inch strainers from {o1[0]} (wrong ones). Can you send the correct stainless version instead "
    f"and tell me if I get charged restocking? Also do you still sell the {pump['name']}?", "messy")
add("shop@ironclad.example", "invoice looks wrong",
    f"Invoice for {o3[0]} seems off, I think we were charged a different price than your website shows for "
    f"the {prod()['name']}. Also please cancel order {sample_order('processing')[0]} if it hasn't shipped.", "messy")
add("dave@deltamarine.example", "quick one",
    "need 30 of the 1/2 inch stainless couplings and 30 of the 3/4 inch, plus a couple of the cartridge filters "
    "for the saltwater line. rush if possible, overnight?", "messy")
add("accounts@greenfield.example", "credit terms + order",
    f"We want to open a net 30 account. Meanwhile can you quote 50 of {filt['sku']} and tell me lead time? "
    f"Our last PO was {o3[0]}.", "messy")
add("sue@pioneerfarms.example", "pump died",
    f"The pump from order {o1[0]} quit after 14 months. Is it covered? Also need a replacement hose, 20 foot, "
    f"the black chemical resistant kind, not sure of the part number.", "messy")
add("tim@lakeside.example", "URGENT!!",
    f"Where is {sample_order('backordered')[0]}? If its not coming this week cancel it and ship whatever is in stock "
    f"of {prod()['sku']} instead. Call me.", "messy")
add("info@keystone.example", "lots of questions",
    f"1) status of {sample_order()[0]} 2) can I return opened gasket kits 3) do you ship hazmat via DHL 4) price for 200 "
    f"M8 bolts?", "messy")
while len(emails) < 30:
    o = sample_order()
    add("buyer@cobalt.example", f"Invoice copy {o[0]}", f"Please resend the invoice for {o[0]}.\n\nThanks", "status")

random.shuffle(emails)
manifest = []
for i, (frm, subj, body, tag) in enumerate(emails, 1):
    fn = f"email_{i:02d}.txt"
    (EM / fn).write_text(f"From: {frm}\nTo: orders@mainspringsupply.example\nSubject: {subj}\n\n{body}\n")
    manifest.append(dict(file=fn, intent_tag=tag))
(EM / "_labels.json").write_text(json.dumps(manifest, indent=2))
print("catalog:", len(catalog), "| orders:", 500, "| planted:", len(planted),
      "| policies:", len(docs), "| emails:", len(emails))
