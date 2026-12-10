# RentCover — test cases

Run manually in GenLayer Studio after deploying
`contracts/rent_cover.py` (no constructor args). Payable
calls need the value field set as noted. Use two Studio
wallet accounts: account A (the deployer, acting as
landlord) and account B (acting as tenant). Switch
accounts from Studio's wallet menu.

## Setup note

The seeded claims use condition reports stored in this
repo under `docs/evidence/` and fetched as plain text
from `raw.githubusercontent.com`. Those URLs only resolve
once this repo is pushed to GitHub — push first, then run
these tests. The report URLs (base
`https://raw.githubusercontent.com/fulede9394/genlayer-rentcover/main/docs/evidence/`):

- `checkin-1.txt` / `checkout-1.txt` — new damage at
  check-out (hole in the wall, cracked tiles, broken oven
  door)
- `checkin-2.txt` / `checkout-2.txt` — same condition,
  only pre-existing wear
- `checkin-3.txt` / `checkout-3.txt` — fire and flood
  damage across the house

## Two-day rhythm

The contract enforces both date gates with the agreed
current date: a tenancy end date must be in the future
when the deposit is listed, and a claim can only be
resolved after the end date. So run the cases in two
batches. The concrete dates below assume deployment on
2026-12-07 — shift them to the actual deployment day
(end date = tomorrow, resolve the day after).

## Day one — list, fund, file (end date 2026-12-08)

Seeded state to build: four deposits of 10 GEN each,
all with end date 2026-12-08.

1. `create_deposit("12 Maple Court, Flat 4B", 10,
   "2026-12-01")` (an end date in the past) — expect
   rejection ("tenancy end date must be in the future").
   ✓ Verified 2026-12-07 (tx 0xcd6a8766…).
