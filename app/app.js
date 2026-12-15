import { createClient } from "https://esm.sh/genlayer-js";
import { studionet } from "https://esm.sh/genlayer-js/chains";

// ---- Config ------------------------------------------------------------
const CONTRACT_ADDRESS = "0x0B8131a036b2EB461c46b4826BBC35e40637991E";
const GITHUB_URL = "https://github.com/fulede9394/genlayer-rentcover";
const EXPLORER_URL = "https://explorer-studio.genlayer.com/address/" + CONTRACT_ADDRESS;
const WEI = 10n ** 18n;

// ---- DOM ---------------------------------------------------------------
const $ = (id) => document.getElementById(id);
const statusLine = $("status-line");

function setStatus(msg, isError = false) {
  statusLine.textContent = msg || "";
  statusLine.classList.toggle("error", !!isError);
}

// ---- Value helpers -----------------------------------------------------
function weiToGen(wei) {
  let w;
  try { w = BigInt(wei); } catch { return String(wei); }
  const whole = w / WEI;
  const frac = (w % WEI).toString().padStart(18, "0").replace(/0+$/, "");
  return frac ? `${whole}.${frac}` : `${whole}`;
}
function genToWei(text) {
  const [whole, frac = ""] = String(text).trim().split(".");
  const fracPadded = (frac + "000000000000000000").slice(0, 18);
  return BigInt(whole || "0") * WEI + BigInt(fracPadded || "0");
}
function norm(v) {
  if (typeof v === "string") {
    const t = v.trim();
    if ((t.startsWith("{") && t.endsWith("}")) || (t.startsWith("[") && t.endsWith("]"))) {
      try { return norm(JSON.parse(t)); } catch { return v; }
    }
    return v;
  }
  if (typeof v === "bigint") return v.toString();
  if (Array.isArray(v)) return v.map(norm);
  if (v && typeof v === "object") {
    const out = {};
    for (const k of Object.keys(v)) out[k] = norm(v[k]);
    return out;
  }
  return v;
}
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

// ---- Clients -----------------------------------------------------------
const readClient = createClient({ chain: studionet });
let walletAddress = null;
let writeClient = null;

async function read(fn, args = []) {
  const res = await readClient.readContract({
    address: CONTRACT_ADDRESS,
    functionName: fn,
    args,
  });
  return norm(res);
}

async function connectWallet() {
  if (!window.ethereum) {
    setStatus("No wallet found. Install MetaMask, then reload this page.", true);
    return;
  }
  try {
    const accounts = await window.ethereum.request({ method: "eth_requestAccounts" });
    walletAddress = accounts[0];
    try {
      await window.ethereum.request({
        method: "wallet_switchEthereumChain",
        params: [{ chainId: "0xF237" }], // 61999 StudioNet
      });
    } catch (switchErr) {
      if (switchErr && switchErr.code === 4902) {
        await window.ethereum.request({
          method: "wallet_addEthereumChain",
          params: [{
            chainId: "0xF237",
            chainName: "GenLayer StudioNet",
            rpcUrls: ["https://studio.genlayer.com/api"],
            nativeCurrency: { name: "GEN", symbol: "GEN", decimals: 18 },
            blockExplorerUrls: ["https://explorer-studio.genlayer.com"],
          }],
        });
      }
    }
    writeClient = createClient({
      chain: studionet,
      account: walletAddress,
      provider: window.ethereum,
    });
    $("wallet-label").textContent =
      walletAddress.slice(0, 6) + "…" + walletAddress.slice(-4);
    $("connect-btn").textContent = "Connected";
    setStatus("Wallet connected on StudioNet.");
  } catch (e) {
    setStatus("Wallet connection failed: " + (e.message || e), true);
  }
}

async function write(fn, args, valueWei, busyBtn) {
  if (!writeClient) {
    setStatus("Connect your wallet first — writes need a signature.", true);
    return null;
  }
  if (busyBtn) busyBtn.disabled = true;
  try {
    setStatus(`Sending ${fn}… confirm it in your wallet.`);
    const hash = await writeClient.writeContract({
      address: CONTRACT_ADDRESS,
      functionName: fn,
      args,
      value: valueWei ?? 0n,
    });
    setStatus(`Transaction ${String(hash).slice(0, 14)}… submitted — waiting for acceptance.`);
    await writeClient.waitForTransactionReceipt({ hash, status: "ACCEPTED" });
    setStatus(`Transaction accepted. Consensus and finalization continue in the background.`);
    return hash;
  } catch (e) {
    setStatus(`${fn} failed: ` + (e.message || e), true);
    return null;
  } finally {
    if (busyBtn) busyBtn.disabled = false;
  }
}

