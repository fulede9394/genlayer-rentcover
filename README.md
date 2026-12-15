# RentCover — rental deposit escrow that settles itself

A rental deposit dispute is usually one person's word against another's,
decided by whoever holds the money. RentCover removes the holder from the
decision: the deposit sits on-chain, and the only thing that moves it is a
comparison of two documents both sides agreed to when they were written —
the check-in condition report and the check-out condition report.

## How it works

1. **List.** The landlord lists a tenancy: property name, the deposit in GEN,
   and the tenancy end date. The end date must be a real calendar date in
   `YYYY-MM-DD` form and in the future; malformed or impossible dates
   (such as `zzzzzzzzzz` or `2026-02-30`) are rejected before any escrow
   is accepted.
2. **Fund.** The tenant funds the deposit with a payable call. The full
   deposit is reserved in the contract the moment it lands, so it can never
   be spent or withdrawn while the tenancy is active.
3. **Claim.** After the tenancy ends, the landlord has a seven-day claim
   window — a claim may be filed only after the end date and up to and
   including the date seven days after it — to file ONE deduction claim,
   pinning the check-in and check-out report URLs, the deduction claimed
   and the reason. A second claim on the same deposit is refused, and so
   are claims filed before the end date or after the window closes.
4. **Resolve.** Once a claim is filed, anyone may resolve it.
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
5. **Recover.** No deposit stays locked forever. Once the seven-day claim
   window has closed, the tenant may recover the full deposit in one call
   if no claim was ever filed, or if the filed claim already came back
   `INSUFFICIENT` because its report URLs could not be read. Recovery is
   tenant-only and one-time: it pays the tenant, releases the reservation
   and closes the deposit (and the claim, if any), so it can never pay
   out twice. A filed claim that has never been found unreadable blocks
   recovery and settles by resolution instead.

## Protections

- **Tenant recovery after the claim window.** If the landlord never files
  a claim, or files one whose report URLs stay unreadable, the tenant
  recovers the full deposit once the seven-day window closes — the money
  cannot sit locked indefinitely.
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
  — landlord only, one claim per deposit, only after the end date and
  within seven days of it. Returns the claim id.
- `resolve_claim(claim_id)` — settles a filed claim; returns the verdict
  word.
- `recover_deposit(deposit_id)` — tenant only; after the seven-day claim
  window closes, returns the full deposit when no claim was filed or the
  filed claim came back `INSUFFICIENT`. Returns `RECOVERED`.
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

- Contract: `0x0B8131a036b2EB461c46b4826BBC35e40637991E`
- Deploy tx: `0x18367fb573c8dceac32603a797f770494d9b2870b5bfb4e06091a8a56a95fc37` (2026-12-15; corrected deployment with tenant recovery, claim-window timing and real calendar-date validation)
- Network: GenLayer StudioNet (chain 61999)

## Tests

Full case list with expected and actual results: `tests/test_cases.md`.
Executed on the deployed contract in stages because the contract
enforces its date gates with the agreed current date: list and fund on
2026-12-15 (end date 2026-12-16), file and resolve claims after the end
date inside the seven-day claim window (to 2026-12-23), and tenant
recovery once the window closes (from 2026-12-24). Focused cases cover
invalid end dates, claim-filing timing, early/duplicate/non-tenant
recovery, recovery with no claim and with an unreadable claim, and
recovery blocked by a still-resolvable claim.

## Layout

```
contracts/rent_cover.py   — the contract
app/                      — static dApp (index.html, app.js, style.css)
docs/evidence/            — seeded check-in / check-out condition reports
tests/test_cases.md       — Studio test plan
SUBMISSION.md             — portal submission texts (length-checked)
```
