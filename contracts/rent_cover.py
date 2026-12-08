# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *
import typing


@gl.evm.contract_interface
class _Wallet:
    class View:
        pass

    class Write:
        pass


def _pay(recipient: Address, amount: u256) -> None:
    # An account lives on the chain layer, so paying it is an
    # external message: it goes through this contract's ghost
    # contract and is delivered when the transaction finalizes.
    if int(amount) > 0:
        _Wallet(recipient).emit_transfer(value=amount)


def _extract_date(page: str, marker: str) -> str:
    # Pull a YYYY-MM-DD date out of a JSON page, right after the
    # given marker. Returns "" when the marker or a well-formed
    # date is not there.
    if page == "":
        return ""
    parts = page.split(marker)
    if len(parts) < 2:
        return ""
    cand = parts[1][:10]
    if len(cand) != 10:
        return ""
    if cand[4] != "-" or cand[7] != "-":
        return ""
    digits = cand[:4] + cand[5:7] + cand[8:10]
    if not digits.isdigit():
        return ""
    return cand


def fetch_today() -> str:
    # The current UTC date, read from public time sources. Two
    # independent sources are tried in order; the caller agrees
    # the result under strict_eq, so every validator must land
    # on the same date. Returns "" when neither source answers
    # readably - callers treat that as a safe, retryable failure,
    # never as a licence to skip the date rules.
    try:
        page = gl.nondet.web.render(
            "https://api.open-meteo.com/v1/forecast?latitude=51.50&longitude=0.00&current=temperature_2m&timezone=UTC",
            mode="text",
        )
    except Exception:
        page = ""
    found = _extract_date(page, '"current":{"time":"')
    if found == "":
        found = _extract_date(page, '"time": "')
    if found != "":
        return found
    try:
        page = gl.nondet.web.render(
            "https://worldtime.timezone.io/api/timezone/Etc/UTC",
            mode="text",
        )
    except Exception:
        page = ""
    found = _extract_date(page, '"utc_datetime": "')
    if found == "":
        found = _extract_date(page, '"datetime": "')
    return found


