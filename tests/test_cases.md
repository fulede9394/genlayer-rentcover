# RentCover — test cases

Deployment under test:
`0x0B8131a036b2EB461c46b4826BBC35e40637991E`
(deploy tx
`0x18367fb573c8dceac32603a797f770494d9b2870b5bfb4e06091a8a56a95fc37`,
2026-12-15). This is the corrected deployment: tenant recovery
after the claim window, claim-filing timing enforced in the
contract, and real calendar end-date validation.

Run in GenLayer Studio after deploying
`contracts/rent_cover.py` (no constructor args), or against the
deployment above with `genlayer-js`. Payable calls need the
value noted. Use account A as deployer/landlord/owner, account
B as tenant, account C as an unrelated third party.

## Timing rules under test

- End date must be a real calendar date in `YYYY-MM-DD` form
  and in the future when the tenancy is listed.
- A claim may be filed only after the end date and up to and
  including seven days after it (the claim window).
- Tenant recovery opens the day after the window closes, and
  only when no claim was filed or the filed claim already came
  back `INSUFFICIENT` (unreadable report URLs).

Seeded run: listed and funded 2026-12-15, end date 2026-12-16,
claim deadline 2026-12-23, recovery opens 2026-12-24. Shift
the dates to the actual deployment day.

## Test instance for the date-gated recovery cases

The recovery cases (stage 3) are gated by the contract's own
dates: on the shipped deployment they cannot execute before
2026-12-24. To verify the recovery paths ahead of the steward
reply deadline, a second instance of the same source was
deployed with a single constant changed —
`CLAIM_WINDOW_DAYS` 7 → 1 — and nothing else:

`0xBDDaeA7DbD71081DB947042Dfb7852E3d3E7E542`
(deploy tx
`0x852c84821365e008d76a133c53d4b7395ceeab9ff998248c9ad5cca563a7fa65`,
2026-12-15).

It is seeded identically to the shipped deployment (same six
deposits, same funding, same evidence pairs, end date
2026-12-16), so its claim deadline is 2026-12-17 and recovery
opens 2026-12-18 (confirmed on-chain via `get_deposit`:
`claim_deadline` 2026-12-17, `recovery_opens` 2026-12-18).
Stages 2 and 3 run on the test instance on 2026-12-17/18; the
same stages run on the shipped deployment on 2026-12-17
(stage 2) and 2026-12-24 (stage 3), and those results are
recorded here as they land.

Test-instance stage 1, verified 2026-12-15, all as expected:
invalid end dates `zzzzzzzzzz` (tx 0x996d1c78…), `2026-02-30`
(tx 0x0ca0ad6c…) and past date `2026-12-01` (tx 0xdde6f802…)
rejected, deposit count stayed 0; six deposits created and
funded (deposit 0 with 11 GEN, deposits 1–5 with 10 GEN;
balance 61 GEN, reserved 60 GEN); underpaid funding
(tx 0x3d95ffe0…) and repeat funding (tx 0x60532142…)
rejected; claim before the end date rejected from landlord
(tx 0xf1ede61a…) and tenant (tx 0x11dce8da…); early recovery
rejected from tenant (tx 0xac4a925b…), stranger
(tx 0x5ff21c16…) and landlord (tx 0xa16a4115…); owner
withdrew the free 1 GEN (tx 0xb3ff428f…), second withdrawal
(tx 0x0f75d8d8…) and non-owner withdrawal (tx 0x70739470…)
rejected. Final seeded state: balance 60 GEN, reserved
60 GEN, all six deposits `ACTIVE`, claim count 0.

## Evidence

Condition reports in this repo under `docs/evidence/`, fetched
as plain text from `raw.githubusercontent.com` (base
`https://raw.githubusercontent.com/fulede9394/genlayer-rentcover/main/docs/evidence/`):

- `checkin-1.txt` / `checkout-1.txt` — new damage (hole in the
  wall, cracked tiles, broken oven door) → `PARTIAL_DEDUCTION`
- `checkin-2.txt` / `checkout-2.txt` — same condition, only
  pre-existing wear → `FULL_REFUND`
- `checkin-3.txt` / `checkout-3.txt` — fire and flood damage
  → `FULL_DEDUCTION`
- `checkout-missing.txt` does not exist (HTTP 404) →
  `INSUFFICIENT`

## Stage 1 — list, fund, timing guards (2026-12-15)

1. Invalid end dates — each `create_deposit("12 Maple Court,
   Flat 4B", 10, <date>)` rejected on-chain, nothing stored
   (`get_deposit_count()` still 0):
   - `zzzzzzzzzz` ✓ (tx 0xb3415e1e…, execution ERROR)
   - `2026-02-30` ✓ (tx 0x8f8b070d…, execution ERROR)
   - `2026-13-01` ✓ (tx 0x6761ac60…, execution ERROR)
   - `2026-12-01` (real date, in the past) ✓ rejected
     ("tenancy end date must be in the future",
     tx 0xa0b1e9e3…, execution ERROR)
2. Create six deposits of 10 GEN, end date 2026-12-16, from
   A: 0 "12 Maple Court, Flat 4B", 1 "7 Birch Lane, Flat
   2A", 2 "21 Cedar Road, House", 3 "9 Elm Street, Flat
   1C", 4 "3 Willow Close, Flat 9" (no claim will be filed),
   5 "18 Aspen Grove, House" (claim filed, left pending).
   ✓ Verified 2026-12-15, ids 0–5.