// ---- Rendering ---------------------------------------------------------
async function refresh() {
  try {
    const [balance, reserved, dCount, cCount] = await Promise.all([
      read("get_balance"),
      read("get_reserved_gen"),
      read("get_deposit_count"),
      read("get_claim_count"),
    ]);
    $("stat-balance").textContent = weiToGen(balance);
    $("stat-reserved").textContent = String(reserved);
    $("stat-deposits").textContent = String(dCount);
    $("stat-claims").textContent = String(cCount);
    $("stat-contract").textContent =
      CONTRACT_ADDRESS.slice(0, 8) + "…" + CONTRACT_ADDRESS.slice(-6);

    const deposits = [];
    for (let i = 0; i < Number(dCount); i++) deposits.push(await read("get_deposit", [i]));
    $("deposits").innerHTML = deposits.length
      ? deposits.map(depositCard).join("")
      : `<p class="muted">No deposits yet. List the first tenancy above.</p>`;

    const claims = [];
    for (let i = 0; i < Number(cCount); i++) claims.push(await read("get_claim", [i]));
    $("claims").innerHTML = claims.length
      ? claims.map(claimCard).join("")
      : `<p class="muted">No claims yet. File one after a tenancy ends.</p>`;

    document.querySelectorAll("[data-fund-deposit]").forEach((b) =>
      b.addEventListener("click", () => onFundDeposit(Number(b.dataset.fundDeposit), b)));
    document.querySelectorAll("[data-resolve-claim]").forEach((b) =>
      b.addEventListener("click", () => onResolveClaim(Number(b.dataset.resolveClaim), b)));
    document.querySelectorAll("[data-recover-deposit]").forEach((b) =>
      b.addEventListener("click", () => onRecoverDeposit(Number(b.dataset.recoverDeposit), b)));
  } catch (e) {
    setStatus("Could not read the contract: " + (e.message || e), true);
  }
}

function depositCard(d) {
  const fundBtn = d.status === "OPEN"
    ? `<button class="btn btn-small" data-fund-deposit="${esc(d.id)}">Fund ${esc(d.deposit_gen)} GEN deposit</button>`
    : "";
  // Tenant recovery: shown on active deposits once the
  // landlord claim window has closed. The contract enforces
  // the real rules (tenant only, window closed, no claim or
  // an unreadable-claim outcome recorded); the date check
  // here only decides whether to offer the button.
  const today = new Date().toISOString().slice(0, 10);
  const recoverBtn = d.status === "ACTIVE" && d.recovery_opens && today >= d.recovery_opens
    ? `<button class="btn btn-small btn-primary" data-recover-deposit="${esc(d.id)}">Recover deposit (tenant)</button>`
    : "";
  const recoveryNote = d.status === "ACTIVE" && d.claim_deadline
    ? `<dt>Claim deadline</dt><dd>${esc(d.claim_deadline)} (landlord, 7 days after end)</dd>
      <dt>Tenant recovery opens</dt><dd>${esc(d.recovery_opens)} if no claim was filed, or the claim came back unreadable</dd>`
    : "";
  return `<div class="item">
    <div class="item-head"><span class="item-title">${esc(d.property_name)}</span>
      <span class="badge ${esc(d.status)}">Deposit #${esc(d.id)} · ${esc(d.status)}</span></div>
    <dl>
      <dt>Deposit</dt><dd>${esc(d.deposit_gen)} GEN</dd>
      <dt>Tenancy ends</dt><dd>${esc(d.end_date)}</dd>
      <dt>Landlord</dt><dd class="mono">${esc(d.landlord)}</dd>
      <dt>Tenant</dt><dd class="mono">${esc(d.tenant)}</dd>
      <dt>Claim filed</dt><dd>${esc(d.claim_filed) === "1" ? "yes" : "no"}</dd>
      ${recoveryNote}
    </dl>
    ${fundBtn}
    ${recoverBtn}
  </div>`;
}