class RentCover(gl.Contract):
    """
    RentCover - a rental deposit held in escrow, settled by
    comparing two condition reports.

    A deposit dispute is usually one person's word against
    another's: the landlord says the flat was damaged, the
    tenant says it was already like that, and whoever holds
    the money decides. This contract removes the holder from
    the decision. The deposit sits on-chain, and the only
    thing that moves it is a comparison of two documents
    that both sides agreed to at the time they were written:
    the check-in condition report and the check-out
    condition report.

    The lifecycle is:

      1. The landlord lists a tenancy: property name, the
         deposit in GEN, and the tenancy end date. The
         deposit must end in the future - nobody escrows a
         deposit for a tenancy that is already over.
      2. The tenant funds the deposit with a payable call.
         The full deposit is reserved in the contract the
         moment it lands, so it can never be spent, lent
         or withdrawn while the tenancy is active.
      3. After the tenancy ends, the landlord may file ONE
         deduction claim, pinning the two report URLs, the
         deduction claimed and the reason. A second claim
         on the same deposit is refused.
      4. Once the end date has passed, anyone may resolve
         the claim. Validators fetch BOTH reports and judge
         whether the check-out report documents damage that
         the check-in report does not:

           FULL_REFUND        - no new damage beyond fair
                                wear and tear; the whole
                                deposit goes back to the
                                tenant
           PARTIAL_DEDUCTION  - real new damage, limited in
                                scope; the landlord is paid
                                the claimed deduction and
                                the tenant is refunded the
                                rest
           FULL_DEDUCTION     - severe, extensive new damage
                                that plainly wipes out the
                                whole deposit; the landlord
                                is paid the full deposit
           INSUFFICIENT       - a report could not be read,
                                or the two reports cannot be
                                compared; nothing moves and
                                the claim stays pending so it
                                can be retried

         The split executes in the same resolution call.
         One resolution per deposit: once a claim is
         resolved, the deposit is closed and no further
         claim can be filed against it.

    The verdict word is agreed under strict_eq; the
    evidence - what each report says, room by room - is
    agreed under prompt_comparative and stored with the
    claim, so anyone can re-check what the split rests on.
    The contract owner may only withdraw GEN that is not
    reserved for active deposits, so an accepted deposit
    can never be drained before it settles.
    """

    owner: Address

    deposit_count: u256
    prop_names: TreeMap[u256, str]
    landlords: TreeMap[u256, Address]
    tenants: TreeMap[u256, Address]
    deposit_gens: TreeMap[u256, str]
    end_dates: TreeMap[u256, str]
    deposit_statuses: TreeMap[u256, str]
    deposit_claimed: TreeMap[u256, str]
    reserved_gen: u256

    claim_count: u256
    claim_deposits: TreeMap[u256, u256]
    claim_checkins: TreeMap[u256, str]
    claim_checkouts: TreeMap[u256, str]
    claim_deductions: TreeMap[u256, str]
    claim_reasons: TreeMap[u256, str]
    claim_statuses: TreeMap[u256, str]
    claim_evidence: TreeMap[u256, str]
    claim_tenant_paid: TreeMap[u256, str]
    claim_landlord_paid: TreeMap[u256, str]

    OPEN = "OPEN"
    ACTIVE = "ACTIVE"
    RESOLVED = "RESOLVED"

    PENDING = "PENDING"
    FULL_REFUND = "FULL_REFUND"
    PARTIAL_DEDUCTION = "PARTIAL_DEDUCTION"
    FULL_DEDUCTION = "FULL_DEDUCTION"
    INSUFFICIENT = "INSUFFICIENT"

    def __init__(self):
        self.owner = gl.message.sender_address
        self.deposit_count = u256(0)
        self.claim_count = u256(0)
        self.reserved_gen = u256(0)

    @gl.public.write
    def create_deposit(
        self, property_name: str, deposit_gen: int, end_date: str
    ) -> int:
        property_name = property_name.strip()
        end_date = end_date.strip()

        assert len(property_name) >= 2, "property name too short"
        assert len(property_name) <= 80, "property name too long"
        assert deposit_gen >= 1, "deposit must be at least 1 GEN"
        assert deposit_gen <= 100000, "deposit too large"
        assert len(end_date) == 10, "end date must be YYYY-MM-DD"

        # The tenancy must end in the future: the deposit
        # is escrow for a tenancy that is still running.
        today = gl.eq_principle.strict_eq(fetch_today)
        assert today != "", "current date could not be confirmed"
        assert end_date > today, "tenancy end date must be in the future"

        did = self.deposit_count
        self.prop_names[did] = property_name
        self.landlords[did] = gl.message.sender_address
        self.tenants[did] = gl.message.sender_address
        self.deposit_gens[did] = str(deposit_gen)
        self.end_dates[did] = end_date
        self.deposit_statuses[did] = self.OPEN
        self.deposit_claimed[did] = "0"
        self.deposit_count = did + u256(1)
        return int(did)

    @gl.public.write.payable
    def fund_deposit(self, deposit_id: int) -> int:
        did = u256(deposit_id)
        assert did in self.prop_names, "unknown deposit"
        assert self.deposit_statuses[did] == self.OPEN, "deposit is not awaiting funding"

        # The tenant pays the agreed deposit into escrow.
        # Overpayment stays in the contract as free balance;
        # the split at settlement uses the agreed amount.
        deposit_wei = u256(int(self.deposit_gens[did])) * u256(10**18)
        assert gl.message.value >= deposit_wei, "deposit underpaid: send the full agreed deposit"

        self.tenants[did] = gl.message.sender_address
        self.deposit_statuses[did] = self.ACTIVE
        self.reserved_gen = self.reserved_gen + u256(int(self.deposit_gens[did]))
        return int(self.balance)

    @gl.public.write
    def file_claim(
        self,
        deposit_id: int,
        checkin_url: str,
        checkout_url: str,
        deduction_gen: int,
        reason: str,
    ) -> int:
        did = u256(deposit_id)
        assert did in self.prop_names, "unknown deposit"
        assert self.deposit_statuses[did] == self.ACTIVE, "deposit is not active"
        assert (
            gl.message.sender_address == self.landlords[did]
        ), "only the landlord can file a deduction claim"
        assert self.deposit_claimed[did] == "0", "a claim has already been filed on this deposit"

        checkin_url = checkin_url.strip()
        checkout_url = checkout_url.strip()
        reason = reason.strip()

        assert checkin_url.startswith("https://"), "check-in report URL must be https"
        assert checkout_url.startswith("https://"), "check-out report URL must be https"
        assert len(checkin_url) <= 300, "check-in report URL too long"
        assert len(checkout_url) <= 300, "check-out report URL too long"
        assert checkin_url != checkout_url, "the two report URLs must differ"
        assert deduction_gen >= 1, "deduction must be at least 1 GEN"
        assert deduction_gen <= int(self.deposit_gens[did]), "deduction cannot exceed the deposit"
        assert len(reason) >= 5, "reason too short"
        assert len(reason) <= 300, "reason too long"

        cid = self.claim_count
        self.claim_deposits[cid] = did
        self.claim_checkins[cid] = checkin_url
        self.claim_checkouts[cid] = checkout_url
        self.claim_deductions[cid] = str(deduction_gen)
        self.claim_reasons[cid] = reason
        self.claim_statuses[cid] = self.PENDING
        self.claim_evidence[cid] = ""
        self.claim_tenant_paid[cid] = "0"
        self.claim_landlord_paid[cid] = "0"
        self.deposit_claimed[did] = "1"
        self.claim_count = cid + u256(1)
        return int(cid)

    @gl.public.write
    def resolve_claim(self, claim_id: int) -> str:
        cid = u256(claim_id)
        assert cid in self.claim_statuses, "unknown claim"
        assert self.claim_statuses[cid] == self.PENDING, "claim already resolved"

        # Copy storage into locals: non-deterministic blocks may not
        # touch contract storage, they may only capture local values.
        did = self.claim_deposits[cid]
        checkin_url = self.claim_checkins[cid]
        checkout_url = self.claim_checkouts[cid]
        deduction_gen = self.claim_deductions[cid]
        deposit_gen = self.deposit_gens[did]
        end_date = self.end_dates[did]
        reason = self.claim_reasons[cid]

        # Settlement happens only after the tenancy has ended.
        # A premature resolution is rejected and the claim
        # stays pending, so it can be settled later.
        today = gl.eq_principle.strict_eq(fetch_today)
        assert today != "", "current date could not be confirmed"
        assert (
            today > end_date
        ), "tenancy has not ended yet: claims settle after the end date"

        def judge_deduction() -> str:
            try:
                checkin_page = gl.nondet.web.render(checkin_url, mode="text")
            except Exception:
                checkin_page = ""
            try:
                checkout_page = gl.nondet.web.render(checkout_url, mode="text")
            except Exception:
                checkout_page = ""
            prompt = f"""Decide a rental deposit deduction by comparing two condition reports for the same property. The deposit is {deposit_gen} GEN; the landlord claims a deduction of {deduction_gen} GEN, for this reason: {reason}.

A room-by-room defect counts as NEW damage only when the check-out report documents it and the check-in report does not already record the same defect. Fair wear and tear (light scuffs, minor marks noted in both reports) is not damage.

--- Check-in condition report ---
{checkin_page[:3000]}

--- Check-out condition report ---
{checkout_page[:3000]}

Reply with exactly one word, nothing else:
FULL_REFUND - the check-out report shows no new damage beyond fair wear and tear
PARTIAL_DEDUCTION - the check-out report documents real new damage, limited in scope, and the claimed deduction is a plausible share of the deposit
FULL_DEDUCTION - the check-out report documents severe, extensive new damage (several rooms, or damage such as fire, flooding or structural harm) that plainly wipes out the whole deposit
INSUFFICIENT - either report could not be read, or the two reports cannot be compared"""
            # Only an exact verdict word is accepted. Anything
            # else the model produces - extra words, negations,
            # partial matches - falls back to INSUFFICIENT
            # instead of being substring-matched into a verdict.
            raw = gl.nondet.exec_prompt(prompt).strip().upper()
            if raw == "FULL_REFUND":
                return "FULL_REFUND"
            if raw == "PARTIAL_DEDUCTION":
                return "PARTIAL_DEDUCTION"
            if raw == "FULL_DEDUCTION":
                return "FULL_DEDUCTION"
            return "INSUFFICIENT"

        verdict = gl.eq_principle.strict_eq(judge_deduction)

        def summarize_evidence() -> str:
            try:
                checkin_page = gl.nondet.web.render(checkin_url, mode="text")
            except Exception:
                checkin_page = ""
            try:
                checkout_page = gl.nondet.web.render(checkout_url, mode="text")
            except Exception:
                checkout_page = ""
            prompt = f"""Summarize the evidence for a rental deposit claim in one or two short sentences, using only the two condition reports below. Deposit {deposit_gen} GEN, claimed deduction {deduction_gen} GEN.

--- Check-in condition report ---
{checkin_page[:3000]}

--- Check-out condition report ---
{checkout_page[:3000]}

Name what the check-in report records, what the check-out report records that is new (if anything), and whether a report could not be read. For example: "Check-in: walls clean, floors undamaged. Check-out: large hole in the living-room wall and cracked bathroom tiles, both absent at check-in." If a report could not be read, say so for that report."""
            return gl.nondet.exec_prompt(prompt).strip()

        evidence = gl.eq_principle.prompt_comparative(
            summarize_evidence,
            principle="Two summaries are equivalent when they name the same condition findings from each of the two reports and the same new damage, if any. Different wording does not make them different.",
        )

        if verdict == self.INSUFFICIENT:
            # Nothing moves. The evidence is kept so the
            # landlord can see why, and the claim stays
            # pending: with readable reports it can be
            # resolved later.
            self.claim_evidence[cid] = evidence
            return verdict

        # Settlement. The reservation taken at funding time
        # guarantees the deposit is in the contract, so the
        # split always pays in full.
        deposit_wei = u256(int(deposit_gen)) * u256(10**18)
        if verdict == self.FULL_REFUND:
            deduction_wei = u256(0)
        elif verdict == self.PARTIAL_DEDUCTION:
            deduction_wei = u256(int(deduction_gen)) * u256(10**18)
        else:
            deduction_wei = deposit_wei
        tenant_refund = deposit_wei - deduction_wei
        _pay(self.tenants[did], tenant_refund)
        _pay(self.landlords[did], deduction_wei)

        self.claim_statuses[cid] = verdict
        self.claim_evidence[cid] = evidence
        self.claim_tenant_paid[cid] = str(int(tenant_refund))
        self.claim_landlord_paid[cid] = str(int(deduction_wei))
        self.deposit_statuses[did] = self.RESOLVED
        self.reserved_gen = self.reserved_gen - u256(int(deposit_gen))
        return verdict

    @gl.public.write
    def withdraw(self, amount_wei: int) -> int:
        # The contract owner can take GEN back out - but only
        # the part that is not reserved for active deposits.
        # Reserved deposits stay in the contract until their
        # tenancies settle.
        assert gl.message.sender_address == self.owner, "only the owner can withdraw"
        amount = u256(amount_wei)
        assert amount > u256(0), "amount must be positive"
        free_wei = self.balance - self.reserved_gen * u256(10**18)
        assert (
            amount <= free_wei
        ), "amount exceeds the balance that is not reserved for active deposits"
        _pay(self.owner, amount)
        return int(self.balance)

    @gl.public.view
    def get_deposit(self, deposit_id: int) -> typing.Any:
        did = u256(deposit_id)
        assert did in self.prop_names, "unknown deposit"
        tenant = str(self.tenants[did])
        if self.deposit_statuses[did] == self.OPEN:
            # Before funding the tenant slot still holds the
            # listing creator; the deposit has no tenant yet.
            tenant = "not funded yet"
        return {
            "id": deposit_id,
            "property_name": self.prop_names[did],
            "landlord": str(self.landlords[did]),
            "tenant": tenant,
            "deposit_gen": self.deposit_gens[did],
            "end_date": self.end_dates[did],
            "status": self.deposit_statuses[did],
            "claim_filed": self.deposit_claimed[did],
        }

    @gl.public.view
    def get_claim(self, claim_id: int) -> typing.Any:
        cid = u256(claim_id)
        assert cid in self.claim_statuses, "unknown claim"
        return {
            "id": claim_id,
            "deposit_id": int(self.claim_deposits[cid]),
            "checkin_url": self.claim_checkins[cid],
            "checkout_url": self.claim_checkouts[cid],
            "deduction_gen": self.claim_deductions[cid],
            "reason": self.claim_reasons[cid],
            "status": self.claim_statuses[cid],
            "evidence": self.claim_evidence[cid],
            "tenant_paid_wei": self.claim_tenant_paid[cid],
            "landlord_paid_wei": self.claim_landlord_paid[cid],
        }

    @gl.public.view
    def get_claim_status(self, claim_id: int) -> str:
        cid = u256(claim_id)
        assert cid in self.claim_statuses, "unknown claim"
        return self.claim_statuses[cid]

    @gl.public.view
    def get_balance(self) -> int:
        return int(self.balance)

    @gl.public.view
    def get_reserved_gen(self) -> int:
        return int(self.reserved_gen)

    @gl.public.view
    def get_deposit_count(self) -> int:
        return int(self.deposit_count)

    @gl.public.view
    def get_claim_count(self) -> int:
        return int(self.claim_count)
