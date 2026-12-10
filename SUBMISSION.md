# RentCover — portal submission draft (Projects, type 41)

Form: https://portal.genlayer.foundation/submit-contribution/?type=41
Submit with the account that owns this repo. Character counts
verified against the form limits.

## Project name
RentCover

## Primary tag
DeFi

## One-liner (limit 180)
Rental deposit escrow on GenLayer: the deposit is held on-chain, and validators settle deduction claims by comparing the check-in and check-out reports.

## What is this project? (limit 1000)
RentCover is rental deposit escrow that settles itself. A deposit dispute is usually one person's word against another's, decided by whoever holds the money. Here the money sits on-chain: the landlord lists a tenancy (property, deposit, end date), the tenant funds the deposit, and the full amount is reserved the moment it lands. After the tenancy ends, the landlord may file one deduction claim, pinning the check-in and check-out condition report URLs, the deduction claimed and the reason. Validators fetch both reports and judge whether the check-out report documents damage the check-in report does not: FULL_REFUND when there is no new damage, PARTIAL_DEDUCTION when the damage is real but limited, FULL_DEDUCTION when it is severe and extensive, and INSUFFICIENT when a report cannot be read — in which case nothing moves and the claim stays pending. The split executes in the same resolution, and the owner can never withdraw reserved deposits.

## How-to steps
1. Open the live demo (Website link below). The contract balance, reserved deposits, deposits and claims load from the contract with no wallet connected.
2. Read claim 0 (12 Maple Court): PARTIAL_DEDUCTION — the tenant is refunded 6 GEN and the landlord is paid 4 GEN — with the evidence naming the hole in the wall, cracked tiles and broken oven door.
3. Read claim 1 (7 Birch Lane): FULL_REFUND — the check-out report shows no new damage, so the full 10 GEN went back to the tenant. Claim 2 (21 Cedar Road, fire and flood damage) is still PENDING: its resolution returned UNDETERMINED four times, so nothing moved and it can be retried.
4. Read claim 3: still PENDING after an INSUFFICIENT outcome — its check-out URL does not exist, so nothing moved and it can be retried.
5. Or run your own cycle: list a tenancy, fund the deposit from a second account, file a claim with two report URLs, and resolve it after the end date.

## Expected verification outcome (limit 500, stewards only)
Claim 0 (12 Maple Court, 10 GEN deposit, 4 GEN claimed) resolves PARTIAL_DEDUCTION: tenant refunded 6 GEN, landlord paid 4 GEN. Claim 1 (7 Birch Lane) resolves FULL_REFUND, the full 10 GEN back to the tenant. Claim 2 (21 Cedar Road) is still PENDING after four UNDETERMINED resolutions; its 10 GEN stays reserved, retryable. Claim 3 (unreadable check-out URL) returned INSUFFICIENT and stays PENDING. A second claim, a premature resolution and an over-reservation withdrawal are all rejected.

## Website (required)
https://genlayer-rentcover.vercel.app/

## GitHub
https://github.com/fulede9394/genlayer-rentcover

## Contract link (optional field)
https://explorer-studio.genlayer.com/address/0xC7831B873C50C9c2C9D623D866fe8cf3728c72a3

## Evidence
- GitHub Repository (required): https://github.com/fulede9394/genlayer-rentcover
- GenLayer Explorer Contract: https://explorer-studio.genlayer.com/address/0xC7831B873C50C9c2C9D623D866fe8cf3728c72a3

## Logo
Optional in the form — none yet; one can be generated before submitting.
