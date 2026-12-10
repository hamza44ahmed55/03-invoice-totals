"use strict";

// ---------- Integer money math (BigInt piastres, never floats) ----------

const VAT_RATES = ["14", "10", "0"];
// Article 59 withholds above 300 EGP for commission, brokerage, purchases,
// supplies, contracting and services. Article 70 withholds 5% above 100 EGP for
// the non-commercial professions it designates.
const WITHHOLDING = {
  none: { percent: 0n, threshold: 0n },
  supplies: { percent: 1n, threshold: 30000n },    // 300 EGP
  services: { percent: 3n, threshold: 30000n },    // 300 EGP
  commission: { percent: 5n, threshold: 30000n },  // 300 EGP
  professions: { percent: 5n, threshold: 10000n }, // 100 EGP
};
const WITHHOLDING_KINDS = ["none", "supplies", "services", "commission", "professions"];

// Round half up of a / b for non-negative a and positive b:
// floor((2a + b) / 2b) equals floor(a/b + 1/2).
function divRound(a, b) {
  // Round half away from zero, so a credit note rounds like the invoice it reverses.
  if (a < 0n) return -divRound(-a, b);
  return (2n * a + b) / (2n * b);
}

function normalizeDigits(text) {
  return String(text || "")
    .replace(/[\u0660-\u0669]/g, (d) => String(d.charCodeAt(0) - 0x0660))
    .replace(/[\u06F0-\u06F9]/g, (d) => String(d.charCodeAt(0) - 0x06F0))
    .replace(/\u066B/g, ".")
    .replace(/[,\u066C\s]/g, "");
}

// Parses a non-negative decimal string exactly into { num, den } with den = 10^k.
// Returns null for empty or invalid input.
function parseDecimal(text) {
  const clean = normalizeDigits(text);
  const match = /^(-?)(\d+\.?\d*|\.\d+)$/.exec(clean);
  if (!match) return null;
  const [whole, frac = ""] = match[2].split(".");
  const num = BigInt((whole || "0") + frac);
  return { num: match[1] === "-" ? -num : num, den: 10n ** BigInt(frac.length) };
}

// EGP decimal string -> piastres, rounded half up. Invalid -> 0.
function toPiastres(text) {
  const d = parseDecimal(text);
  return d ? divRound(d.num * 100n, d.den) : 0n;
}

function parseQuantity(text) {
  return parseDecimal(text) || { num: 0n, den: 1n };
}

function parsePercent(text) {
  const d = parseDecimal(text);
  if (!d || d.num < 0n) return { num: 0n, den: 1n };
  if (d.num > 100n * d.den) return { num: 100n, den: 1n };
  return d;
}

// Splits `total` across `weights` in proportion, largest remainder method,
// so the shares always sum exactly to `total`. Ties go to the earlier line.
function allocate(total, weights) {
  const sum = weights.reduce((a, w) => a + w, 0n);
  if (total === 0n || sum === 0n) return weights.map(() => 0n);
  const shares = weights.map((w) => (total * w) / sum);
  const remainders = weights.map((w, i) => ({ i, r: (total * w) % sum }));
  let left = total - shares.reduce((a, s) => a + s, 0n);
  remainders.sort((a, b) => (b.r > a.r ? 1 : b.r < a.r ? -1 : a.i - b.i));
  for (let k = 0; left > 0n; k++, left--) shares[remainders[k].i] += 1n;
  return shares;
}

function computeLineBase(row) {
  const qty = parseQuantity(row.qty);
  const price = parseDecimal(row.price) || { num: 0n, den: 1n };
  const pct = parsePercent(row.disc);
  // Multiply the exact decimals and round once, so a price with more than two
  // decimals gives the same piastre the Python engine gives.
  const gross = divRound(qty.num * price.num * 100n, qty.den * price.den);
  const discount = divRound(gross * pct.num, pct.den * 100n);
  return { gross, discount, net: gross - discount };
}

