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
RentCover is rental deposit escrow that settles itself. The landlord lists a tenancy (property, deposit, real calendar end date), the tenant funds the deposit, and the full amount is reserved the moment it lands. After the tenancy ends, the landlord has seven days to file one deduction claim, pinning the check-in and check-out report URLs. Validators fetch both reports: FULL_REFUND for no new damage, PARTIAL_DEDUCTION for real but limited damage, FULL_DEDUCTION for severe damage, INSUFFICIENT when a report cannot be read. The split executes in the same resolution. No deposit stays locked: once the seven-day window closes, the tenant recovers the full deposit if no claim was filed or the claim came back unreadable. The owner can never withdraw reserved deposits.

## How-to steps
1. Open the live demo (Website link below). The contract balance, reserved deposits, deposits and claims load from the contract with no wallet connected.
2. Read claim 0 (12 Maple Court): PARTIAL_DEDUCTION — tenant refunded 6 GEN, landlord paid 4 GEN — with evidence naming the hole in the wall, cracked tiles and broken oven door.
3. Read claim 1 (7 Birch Lane): FULL_REFUND, the full 10 GEN back to the tenant. Claim 2 (21 Cedar Road, fire and flood) settles the full deposit to the landlord.
4. Read deposits 3 and 4: RECOVERED — deposit 3's claim came back INSUFFICIENT (unreadable check-out URL) and deposit 4 never had a claim, so after the seven-day claim window closed the tenant recovered both deposits in full from the app.
5. Or run your own cycle: list a tenancy, fund it from a second account, file a claim after the end date, and resolve it — or recover the deposit after the claim window.

## Expected verification outcome (limit 500, stewards only)
Claim 0 PARTIAL_DEDUCTION (tenant 6 GEN, landlord 4 GEN); claim 1 FULL_REFUND (10 GEN to tenant); claim 2 FULL_DEDUCTION (10 GEN to landlord). Deposit 3 (unreadable claim) and deposit 4 (no claim) are RECOVERED by the tenant after the seven-day window; duplicate, early and non-tenant recovery, late claims and invalid end dates are rejected.

## Website (required)
https://genlayer-rentcover.vercel.app/

## GitHub
https://github.com/fulede9394/genlayer-rentcover

## Contract link (optional field)
https://explorer-studio.genlayer.com/address/0x0B8131a036b2EB461c46b4826BBC35e40637991E

## Evidence
- GitHub Repository (required): https://github.com/fulede9394/genlayer-rentcover
- GenLayer Explorer Contract: https://explorer-studio.genlayer.com/address/0x0B8131a036b2EB461c46b4826BBC35e40637991E

## Logo
Optional in the form — none yet; one can be generated before submitting.