3. `fund_deposit(0)` from B with value 2 GEN — expect
   rejection ("deposit underpaid"). ✓ Verified 2026-12-15.
4. Fund from B: deposit 0 with 11 GEN (1 GEN overpay leaves
   free balance for the withdrawal cases), deposits 1–5
   with 10 GEN each. Expect reserved 60 GEN, balance 61 GEN,
   all deposits `ACTIVE`. ✓ Verified 2026-12-15.
5. `fund_deposit(0)` again — expect rejection ("deposit is
   not awaiting funding"). ✓ Verified 2026-12-15.
6. Claim before the end date: A `file_claim(0, checkin-1,
   checkout-1, 4, "…")` on 2026-12-15 — expect rejection
   ("claims are filed after the end date").
   ✓ Rejected on-chain (tx 0x48e7c958…, execution ERROR).
   The same call from B (tenant) is rejected ("only the
   landlord can file a deduction claim", tx 0x44237ab4…).
7. Early recovery: B `recover_deposit(4)` before the window
   closes — expect rejection ("recovery is not open yet").
   ✓ Rejected on-chain (tx 0xb3ef1a93…, execution ERROR).
   Recovery attempts by C (stranger) and by A (landlord)
   are likewise rejected ("only the tenant can recover
   this deposit").
8. Owner `withdraw(1 GEN)` — the exact free part (balance
   61, reserved 60) — succeeds, leaving 60 GEN. A second
   `withdraw(1 GEN)` is rejected (would eat into reserved
   deposits), as is `withdraw(1 GEN)` from B ("only the
   owner can withdraw"). Withdrawals are capped against
   the contract's own ledger, so the second call is
   rejected even before the first payout finalizes.
   ✓ Verified 2026-12-15 (withdraw tx 0x94d549f2…;
   over-reservation tx 0x23586413… execution ERROR;
   final balance 60 GEN, reserved 60 GEN).

## Stage 2 — file and resolve claims (2026-12-17, inside the window; both instances)

9. B `file_claim(0, …)` — rejected (tenant cannot file).
   A `file_claim(0, checkin-1, checkout-1, 11, "…")` —
   rejected ("deduction cannot exceed the deposit").
10. File claims from A: claim 0 on deposit 0
    (checkin-1/checkout-1, deduction 4), claim 1 on
    deposit 1 (checkin-2/checkout-2, deduction 2), claim 2
    on deposit 2 (checkin-3/checkout-3, deduction 10),
    claim 3 on deposit 3 (checkin-2/checkout-missing,
    deduction 2), claim 4 on deposit 5
    (checkin-1/checkout-1, deduction 4; left pending for
    the recovery-blocked case). Deposit 4 gets no claim.
11. Second `file_claim(0, …)` — rejected ("a claim has
    already been filed"). `file_claim(99, …)` — rejected
    ("unknown deposit").
12. `resolve_claim(0)` — expect `PARTIAL_DEDUCTION`,
    tenant 6 GEN, landlord 4 GEN, reserved 50.
13. `resolve_claim(1)` — expect `FULL_REFUND`, tenant
    10 GEN, landlord 0, reserved 40.
14. `resolve_claim(2)` — expect `FULL_DEDUCTION`, tenant
    0, landlord 10 GEN, reserved 30. (The claimed
    deduction equals the deposit, so a partial/full label
    split cannot occur: both words pay the landlord the
    full deposit and the contract collapses them.)
15. `resolve_claim(3)` — expect `INSUFFICIENT`, claim still
    `PENDING` with `insufficient_recorded` 1, no payouts,
    reserved still 30.
16. `resolve_claim(0)` again — rejected ("claim already
    resolved"). `resolve_claim(99)` — rejected ("unknown
    claim").

## Stage 3 — recovery after the window (test instance 2026-12-18; shipped deployment 2026-12-24)

17. Late claim: A `file_claim(4, checkin-1, checkout-1, 4,
    "…")` after the claim deadline (2026-12-17 on the test
    instance, 2026-12-23 on the shipped deployment) — expect
    rejection ("claim window has closed").
18. No-claim recovery: B `recover_deposit(4)` — expect
    `RECOVERED`, tenant paid the full 10 GEN, deposit 4
    `RECOVERED`, reserved drops by 10. A second
    `recover_deposit(4)` is rejected (duplicate payout
    impossible).
19. Unreadable-claim recovery: C `recover_deposit(3)` —
    rejected (not the tenant). B `recover_deposit(3)` —
    expect `RECOVERED`, tenant paid 10 GEN, claim 3
    `RECOVERED`, reserved drops by 10.
    `resolve_claim(3)` afterwards is rejected (deposit no
    longer active / claim already resolved).
20. Recovery blocked by a resolvable claim: B
    `recover_deposit(5)` — expect rejection (claim 4 was
    filed in the window and never found unreadable; it
    must settle by resolution).
21. `resolve_claim(4)` — expect `PARTIAL_DEDUCTION`,
    tenant 6 GEN, landlord 4 GEN.
22. Owner `withdraw(1 GEN)` — rejected: final balance and
    reserved are both 0.

Expected final state: deposits 0, 1, 2, 5 `RESOLVED`,
deposits 3, 4 `RECOVERED`, balance 0, reserved 0.