// Withholding is on net BEFORE VAT, and only when net is strictly above the threshold.
function computeWithholding(net, kind) {
  const rule = WITHHOLDING[kind] || WITHHOLDING.none;
  if (rule.percent === 0n || net <= rule.threshold) return 0n;
  return divRound(net * rule.percent, 100n);
}

function computeInvoice(rows, invoiceDiscountText) {
  const quantities = rows.map((row) => parseQuantity(row.qty));
  const negatives = quantities.filter((q) => q.num < 0n).length;
  if (negatives > 0 && negatives < rows.length) {
    return { error: true, mixedSigns: true };
  }
  const bases = rows.map(computeLineBase);
  const invoiceDiscount = toPiastres(invoiceDiscountText);
  const netSum = bases.reduce((a, b) => a + b.net, 0n);
  // A credit note has a negative net and no invoice discount; a discount larger
  // than the net would produce nonsense, so it is refused instead.
  if (invoiceDiscount > 0n && invoiceDiscount > netSum) {
    return { error: true, invoiceDiscount, netSum };
  }

  const shares = allocate(invoiceDiscount, bases.map((b) => b.net));
  const totals = {
    subtotal: 0n, discount: invoiceDiscount, net: 0n, vat: 0n,
    total: 0n, withholding: 0n, receive: 0n,
    byKind: { supplies: 0n, services: 0n, commission: 0n, professions: 0n },
  };
  bases.forEach((b, i) => {
    const net = b.net - shares[i];
    const vatRate = BigInt(VAT_RATES.includes(rows[i].vat) ? rows[i].vat : "14");
    const vat = divRound(net * vatRate, 100n);
    const wh = computeWithholding(net, rows[i].wh);
    totals.subtotal += b.gross;
    totals.discount += b.discount;
    totals.net += net;
    totals.vat += vat;
    totals.withholding += wh;
    if (wh > 0n) totals.byKind[rows[i].wh] += wh;
  });
  totals.total = totals.net + totals.vat;
  totals.receive = totals.total - totals.withholding;
  return totals;
}

// ---------- Formatting ----------