2. `create_deposit("12 Maple Court, Flat 4B", 10,
   "2026-12-08")` from account A — expect deposit id 0.
   Repeat for deposits 1 ("7 Birch Lane, Flat 2A"), 2
   ("21 Cedar Road, House") and 3 ("9 Elm Street, Flat
   1C"), all 10 GEN, end date 2026-12-08.
   ✓ Verified 2026-12-07, deposits 0–3 created, count 4.
3. `fund_deposit(0)` from account B with value 9 GEN —
   expect rejection ("deposit underpaid: send the full
   agreed deposit").
   ✓ Verified 2026-12-07 (B sent 2 GEN — same assertion; B
   held only 2.1 GEN at the time, tx 0x9312ae60…).
4. `fund_deposit(0)` from account B with value 11 GEN
   (1 GEN overpay, deliberate: it leaves 1 GEN of free
   balance for the withdrawal cases) — expect deposit 0
   `ACTIVE`, `get_reserved_gen()` 10.
   ✓ Verified 2026-12-07 (tx 0x63715b82…; faucet funded B
   with 4×10 GEN first).
5. `fund_deposit(1)`, `fund_deposit(2)`,
   `fund_deposit(3)` from account B with value 10 GEN
   each — expect `get_reserved_gen()` 40 and the contract
   balance 41 GEN.
   ✓ Verified 2026-12-07 (txs 0x3cf1ceb1…, 0x0c139c1e…,
   0x5325355b…; reserved 40, balance 41 GEN).
6. `fund_deposit(0)` again — expect rejection ("deposit
   is not awaiting funding").
   ✓ Verified 2026-12-07 (tx 0x36afeb71…).
7. `file_claim(0, checkin-1, checkout-1, 4, "Hole in
   living-room wall, cracked bathroom tiles, broken
   oven door")` from account B (the tenant) — expect
   rejection ("only the landlord can file a deduction
   claim").
   ✓ Verified 2026-12-08 (tx 0x930ee0e1…).
8. `file_claim(0, checkin-1, checkout-1, 11, "…")`
   from account A — expect rejection ("deduction cannot
   exceed the deposit").
   ✓ Verified 2026-12-08 (tx 0x3a4bdca8…).
9. `file_claim(0, checkin-1, checkout-1, 4, "Hole in
   living-room wall, cracked bathroom tiles, broken
   oven door")` from account A — expect claim id 0.
   File claim 1 on deposit 1 (checkin-2/checkout-2,
   deduction 2, "Scuffed paintwork"), claim 2 on
   deposit 2 (checkin-3/checkout-3, deduction 10,
   "Fire and flood damage throughout the house"), and
   claim 3 on deposit 3 with the check-in URL
   `checkin-2.txt` and a check-out URL that does not
   exist (`.../docs/evidence/checkout-missing.txt`,
   deduction 2, "Stained carpet").
   ✓ Verified 2026-12-08, claims 0–3 filed (txs
   0xfa1f93b2…, 0x4d9fa7c5…, 0x511e65db…, 0x215b7fb3…),
   claim count 4, reserved 40 GEN.
10. `file_claim(0, …)` a second time from account A —
    expect rejection ("a claim has already been filed on
    this deposit").
    ✓ Verified 2026-12-08 (tx 0x2dc09baa…).
11. `resolve_claim(0)` while the tenancy is still
    running (2026-12-07, end date 2026-12-08) — expect
    rejection ("tenancy has not ended yet: claims settle
    after the end date") and `get_claim_status(0)` still
    `PENDING`.
    ✓ Verified 2026-12-08 (tx 0x083ca74a…, status PENDING).
12. Owner `withdraw(1 GEN)` — the exact free part
    (balance 41, reserved 40) — succeeds, leaving the
    balance at exactly 40 GEN. Owner `withdraw(1 GEN)`
    again — expect rejection ("amount exceeds the balance
    that is not reserved for active deposits").
    ✓ Verified 2026-12-07 (tx 0x1a6bc3f6… success, balance
    exactly 40 GEN; second attempt tx 0xe3d2371e… rejected).
13. `withdraw(1 GEN)` from account B — expect rejection
    ("only the owner can withdraw").
    ✓ Verified 2026-12-07 (tx 0x4253ccfe…).

## Day two — resolve (2026-12-09, after the end date)

14. `resolve_claim(0)` — expect `PARTIAL_DEDUCTION`,
    `tenant_paid_wei` 6000000000000000000 (6 GEN),
    `landlord_paid_wei` 4000000000000000000 (4 GEN),
    deposit 0 `RESOLVED`, `get_reserved_gen()` 30.
    Evidence names the hole in the wall, the cracked
    tiles and the broken oven door as new damage.
    ✓ Verified 2026-12-09 (tx 0x662b6448…; PARTIAL_DEDUCTION,
    tenant 6 GEN, landlord 4 GEN).
15. `resolve_claim(1)` — expect `FULL_REFUND`,
    `tenant_paid_wei` 10000000000000000000 (10 GEN),
    `landlord_paid_wei` 0, `get_reserved_gen()` 20.
    Evidence states the check-out report shows no new
    damage beyond the pre-existing scuff.
    ✓ Verified 2026-12-09 (first attempt tx 0x332413cb…
    UNDETERMINED; retry tx 0xf6414bc2… FULL_REFUND,
    tenant 10 GEN).
16. `resolve_claim(2)` — expect `FULL_DEDUCTION`,
    `tenant_paid_wei` 0, `landlord_paid_wei`
    10000000000000000000 (10 GEN), `get_reserved_gen()`
    10. Evidence names the fire and flood damage.
    ✗ NOT verified 2026-12-09: all four attempts came back
    UNDETERMINED (txs 0x256f3eac…, 0xbc546c25…,
    0x2d89b803…, 0x1743209e…);
    claim 2 is still PENDING with no payout and reserved
    stays 20 GEN after cases 14-15. A later retry is still
    possible since the claim remains pending.
17. `resolve_claim(3)` — expect `INSUFFICIENT`, the
    claim still `PENDING`, no payouts, and
    `get_reserved_gen()` still 10: the check-out URL
    returns 404, so no report could be read and nothing
    moved. The claim can be retried once a readable
    report URL exists.
    ✓ Verified 2026-12-09 (tx 0x519f52bc…; claim 3 still
    PENDING, no payouts, evidence notes the check-out
    report is missing/unreadable).
18. `resolve_claim(0)` again — expect rejection ("claim
    already resolved").
    ✓ Verified 2026-12-09 (tx 0xf0756a4e…).
19. `resolve_claim(99)` — expect rejection ("unknown
    claim").
    ✓ Verified 2026-12-09 (tx 0x0f5b745c…).
20. `file_claim(99, …)` — expect rejection ("unknown
    deposit").
    ✓ Verified 2026-12-09 (tx 0x4adbbc10…).

Final state (actual, 2026-12-09): deposits 0–1 resolved,
deposits 2–3 active with pending claims (case 16
UNDETERMINED four times; case 17 INSUFFICIENT), balance
20 GEN, reserved 20 GEN. The planned final state
(deposits 0–2 resolved, balance/reserved 10 GEN) is
reached only once claim 2 settles on a later retry.