function claimCard(c) {
  const resolveBtn = c.status === "PENDING"
    ? `<button class="btn btn-small btn-primary" data-resolve-claim="${esc(c.id)}">Resolve claim</button>`
    : "";
  const evidence = c.evidence
    ? `<div class="evidence"><strong>Evidence:</strong> ${esc(c.evidence)}</div>`
    : "";
  const unreadable = c.status === "PENDING" && esc(c.insufficient_recorded) === "1"
    ? `<dt>Reports</dt><dd>unreadable (INSUFFICIENT recorded) — tenant recovery opens after the claim deadline</dd>`
    : "";
  const split = c.status !== "PENDING"
    ? `<dt>Tenant refunded</dt><dd>${weiToGen(c.tenant_paid_wei)} GEN</dd>
       <dt>Landlord paid</dt><dd>${weiToGen(c.landlord_paid_wei)} GEN</dd>`
    : "";
  return `<div class="item">
    <div class="item-head"><span class="item-title">Claim #${esc(c.id)}</span>
      <span class="badge ${esc(c.status)}">${esc(c.status)}</span></div>
    <dl>
      <dt>Deposit</dt><dd>#${esc(c.deposit_id)}</dd>
      <dt>Deduction claimed</dt><dd>${esc(c.deduction_gen)} GEN</dd>
      <dt>Reason</dt><dd>${esc(c.reason)}</dd>
      ${unreadable}
      ${split}
    </dl>
    ${evidence}
    ${resolveBtn}
  </div>`;
}

// ---- Actions -----------------------------------------------------------
async function onList() {
  const name = $("d-name").value.trim();
  const amount = Number($("d-amount").value);
  const end = $("d-end").value;
  if (!name || !amount || !end) {
    setStatus("Fill in the property, deposit and end date first.", true);
    return;
  }
  const hash = await write("create_deposit", [name, amount, end], 0n, $("list-btn"));
  if (hash) { setStatus("Tenancy listed. The tenant can fund the deposit now."); await refresh(); }
}

async function onFundDeposit(depositId, btn) {
  const d = await read("get_deposit", [depositId]);
  const hash = await write("fund_deposit", [depositId], genToWei(String(d.deposit_gen)), btn);
  if (hash) { setStatus(`Deposit #${depositId} funded and reserved.`); await refresh(); }
}

async function onFileClaim() {
  const depositId = Number($("c-deposit").value);
  const checkin = $("c-checkin").value.trim();
  const checkout = $("c-checkout").value.trim();
  const deduction = Number($("c-deduction").value);
  const reason = $("c-reason").value.trim();
  if (Number.isNaN(depositId) || !checkin || !checkout || !deduction || !reason) {
    setStatus("Fill in every claim field first.", true);
    return;
  }
  const hash = await write(
    "file_claim",
    [depositId, checkin, checkout, deduction, reason],
    0n,
    $("claim-btn"),
  );
  if (hash) { setStatus(`Claim filed on deposit #${depositId}.`); await refresh(); }
}

async function onResolveClaim(claimId, btn) {
  const hash = await write("resolve_claim", [claimId], 0n, btn);
  if (!hash) return;
  setStatus(`Resolving claim #${claimId} — validators are fetching both reports…`);
  const deadline = Date.now() + 8 * 60 * 1000;
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 15000));
    try {
      const status = await read("get_claim_status", [claimId]);
      if (status !== "PENDING") {
        setStatus(`Claim #${claimId} resolved: ${status}.`);
        await refresh();
        return;
      }
    } catch { /* keep polling */ }
  }
  setStatus(`Claim #${claimId} is still finalizing — refresh in a bit to see the verdict.`);
  await refresh();
}

async function onRecoverDeposit(depositId, btn) {
  const hash = await write("recover_deposit", [depositId], 0n, btn);
  if (hash) {
    setStatus(`Deposit #${depositId} recovered by the tenant.`);
    await refresh();
  }
}

// ---- Wire up -----------------------------------------------------------
$("connect-btn").addEventListener("click", connectWallet);
$("list-btn").addEventListener("click", onList);
$("claim-btn").addEventListener("click", onFileClaim);
$("refresh-btn").addEventListener("click", refresh);
$("github-link").href = GITHUB_URL;
$("explorer-link").href = EXPLORER_URL;
refresh();