function formatAmount(piastres) {
  const negative = piastres < 0n;
  const abs = negative ? -piastres : piastres;
  const whole = (abs / 100n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const frac = (abs % 100n).toString().padStart(2, "0");
  return (negative ? "-" : "") + whole + "." + frac;
}

function formatMoney(piastres, lang) {
  const amount = formatAmount(piastres);
  return lang === "ar" ? amount + " ج.م" : "EGP " + amount;
}

// ---------- Text ----------

const TEXT = {
  ar: {
    title: "حاسبة الفاتورة", toggle: "English", addRow: "+ إضافة بند",
    invoiceDiscount: "خصم على الفاتورة (ج.م)",
    item: "بند", remove: "حذف", credit: "إشعار دائن", creditOn: "إشعار دائن ✓",
    mixedSigns: "لا يمكن خلط بند موجب وبند سالب في نفس الفاتورة. لإصدار إشعار دائن اجعل كل البنود سالبة.",
    desc: "الوصف", qty: "الكمية",
    price: "سعر الوحدة (ج.م)", disc: "خصم ٪", vat: "ضريبة القيمة المضافة",
    wh: "الخصم من المنبع",
    whOptions: { none: "بدون", supplies: "توريدات 1٪", services: "خدمات 3٪", commission: "عمولة 5٪", professions: "مهنة غير تجارية 5٪" },
    pct: "٪",
    subtotal: "الإجمالي قبل الخصم", discountTotal: "إجمالي الخصومات", net: "الصافي",
    vatTotal: "ضريبة القيمة المضافة", total: "إجمالي الفاتورة",
    whTotal: "الخصم من المنبع", receive: "المبلغ الذي ستستلمه",
    kinds: { supplies: "توريدات", services: "خدمات", commission: "عمولة", professions: "مهنة غير تجارية" },
    tooBig: (max) => "خصم الفاتورة أكبر من صافي البنود (" + max + "). المعروض هو آخر نتيجة صحيحة.",
    noteTax: "المبلغ المخصوم من المنبع ليس خسارة، بل دفعة مقدمة من ضريبة الدخل الخاصة بك تُخصم عند تقديم إقرارك. المثال المعروض توضيحي: النسبة والفئة الضريبية يحددهما محاسبك، والبرنامج لا يفترض فئة من عنده.",
    notePrivacy: "لا يُرسل أي شيء إلى أي مكان؛ كل الحسابات تتم داخل الصفحة.",
  },
  en: {
    title: "Invoice calculator", toggle: "العربية", addRow: "+ Add line",
    invoiceDiscount: "Invoice discount (EGP)",
    item: "Line", remove: "Remove", credit: "Credit note", creditOn: "Credit note ✓",
    mixedSigns: "A credit note cannot mix positive and negative lines. Make every line negative to issue one.",
    desc: "Description", qty: "Quantity",
    price: "Unit price (EGP)", disc: "Discount %", vat: "VAT", wh: "Withholding",
    whOptions: { none: "None", supplies: "Supplies 1%", services: "Services 3%", commission: "Commission 5%", professions: "Non-commercial profession 5%" },
    pct: "%",
    subtotal: "Subtotal", discountTotal: "Total discounts", net: "Net",
    vatTotal: "VAT", total: "Invoice total",
    whTotal: "Withholding tax", receive: "You will receive",
    kinds: { supplies: "Supplies", services: "Services", commission: "Commission", professions: "Non-commercial profession" },
    tooBig: (max) => "Invoice discount is larger than the lines' net (" + max + "). Showing the last valid totals.",
    noteTax: "Withholding is an advance on your income tax, not a loss. The example on this page is illustrative: your rate and your category are your accountant's call, and this page assumes no category of its own.",
    notePrivacy: "Nothing is sent anywhere; everything happens in this page.",
  },
};

// ---------- State ----------

const state = { lang: "ar", rows: [], nextId: 1, lastGood: null };

function newRow() {
  return { id: state.nextId++, desc: "", qty: "1", price: "", disc: "", vat: "14", wh: "none" };
}

const $ = (id) => document.getElementById(id);
const t = () => TEXT[state.lang];

// ---------- Rendering ----------

function escapeHtml(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function field(row, key, label, cls) {
  const num = key !== "desc";
  return '<label class="' + (cls || "") + '"><span>' + label + "</span>" +
    '<input data-key="' + key + '" value="' + escapeHtml(row[key]) + '"' +
    (num ? ' class="num" inputmode="decimal" placeholder="0"' : "") +
    ' autocomplete="off"></label>';
}

function selectField(row, key, label, options) {
  const opts = options.map(([value, text]) =>
    '<option value="' + value + '"' + (row[key] === value ? " selected" : "") + ">" + text + "</option>").join("");
  return "<label><span>" + label + '</span><select data-key="' + key + '">' + opts + "</select></label>";
}

function isCredit(quantity) {
  return String(quantity || "").trim().startsWith("-");
}

function toggleSign(text) {
  const clean = normalizeDigits(text).trim();
  if (!clean) return "0";
  return clean.startsWith("-") ? clean.slice(1) : "-" + clean;
}

function rowHtml(row, index) {
  const s = t();
  const credit = isCredit(row.qty);
  return '<section class="card" data-id="' + row.id + '">' +
    '<div class="row-head"><span class="row-title">' + s.item + " " + (index + 1) + "</span>" +
    '<span class="row-actions">' +
    '<button type="button" class="credit-btn" data-credit aria-pressed="' + (credit ? "true" : "false") + '">' +
    (credit ? s.creditOn : s.credit) + "</button>" +
    '<button type="button" class="remove-btn" data-remove>' + s.remove + "</button>" +
    "</span></div>" +
    '<div class="grid">' +
    field(row, "desc", s.desc, "full") +
    field(row, "qty", s.qty) +
    field(row, "price", s.price) +
    field(row, "disc", s.disc, "full") +
    selectField(row, "vat", s.vat, VAT_RATES.map((r) => [r, r + s.pct])) +
    selectField(row, "wh", s.wh, WITHHOLDING_KINDS.map((k) => [k, s.whOptions[k]])) +
    "</div></section>";
}

function renderRows() {
  $("rows").innerHTML = state.rows.map(rowHtml).join("");
}

function line(label, value, cls) {
  return '<div class="line ' + (cls || "") + '"><span class="label">' + label +
    '</span><span class="value">' + formatMoney(value, state.lang) + "</span></div>";
}

function renderTotals(totals, stale) {
  const s = t();
  const breakdown = Object.keys(totals.byKind)
    .filter((k) => totals.byKind[k] > 0n)
    .map((k) => line(s.kinds[k], totals.byKind[k], "sub")).join("");
  $("totals").className = "card" + (stale ? " stale" : "");
  $("totals").innerHTML =
    line(s.subtotal, totals.subtotal) +
    line(s.discountTotal, totals.discount) +
    line(s.net, totals.net) +
    line(s.vatTotal, totals.vat) +
    line(s.total, totals.total, "strong") +
    line(s.whTotal, totals.withholding) + breakdown +
    '<div class="receive"><span class="label">' + s.receive + '</span><span class="value">' +
    formatMoney(totals.receive, state.lang) + "</span></div>";
}

function recalc() {
  const result = computeInvoice(state.rows, $("invoice-discount").value);
  if (result.error) {
    const s = t();
    $("discount-warn").textContent = result.mixedSigns
      ? s.mixedSigns
      : s.tooBig(formatMoney(result.netSum, state.lang));
    renderTotals(state.lastGood || computeInvoice([], ""), true);
    return;
  }
  $("discount-warn").textContent = "";
  state.lastGood = result;
  renderTotals(result, false);
}

function applyLanguage() {
  const s = t();
  document.documentElement.lang = state.lang;
  document.documentElement.dir = state.lang === "ar" ? "rtl" : "ltr";
  document.title = s.title;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = s[el.dataset.i18n];
  });
  $("lang-btn").textContent = s.toggle;
  renderRows();
  recalc();
}

