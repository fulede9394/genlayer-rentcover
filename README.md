# RentCover — rental deposit escrow that settles itself

A rental deposit dispute is usually one person's word against another's,
decided by whoever holds the money. RentCover removes the holder from the
decision: the deposit sits on-chain, and the only thing that moves it is a
comparison of two documents both sides agreed to when they were written —
the check-in condition report and the check-out condition report.

## How it works

1. **List.** The landlord lists a tenancy: property name, the deposit in GEN,
   and the tenancy end date (which must be in the future).
2. **Fund.** The tenant funds the deposit with a payable call. The full
   deposit is reserved in the contract the moment it lands, so it can never
   be spent or withdrawn while the tenancy is active.
3. **Claim.** After the tenancy ends, the landlord may file ONE deduction
   claim, pinning the check-in and check-out report URLs, the deduction
   claimed and the reason. A second claim on the same deposit is refused.
4. **Resolve.** Once the end date has passed, anyone may resolve the claim.
   Validators fetch BOTH reports and judge whether the check-out report
   documents damage the check-in report does not:

   | Verdict | Meaning | Split |
   |---|---|---|
   | `FULL_REFUND` | No new damage beyond fair wear and tear | Whole deposit back to the tenant |
   | `PARTIAL_DEDUCTION` | Real new damage, limited in scope | Landlord paid the claimed deduction, tenant refunded the rest |
   | `FULL_DEDUCTION` | Severe, extensive new damage | Whole deposit to the landlord |
   | `INSUFFICIENT` | A report could not be read, or the two cannot be compared | Nothing moves; the claim stays pending and retryable |

   The split executes in the same resolution call. One resolution per
   deposit: once a claim is resolved, the deposit is closed.

## Protections

- **One claim per deposit.** The contract refuses a second claim on a
  deposit that already has one, and a resolved deposit can never be
  claimed again.
- **Settlement only after the tenancy ends.** A premature resolution is
  rejected and the claim stays pending, so it can be settled later.
- **Deposits are reserved, never overdrawn.** Funding reserves the full
  deposit; the owner may only withdraw GEN that is not reserved for
  active deposits, so an accepted deposit can never be drained before it
  settles.
- **Evidence before verdict.** The verdict word is agreed under
  `strict_eq`; the evidence — what each report says, room by room — is
  agreed under `prompt_comparative` and stored with the claim.

## Contract

`contracts/rent_cover.py` — `RentCover`, no constructor args.

- `create_deposit(property_name, deposit_gen, end_date)` — landlord lists a
  tenancy. Returns the deposit id.
- `fund_deposit(deposit_id)` — payable; the tenant pays the agreed deposit
  into escrow. Returns the contract balance.
- `file_claim(deposit_id, checkin_url, checkout_url, deduction_gen, reason)`
  — landlord only, one claim per deposit. Returns the claim id.
- `resolve_claim(claim_id)` — settles after the end date; returns the
  verdict word.
- `withdraw(amount_wei)` — owner only, capped at the unreserved balance.
- Views: `get_deposit`, `get_claim`, `get_claim_status`, `get_balance`,
  `get_reserved_gen`, `get_deposit_count`, `get_claim_count`.

## Evidence

The seeded test claims use condition reports stored in this repo under
`docs/evidence/` and fetched as plain text from `raw.githubusercontent.com`
(verified fetchable):

- Pair 1 — clean check-in, new damage at check-out (hole in the living-room
  wall, cracked bathroom tiles, broken oven door) → `PARTIAL_DEDUCTION`.
- Pair 2 — same condition at check-in and check-out, only pre-existing wear
  → `FULL_REFUND`.
- Pair 3 — clean check-in, fire and flood damage across the house at
  check-out → `FULL_DEDUCTION`.
- The `INSUFFICIENT` case files a claim whose check-out URL does not exist
  (HTTP 404), so no report can be read.

The report URLs only resolve once this repo is pushed to GitHub — run the
Studio tests after the push.

## Demo

The dApp in `app/` (static site: `index.html`, `app.js`, `style.css`) drives
the full lifecycle — list, fund, file a claim, resolve — against the
contract on StudioNet through `genlayer-js`. Deploy it on Vercel with the
root directory set to `app`.

- Demo: https://genlayer-rentcover.vercel.app/
- GitHub: https://github.com/fulede9394/genlayer-rentcover

## Deployed

- Contract: `0xC7831B873C50C9c2C9D623D866fe8cf3728c72a3`
- Deploy tx: `0xed490d30bd7f582ac06eee675cc24e4b2029677aea359091b665ad5375020d26` (FINALIZED, 2026-12-07)
- Network: GenLayer StudioNet (chain 61999)

## Tests

Full case list with expected and actual results: `tests/test_cases.md`.
Executed in GenLayer Studio on the deployed contract over a two-day
rhythm (list, fund and file on 2026-12-07/08; resolve after the end
date on 2026-12-09) because the contract enforces both gates with the
agreed current date. Day-1 cases 1–13 all passed. Day-2: claim 0
PARTIAL_DEDUCTION (tenant 6 GEN / landlord 4 GEN), claim 1 FULL_REFUND
(10 GEN, after one UNDETERMINED retry), claim 3 INSUFFICIENT and still
PENDING (unreadable check-out URL), and the duplicate/unknown
rejections all verified. Claim 2 (fire and flood, FULL_DEDUCTION
expected) came back UNDETERMINED on all four attempts and is still
PENDING with its 10 GEN reserved; it can be retried. Current state:
balance 20 GEN, reserved 20 GEN.

## Layout

```
contracts/rent_cover.py   — the contract
app/                      — static dApp (index.html, app.js, style.css)
docs/evidence/            — seeded check-in / check-out condition reports
tests/test_cases.md       — Studio test plan
SUBMISSION.md             — portal submission texts (length-checked)
```
