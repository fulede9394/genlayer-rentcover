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


def _is_real_date(value: str) -> bool:
    # True only for a real calendar date in exact YYYY-MM-DD
    # shape: ten characters, dashes in place, digits elsewhere,
    # a month of 1-12, and a day that exists in that month of
    # that year (leap years included). Escrow is never accepted
    # against a date that does not exist.
    if len(value) != 10:
        return False
    if value[4] != "-" or value[7] != "-":
        return False
    digits = value[:4] + value[5:7] + value[8:10]
    if not digits.isdigit():
        return False
    year = int(value[:4])
    month = int(value[5:7])
    day = int(value[8:10])
    if year < 1 or month < 1 or month > 12 or day < 1:
        return False
    if month == 2:
        leap = (year % 4 == 0 and year % 100 != 0) or year % 400 == 0
        max_day = 29 if leap else 28
    elif month == 4 or month == 6 or month == 9 or month == 11:
        max_day = 30
    else:
        max_day = 31
    return day <= max_day


def _days_from_civil(year: int, month: int, day: int) -> int:
    # Days since 1970-01-01 for a civil date (Howard Hinnant's
    # algorithm). Pure integer arithmetic, so every validator
    # computes the same deadline from the same end date.
    y = year - 1 if month <= 2 else year
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    mp = month - 3 if month > 2 else month + 9
    doy = (153 * mp + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def _civil_from_days(z: int) -> str:
    # Inverse of _days_from_civil: days since 1970-01-01 back
    # to a YYYY-MM-DD string.
    z = z + 719468
    era = (z if z >= 0 else z - 146096) // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month = mp + 3 if mp < 10 else mp - 9
    year = y + 1 if month <= 2 else y
    return f"{year:04d}-{month:02d}-{day:02d}"


def _add_days(date_str: str, days: int) -> str:
    # A real YYYY-MM-DD date shifted by a number of days.
    base = _days_from_civil(
        int(date_str[:4]), int(date_str[5:7]), int(date_str[8:10])
    )
    return _civil_from_days(base + days)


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
    if not _is_real_date(cand):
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
      3. After the tenancy ends, the landlord has a claim
         window of seven days (up to and including the date
         seven days after the end date) to file ONE deduction
         claim, pinning the two report URLs, the deduction
         claimed and the reason. A second claim on the same
         deposit is refused, and so is a claim filed before
         the end date or after the window closes.
      4. Once a claim is filed, anyone may resolve it. Validators fetch BOTH reports and judge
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

      5. No deposit can stay locked forever. When the
         seven-day claim window has closed (the current date
         is more than seven days after the end date) and
         either no claim was ever filed, or the filed claim
         has already come back INSUFFICIENT because its
         report URLs could not be read, the tenant may
         recover the full deposit in one call. Recovery is
         one-time: it closes the deposit (and the claim, if
         any), releases the reservation, and can never pay
         out twice. A claim that is still resolvable - filed
         in the window and never found unreadable - is not
         recoverable; it settles by resolution instead.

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
    deposit_claim_ids: TreeMap[u256, str]
    reserved_gen: u256
    accounted_wei: u256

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
    claim_insufficient: TreeMap[u256, str]

    OPEN = "OPEN"
    ACTIVE = "ACTIVE"
    RESOLVED = "RESOLVED"
    RECOVERED = "RECOVERED"

    # The landlord's claim window: a claim may be filed after
    # the end date and up to and including the date this many
    # days after it. Tenant recovery opens the day after.
    CLAIM_WINDOW_DAYS = 7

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
        self.accounted_wei = u256(0)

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
        assert _is_real_date(
            end_date
        ), "end date must be a real calendar date in YYYY-MM-DD format"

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
        self.deposit_claim_ids[did] = ""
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
        self.accounted_wei = self.accounted_wei + gl.message.value
        return int(self.accounted_wei)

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
        # Claim-filing timing, enforced here and stated the
        # same way in the documentation: only after the
        # tenancy has ended, and only inside the seven-day
        # claim window. After the window the tenant's
        # recovery path is the way out, not a late claim.
        today = gl.eq_principle.strict_eq(fetch_today)
        assert today != "", "current date could not be confirmed"
        assert (
            today > self.end_dates[did]
        ), "tenancy has not ended yet: claims are filed after the end date"
        assert today <= _add_days(
            self.end_dates[did], self.CLAIM_WINDOW_DAYS
        ), "claim window has closed: claims must be filed within seven days after the end date"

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
        self.claim_insufficient[cid] = "0"
        self.deposit_claimed[did] = "1"
        self.deposit_claim_ids[did] = str(int(cid))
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
        assert (
            self.deposit_statuses[did] == self.ACTIVE
        ), "deposit is no longer active"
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
                # When the claimed deduction is the whole
                # deposit, a partial and a full deduction pay
                # out identically - the landlord receives the
                # full deposit either way. Collapsing the two
                # words into one keeps validators from
                # splitting consensus over a label that moves
                # no money.
                if int(deduction_gen) >= int(deposit_gen):
                    return "FULL_DEDUCTION"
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
            # resolved later. The unreadable outcome is
            # recorded, because it is what opens the tenant's
            # recovery path once the claim window has closed.
            self.claim_evidence[cid] = evidence
            self.claim_insufficient[cid] = "1"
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
        # Payouts leave by external message and may not be
        # deducted from self.balance until finalization, so
        # the contract keeps its own ledger, updated in the
        # same call that moves money. Reserved deposits are
        # protected against the ledger, never against a
        # balance that still contains an in-flight payout.
        self.accounted_wei = self.accounted_wei - deposit_wei
        return verdict

    @gl.public.write
    def recover_deposit(self, deposit_id: int) -> str:
        # Tenant recovery: the way out when a deposit would
        # otherwise stay locked. It opens once the landlord's
        # seven-day claim window has closed - the current
        # date is more than seven days after the end date -
        # and only in the two cases where settlement by claim
        # cannot happen:
        #
        #   * no claim was ever filed, or
        #   * a claim was filed but has already come back
        #     INSUFFICIENT because its report URLs could not
        #     be read.
        #
        # A filed claim that has never been found unreadable
        # is still resolvable and blocks recovery; it settles
        # by resolution. Recovery pays the tenant the full
        # deposit, releases the reservation, and closes the
        # deposit (and the claim, if any) in the same call,
        # so it can only ever happen once.
        did = u256(deposit_id)
        assert did in self.prop_names, "unknown deposit"
        assert (
            self.deposit_statuses[did] == self.ACTIVE
        ), "deposit is not active"
        assert (
            gl.message.sender_address == self.tenants[did]
        ), "only the tenant can recover this deposit"

        today = gl.eq_principle.strict_eq(fetch_today)
        assert today != "", "current date could not be confirmed"
        assert today > _add_days(
            self.end_dates[did], self.CLAIM_WINDOW_DAYS
        ), "recovery is not open yet: the landlord claim window runs for seven days after the end date"

        claim_id_text = self.deposit_claim_ids[did]
        if claim_id_text != "":
            cid = u256(int(claim_id_text))
            assert (
                self.claim_insufficient[cid] == "1"
            ), "a filed claim that has not been found unreadable must settle by resolution, not recovery"

        deposit_wei = u256(int(self.deposit_gens[did])) * u256(10**18)
        _pay(self.tenants[did], deposit_wei)

        if claim_id_text != "":
            cid = u256(int(claim_id_text))
            self.claim_statuses[cid] = self.RECOVERED
            self.claim_tenant_paid[cid] = str(int(deposit_wei))
            self.claim_landlord_paid[cid] = "0"
        self.deposit_statuses[did] = self.RECOVERED
        self.reserved_gen = self.reserved_gen - u256(
            int(self.deposit_gens[did])
        )
        self.accounted_wei = self.accounted_wei - deposit_wei
        return self.RECOVERED

    @gl.public.write
    def withdraw(self, amount_wei: int) -> int:
        # The contract owner can take GEN back out - but only
        # the part that is not reserved for active deposits.
        # Reserved deposits stay in the contract until their
        # tenancies settle.
        assert gl.message.sender_address == self.owner, "only the owner can withdraw"
        amount = u256(amount_wei)
        assert amount > u256(0), "amount must be positive"
        free_wei = self.accounted_wei - self.reserved_gen * u256(10**18)
        assert (
            amount <= free_wei
        ), "amount exceeds the balance that is not reserved for active deposits"
        self.accounted_wei = self.accounted_wei - amount
        _pay(self.owner, amount)
        return int(self.accounted_wei)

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
            "claim_id": self.deposit_claim_ids[did],
            "claim_deadline": _add_days(
                self.end_dates[did], self.CLAIM_WINDOW_DAYS
            ),
            "recovery_opens": _add_days(
                self.end_dates[did], self.CLAIM_WINDOW_DAYS + 1
            ),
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
            "insufficient_recorded": self.claim_insufficient[cid],
        }

    @gl.public.view
    def get_claim_status(self, claim_id: int) -> str:
        cid = u256(claim_id)
        assert cid in self.claim_statuses, "unknown claim"
        return self.claim_statuses[cid]

    @gl.public.view
    def get_balance(self) -> int:
        # The contract's own ledger (deposits in, payouts,
        # recoveries and withdrawals out). It matches the
        # chain balance once external payout messages
        # finalize, and unlike the raw balance it can never
        # double-count a payout that is still in flight.
        return int(self.accounted_wei)

    @gl.public.view
    def get_reserved_gen(self) -> int:
        return int(self.reserved_gen)

    @gl.public.view
    def get_deposit_count(self) -> int:
        return int(self.deposit_count)

    @gl.public.view
    def get_claim_count(self) -> int:
        return int(self.claim_count)