// ---------- Events ----------

function findRow(target) {
  const card = target.closest("[data-id]");
  return card ? state.rows.find((r) => r.id === Number(card.dataset.id)) : null;
}

function onRowInput(event) {
  const key = event.target.dataset.key;
  const row = findRow(event.target);
  if (!key || !row) return;
  row[key] = event.target.value;
  recalc();
}

function onRowClick(event) {
  if (event.target.closest("[data-credit]")) {
    const target = findRow(event.target);
    if (!target) return;
    target.qty = toggleSign(target.qty);
    renderRows();
    recalc();
    return;
  }
  if (!event.target.closest("[data-remove]")) return;
  const row = findRow(event.target);
  state.rows = state.rows.filter((r) => r !== row);
  renderRows();
  recalc();
}

function onAddRow() {
  state.rows.push(newRow());
  renderRows();
  recalc();
  const inputs = $("rows").querySelectorAll('[data-key="desc"]');
  if (inputs.length) inputs[inputs.length - 1].focus();
}

function init() {
  // Open on a filled worked example, so the first screen shows real numbers
  // instead of a column of zeros.
  const example = newRow();
  example.desc = "استشارات";
  example.price = "10000";
  example.wh = "services";
  state.rows.push(example);
  $("rows").addEventListener("input", onRowInput);
  $("rows").addEventListener("change", onRowInput);
  $("rows").addEventListener("click", onRowClick);
  $("add-row").addEventListener("click", onAddRow);
  $("invoice-discount").addEventListener("input", recalc);
  $("lang-btn").addEventListener("click", () => {
    state.lang = state.lang === "ar" ? "en" : "ar";
    applyLanguage();
  });
  applyLanguage();
}

if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", init);
}

// The same functions the page uses, so a test can check them without a browser.
if (typeof module !== "undefined" && module.exports) {
  module.exports = { computeLineBase, computeWithholding, computeInvoice, formatAmount };
}
