"use strict";

/* ─── Config ─────────────────────────────────────────────────────────── */
const API_BASE =
  window.FIN_ONE_API_BASE ||
  (window.location.protocol === "file:" ? "http://127.0.0.1:8000" : "");

/* ─── Formatters ─────────────────────────────────────────────────────── */
const formatINR = (value) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: value % 1 === 0 ? 0 : 2,
  }).format(value);

const prettyDate = (value) =>
  new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

const escapeHtml = (s) =>
  s.replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[c])
  );

/* ─── Dataset ────────────────────────────────────────────────────────── */
let transactions = [
  { date: "2025-04-01", description: "UPI/Saman Khan/102426023780/UPI", ref: "UPI-509101223401", withdrawal: 120, deposit: 0, balance: 2181.18, category: "Transfers" },
  { date: "2025-04-03", description: "UPI/Jio Prepaid Recharge/104607253637/UPI", ref: "UPI-509304581002", withdrawal: 349, deposit: 0, balance: 1832.18, category: "Utilities" },
  { date: "2025-04-08", description: "UPI/Salary Credit/AxonLogs/April", ref: "UPI-509883551820", withdrawal: 0, deposit: 40000, balance: 41832.18, category: "Income" },
  { date: "2025-04-16", description: "UPI/Zeta/509176274965/Payment To 5010", ref: "UPI-510687241502", withdrawal: 25, deposit: 0, balance: 41807.18, category: "Transfers" },
  { date: "2025-04-30", description: "Closing balance snapshot", ref: "SYSTEM-APR-END", withdrawal: 0, deposit: 0, balance: 41807.18, category: "Balance" },
  { date: "2025-05-10", description: "UPI/Jio Prepaid Rec/104607253637/UPI", ref: "UPI-513056318809", withdrawal: 349, deposit: 0, balance: 37922.18, category: "Utilities" },
  { date: "2025-05-22", description: "UPI/MYJIO/510263782919/Pay", ref: "UPI-514223774100", withdrawal: 239, deposit: 0, balance: 33551.18, category: "Utilities" },
  { date: "2025-06-04", description: "UPI/Jio Mobility/110331908271/Pay", ref: "UPI-515521334901", withdrawal: 299, deposit: 0, balance: 29621.18, category: "Utilities" },
  { date: "2025-06-18", description: "UPI/JioFiber/110332228900/Pay", ref: "UPI-516966120441", withdrawal: 699, deposit: 0, balance: 25915.18, category: "Utilities" },
  { date: "2025-07-03", description: "UPI/Reliance Jio Infocomm/Pay", ref: "UPI-518400998177", withdrawal: 49, deposit: 0, balance: 25111.18, category: "Utilities" },
  { date: "2025-07-18", description: "UPI/MYJIO/110333113923/Recharge", ref: "UPI-519720181133", withdrawal: 349, deposit: 0, balance: 22988.18, category: "Utilities" },
  { date: "2025-08-25", description: "UPI/MYJIO/110333518983/Pay", ref: "UPI-523748282788", withdrawal: 11, deposit: 0, balance: 162.18, category: "Utilities" },
  { date: "2025-08-25", description: "UPI/Habibur Rahman/523723123586/NA", ref: "UPI-523748492634", withdrawal: 0, deposit: 27000, balance: 27162.18, category: "Transfers" },
  { date: "2025-08-26", description: "ATL/4006/811464/HANUMAN HOTEL SHILPHAT260825/06:17", ref: "523806519954", withdrawal: 2000, deposit: 0, balance: 25162.18, category: "Food" },
  { date: "2025-08-26", description: "UPI/SIRAJ AHAMAD FI/110335161001/UPI", ref: "UPI-523851966780", withdrawal: 31, deposit: 0, balance: 25131.18, category: "Transfers" },
  { date: "2025-08-26", description: "UPI/UBER INDIA SYST/110335469049/UberRide", ref: "UPI-523852369720", withdrawal: 15.8, deposit: 0, balance: 25115.38, category: "Transport" },
  { date: "2025-08-27", description: "UPI/ITVEDANT/110402925216/Pay", ref: "UPI-523940736573", withdrawal: 5000, deposit: 0, balance: 19900.38, category: "Education" },
  { date: "2025-08-27", description: "UPI/Mohammad Ataur/523973891934/UPI", ref: "UPI-523945587944", withdrawal: 0, deposit: 31, balance: 19931.38, category: "Transfers" },
  { date: "2025-09-07", description: "UPI/JIO MOBILE/110333999002/Recharge", ref: "UPI-526199112470", withdrawal: 299, deposit: 0, balance: 18766.38, category: "Utilities" },
  { date: "2025-10-11", description: "UPI/MYJIO/582771992211/Pay", ref: "UPI-529340091822", withdrawal: 199, deposit: 0, balance: 16632.38, category: "Utilities" },
  { date: "2025-11-09", description: "UPI/JioCinema/Subscription/Pay", ref: "UPI-532186994502", withdrawal: 29, deposit: 0, balance: 12876.38, category: "Entertainment" },
  { date: "2026-03-06", description: "UPI/Jio/606536268514/Pay", ref: "UPI-606536268514", withdrawal: 49, deposit: 0, balance: 7631.38, category: "Utilities" },
  { date: "2026-03-07", description: "UPI/Jio/643289566475/Pay", ref: "UPI-643289566475", withdrawal: 299, deposit: 0, balance: 7332.38, category: "Utilities" },
];

transactions = [];


/* ─── Sessions ───────────────────────────────────────────────────────── */
let sessions = [
  { id: crypto.randomUUID(), title: "New conversation", updated: "Just now", messages: [] },
];
let activeSessionId = sessions[0].id;
let selectedFileName = "";
let backendReady = false;
let tableColumns = [];
let tableRows = [];
let categoryClusters = { points: [], clusters: [], k: 0, features: [] };
let fraudDetection = { summary: { legitimate: 0, warning: 0, danger: 0 }, points: [], features: [] };
let savedStatements = [];
let activeStatementId = null;
let referenceCounter = 0;
const referenceStore = new Map();
let activeGenerationId = 0;
let isAnswering = false;
let authToken = localStorage.getItem("finOneAuthToken") || "";
let currentUser = null;
let authMode = "login";
let googleClientId = "";
const CHAT_STORAGE_KEY = "finOneChatSessions:v2";
const guestChatStorageKey = CHAT_STORAGE_KEY;
const userChatStorageKey = (user = currentUser) => user?.id ? `finOneChatSessions:user:${user.id}:v2` : guestChatStorageKey;

/* ─── Utilities ──────────────────────────────────────────────────────── */
const sum = (rows, key) => rows.reduce((t, r) => t + Number(r[key] || 0), 0);
const activeSession = () => sessions.find((s) => s.id === activeSessionId);
const defaultTableColumns = ["Date", "Description", "Reference", "Withdrawal", "Deposit", "Balance", "Fraud", "Category"];
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function newSession(title = "New conversation") {
  return {
    id: crypto.randomUUID(),
    title,
    updated: "Just now",
    messages: [],
    statementName: "",
    requiresStatement: false,
    showStatementReminder: false,
  };
}

function normalizeSession(session) {
  const messages = Array.isArray(session.messages)
    ? session.messages
        .filter((m) => ["user", "assistant"].includes(m.role) && typeof m.html === "string")
        .filter((m) => shouldPersistMessage(m))
        .slice(-200)
    : [];
  const title = cleanSessionTitle(session.title, messages);
  return {
    id: String(session.id || crypto.randomUUID()),
    title,
    updated: String(session.updated || session.updated_at || "Just now"),
    messages,
    statementName: String(session.statementName || session.statement_name || ""),
    requiresStatement: Boolean(session.requiresStatement || session.statementName || session.statement_name),
    showStatementReminder: Boolean(session.showStatementReminder),
  };
}

function plainMessageText(html = "") {
  const div = document.createElement("div");
  div.innerHTML = html;
  return (div.textContent || div.innerText || "").trim();
}

function isUploadMessage(message) {
  const text = plainMessageText(message.html || "");
  return /^Uploaded:/i.test(text)
    || /^Processing statement/i.test(text)
    || /^Statement ready/i.test(text)
    || /^Could not process statement/i.test(text);
}

function shouldPersistMessage(message) {
  return message.persist !== false && !isUploadMessage(message);
}

function cleanSessionTitle(title, messages = []) {
  const raw = String(title || "").trim();
  if (raw && !/^Uploaded:/i.test(raw) && !/^AccountStatement/i.test(raw)) {
    return raw.slice(0, 80);
  }
  const firstQuery = messages.find((m) => m.role === "user" && shouldPersistMessage(m));
  const text = firstQuery ? plainMessageText(firstQuery.html) : "";
  return (text || "New conversation").slice(0, 80);
}

function loadStoredSessions() {
  try {
    const parsed = JSON.parse(localStorage.getItem(userChatStorageKey()) || "[]");
    if (Array.isArray(parsed) && parsed.length) {
      sessions = parsed.map(normalizeSession);
      sessions.forEach((session) => { session.showStatementReminder = false; });
      activeSessionId = sessions[0].id;
    }
  } catch (_error) {
    sessions = [newSession()];
    activeSessionId = sessions[0].id;
  }
}

function saveStoredSessions() {
  const safeSessions = sessions.map((s) => ({
    id: s.id,
    title: cleanSessionTitle(s.title, s.messages),
    updated: s.updated,
    messages: s.messages.filter(shouldPersistMessage),
    statementName: s.statementName || "",
    requiresStatement: Boolean(s.requiresStatement || s.statementName),
    showStatementReminder: Boolean(s.showStatementReminder),
  }));
  localStorage.setItem(userChatStorageKey(), JSON.stringify(safeSessions.slice(0, 50)));
}

function statementReminderHtml(session = activeSession()) {
  if (!session?.showStatementReminder || backendReady) return "";
  const filename = session.statementName ? ` <strong>${escapeHtml(session.statementName)}</strong>` : " the statement used in this chat";
  return `
    <div class="history-reminder">
      <strong>Select a statement</strong>
      <span>This chat history is available. Select${filename} from My Statements, or upload it there, to continue analysis.</span>
    </div>`;
}

async function syncActiveSession() {
  if (!authToken || !currentUser) return;
  const s = activeSession();
  if (!s) return;
  const messages = s.messages.filter(shouldPersistMessage);
  try {
    const response = await fetch(`${API_BASE}/api/chats/sync`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        id: Number.isFinite(Number(s.id)) ? Number(s.id) : null,
        title: cleanSessionTitle(s.title, messages),
        messages,
      }),
    });
    if (response.ok) {
      const payload = await response.json();
      if (payload.session?.id && String(payload.session.id) !== String(s.id)) {
        s.id = String(payload.session.id);
        activeSessionId = s.id;
        saveStoredSessions();
        renderSessions();
      }
    }
  } catch (_error) {
    // Local history remains available even if server sync is unavailable.
  }
}

function displayValue(value, column = "") {
  if (value === null || value === undefined || value === "") return "";
  const key = column.toLowerCase();
  const numeric = typeof value === "number" ? value : Number(String(value).replace(/,/g, ""));
  if (Number.isFinite(numeric) && /(withdraw|deposit|debit|credit|balance|amount|dr|cr)/i.test(key)) {
    return formatINR(numeric);
  }
  if (/date/i.test(key) && /^\d{4}-\d{2}-\d{2}/.test(String(value))) {
    return prettyDate(String(value).slice(0, 10));
  }
  return String(value);
}

function withFraudColumn(columns = []) {
  const clean = columns.filter((col) => !/^fraud$/i.test(String(col)));
  const balanceIndex = clean.findIndex((col) => /balance/i.test(String(col)));
  const insertAt = balanceIndex >= 0 ? balanceIndex + 1 : clean.length;
  return [...clean.slice(0, insertAt), "Fraud", ...clean.slice(insertAt)];
}

function fraudCellHtml(row) {
  const status = String(row.FraudStatus || row.fraud_status || row.fraudStatus || "legitimate").toLowerCase();
  const label = row.Fraud || row.fraud_label || row.fraudLabel || (status === "danger" ? "Danger" : status === "warning" ? "Warning" : "Legitimate");
  const score = Number(row.FraudScore ?? row.fraud_score ?? row.fraudScore ?? 0);
  return `<span class="fraud-badge ${escapeHtml(status)}"><i></i>${escapeHtml(label)}<small>${Number.isFinite(score) ? score.toFixed(0) : 0}</small></span>`;
}

function rowSearchText(row) {
  return Object.values(row).map((value) => String(value ?? "")).join(" ").toLowerCase();
}

function authHeaders(extra = {}) {
  return authToken ? { ...extra, "X-Auth-Token": authToken } : extra;
}

/* ─── Q&A engine ─────────────────────────────────────────────────────── */
function answerQuestion(question) {
  if (!transactions.length) {
    return {
      title: "Upload a statement first",
      summary: "No transaction data is loaded in this session yet. Drop a bank statement in the chat and I will process it before answering.",
      stats: [["Rows", 0], ["Status", "Waiting"], ["Source", "No dataset"]],
      proof: [],
    };
  }

  const q = question.toLowerCase();

  if (q.includes("april") && (q.includes("balance") || q.includes("end"))) {
    const rows = transactions.filter((r) => r.date >= "2025-04-01" && r.date <= "2025-04-30");
    const last = [...rows].sort((a, b) => a.date.localeCompare(b.date)).at(-1);
    if (!last) return answerQuestion("");
    return {
      title: "End of April 2025 balance",
      summary: `Balance at end of April 2025 is ${formatINR(last.balance)}. Taken from the latest row on or before 30 Apr 2025.`,
      stats: [["Matched rows", rows.length], ["Formula", "Last April row"], ["Balance", formatINR(last.balance)]],
      proof: [last, ...rows.filter((r) => r.ref !== last.ref).slice(-3)],
    };
  }

  if (q.includes("jio") || q.includes("myjio") || q.includes("recharge")) {
    const aliases = ["jio", "myjio", "reliance jio"];
    const rows = transactions.filter((r) => aliases.some((t) => r.description.toLowerCase().includes(t)));
    return {
      title: "Jio & MyJio transactions",
      summary: `Found ${rows.length} rows matching Jio / MyJio / Reliance Jio aliases. Total withdrawals: ${formatINR(sum(rows, "withdrawal"))}.`,
      stats: [["Matched rows", rows.length], ["Withdrawals", formatINR(sum(rows, "withdrawal"))], ["Deposits", formatINR(sum(rows, "deposit"))]],
      proof: rows,
    };
  }

  if (q.includes("withdraw") || q.includes("deposit") || q.includes("debit") || q.includes("credit") || q.includes("compare")) {
    const debitRows = transactions.filter((r) => r.withdrawal > 0);
    const creditRows = transactions.filter((r) => r.deposit > 0);
    return {
      title: "Deposits vs Withdrawals",
      summary: `Net flow is ${formatINR(sum(transactions, "deposit") - sum(transactions, "withdrawal"))} - using structured Withdrawal (Dr.) and Deposit (Cr.) columns directly.`,
      stats: [["Debit rows", debitRows.length], ["Credit rows", creditRows.length], ["Net flow", formatINR(sum(transactions, "deposit") - sum(transactions, "withdrawal"))]],
      proof: [...creditRows.slice(0, 2), ...debitRows.slice(0, 6)],
    };
  }

  if (q.includes("august") || q.includes("transport") || q.includes("uber")) {
    const rows = transactions.filter(
      (r) => r.date.startsWith("2025-08") && (r.category === "Transport" || r.description.toLowerCase().includes("uber"))
    );
    return {
      title: "August transport transactions",
      summary: `Filtered to August 2025 then matched Transport category + Uber text. Total: ${formatINR(sum(rows, "withdrawal"))}.`,
      stats: [["Matched rows", rows.length], ["Withdrawals", formatINR(sum(rows, "withdrawal"))], ["Balance after", rows.at(-1) ? formatINR(rows.at(-1).balance) : "-"]],
      proof: rows,
    };
  }

  const terms = q.split(/\s+/).filter((t) => t.length > 2);
  const rows = transactions.filter((r) => {
    const text = `${r.description} ${r.ref} ${r.category}`.toLowerCase();
    return terms.some((t) => text.includes(t));
  });
  return {
    title: rows.length ? "Matching transactions" : "Ready for your statement",
    summary: rows.length
      ? `Found ${rows.length} candidate rows. Drop a real statement for deeper parsing, semantic search and verified proof rows.`
      : "Drop a bank statement above, then ask me anything - balances, merchants, categories, cash flow and more.",
    stats: [["Matched rows", rows.length], ["Withdrawals", formatINR(sum(rows, "withdrawal"))], ["Deposits", formatINR(sum(rows, "deposit"))]],
    proof: rows.slice(0, 10),
  };
}

/* ─── Answer HTML ────────────────────────────────────────────────────── */
function answerToHtml(answer) {
  const proofHtml = answer.proof.length
    ? answer.proof
        .slice(0, 8)
        .map(
          (r) => `
          <div class="proof-row">
            <span>${prettyDate(r.date)}</span>
            <span title="${r.description}">${r.description}</span>
            <strong>${formatINR(r.withdrawal || r.deposit || r.balance)}</strong>
          </div>`
        )
        .join("")
    : `<div class="proof-row"><span>-</span><span>Upload your statement to search real data.</span><strong>-</strong></div>`;

  return `
    <h3>${answer.title}</h3>
    <p class="answer-summary">${answer.summary}</p>
    <div class="calculation-grid">
      ${answer.stats.map(([l, v]) => `<div class="calc-pill"><span>${l}</span><strong>${v}</strong></div>`).join("")}
    </div>
    <div class="proof-list">${proofHtml}</div>
  `;
}

function inlineReportMarkup(text) {
  return escapeHtml(text)
    .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}

function renderReportAnswer(rawText) {
  const lines = String(rawText || "No answer returned.")
    .replace(/\r/g, "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const blocks = [];
  let current = { title: "", items: [], numbered: false, lines: [] };
  const flush = () => {
    if (!current.title && !current.items.length && !current.lines.length) return;
    blocks.push(current);
    current = { title: "", items: [], numbered: false, lines: [] };
  };

  lines.forEach((line) => {
    const heading = line.match(/^#{1,4}\s+\**(.+?)\**$/) || line.match(/^\*\*(.+?)\**$/);
    const bullet = line.match(/^[*-]\s+(.+)$/);
    const numbered = line.match(/^\d+[.)]\s+(.+)$/);
    if (heading) {
      flush();
      current.title = heading[1].replace(/\*\*/g, "");
    } else if (numbered) {
      current.numbered = true;
      current.items.push(numbered[1]);
    } else if (bullet) {
      current.items.push(bullet[1]);
    } else if (!current.title && !current.items.length) {
      blocks.push({ title: "", items: [], numbered: false, lines: [line] });
    } else {
      current.lines.push(line);
    }
  });
  flush();

  return blocks.map((block) => {
    if (!block.title && !block.items.length) {
      return `<p class="report-intro">${block.lines.map(inlineReportMarkup).join("<br>")}</p>`;
    }
    const listHtml = block.items.length
      ? `<ul class="report-list ${block.numbered ? "numbered" : ""}">${block.items.map((item) => `<li>${inlineReportMarkup(item)}</li>`).join("")}</ul>`
      : "";
    const lineHtml = block.lines.map((line) => `<p class="report-line">${inlineReportMarkup(line)}</p>`).join("");
    return `
      <section class="report-section">
        ${block.title ? `<h4>${inlineReportMarkup(block.title)}</h4>` : ""}
        ${lineHtml}
        ${listHtml}
      </section>`;
  }).join("");
}

function parseProofRow(row) {
  const text = String(row || "");
  const parts = text.split("|").map((part) => part.trim());
  return {
    date: parts[0] || "Proof",
    description: parts[1] || text,
    amount: parts[2] || "Used",
    category: parts[3] || "",
  };
}

function backendAnswerToHtml(result) {
  const rows = Array.isArray(result.transactions) ? result.transactions : [];
  const generalIntents = new Set(["general_finance_query", "investment_education", "budgeting_help"]);
  const sourceLabel = generalIntents.has(result.intent)
    ? "General finance knowledge"
    : result.intent === "personalized_finance_advice"
      ? (result.uses_statement ? "Statement + finance guidance" : "General finance guidance")
      : result.uses_statement
        ? "Uploaded data"
        : "Finance assistant";
  const referenceId = rows.length ? `ref-${++referenceCounter}` : "";
  if (referenceId) referenceStore.set(referenceId, rows.map(parseProofRow));
  const proofSection = rows.length
    ? `<button class="reference-link-btn" type="button" data-reference-id="${referenceId}">View Reference</button>`
    : "";

  return `
    <div class="advisor-report">
      <div class="advisor-title">
        <img src="logo.png" alt="FIN-ONE">
        <h3>FIN-ONE advisor</h3>
      </div>
      ${renderReportAnswer(result.answer)}
    </div>
    <div class="calculation-grid answer-meta">
      <div class="calc-pill"><span>Model</span><strong>${escapeHtml(result.model_used || "backend")}</strong></div>
      <div class="calc-pill"><span>Reference rows</span><strong>${rows.length}</strong></div>
      <div class="calc-pill"><span>Source</span><strong>${escapeHtml(sourceLabel)}</strong></div>
    </div>
    ${proofSection}
  `;
}

function thinkingHtml() {
  return `
    <div class="thinking-card">
      <span></span><span></span><span></span>
      <strong>FIN-ONE is preparing your answer...</strong>
    </div>`;
}

function firstAdvisorGreeting(intent, usesStatement) {
  const generalIntents = new Set(["general_finance_query", "investment_education", "budgeting_help"]);
  const greeting = generalIntents.has(intent)
    ? "Hi, I can help with finance and investment questions in simple language."
    : intent === "personalized_finance_advice" && usesStatement
      ? "Hi, I combined your statement metrics with practical finance guidance."
      : usesStatement
        ? "Hi, I have your statement context ready. I will keep the answer direct and show the calculation behind it."
        : "Hi, I can give general guidance now and personalize it after you upload a statement.";
  return `
    <p class="advisor-greeting">
      ${escapeHtml(greeting)}
    </p>`;
}

function withFirstGreeting(html, shouldGreet, intent, usesStatement) {
  if (!shouldGreet) return html;
  return html.replace('<div class="advisor-report">', `<div class="advisor-report">${firstAdvisorGreeting(intent, usesStatement)}`);
}

function splitAnswerFlow(html) {
  const chunks = [];
  const advisorStart = html.indexOf('<div class="advisor-report">');
  const metaStart = html.indexOf('<div class="calculation-grid answer-meta">');
  if (advisorStart >= 0 && metaStart > advisorStart) {
    const advisorHtml = html.slice(advisorStart, metaStart);
    const metaHtml = html.slice(metaStart);
    const titleEnd = advisorHtml.indexOf('</div>', advisorHtml.indexOf('advisor-title'));
    if (titleEnd > 0) chunks.push(advisorHtml.slice(0, titleEnd + 6));
    const body = advisorHtml.slice(titleEnd > 0 ? titleEnd + 6 : 0);
    const sections = body.match(/<section class="report-section">[\s\S]*?<\/section>|<p class="report-intro">[\s\S]*?<\/p>|<p class="advisor-greeting">[\s\S]*?<\/p>/g) || [];
    chunks.push(...sections);
    const covered = sections.join("");
    const remainder = body.replace(covered, "").trim();
    if (remainder) chunks.push(remainder);
    chunks.push(metaHtml);
    return chunks.filter(Boolean);
  }
  return [html];
}

async function revealAssistantAnswer(message, fullHtml, generationId) {
  const chunks = splitAnswerFlow(fullHtml);
  let current = "";
  for (const chunk of chunks) {
    if (generationId !== activeGenerationId) return;
    current += chunk;
    updateMessage(message, current, { persist: false, sync: false, forceScroll: isChatNearBottom() });
    await sleep(Math.min(420, Math.max(140, chunk.length * 1.4)));
  }
  updateMessage(message, fullHtml, { persist: true, sync: true, forceScroll: isChatNearBottom() });
}

function setTransactionsFromApi(apiTransactions, table = null, analytics = {}) {
  if (!Array.isArray(apiTransactions) || !apiTransactions.length) return;
  transactions = apiTransactions.map((item) => ({
    date: item.date || "",
    description: item.description || "",
    ref: item.ref || "",
    withdrawal: Number(item.withdrawal || 0),
    deposit: Number(item.deposit || 0),
    balance: Number(item.balance || 0),
    category: item.category || "Other",
    fraudStatus: item.fraud_status || "legitimate",
    fraudLabel: item.fraud_label || "Legitimate",
    fraudScore: Number(item.fraud_score || 0),
  }));
  fraudDetection = analytics.fraud_detection || analytics.fraudDetection || { summary: { legitimate: 0, warning: 0, danger: 0 }, points: [], features: [] };
  if (table && Array.isArray(table.columns) && Array.isArray(table.rows)) {
    tableColumns = withFraudColumn(table.columns);
    tableRows = table.rows.map((row, index) => ({
      ...row,
      Fraud: transactions[index]?.fraudLabel || "Legitimate",
      FraudStatus: transactions[index]?.fraudStatus || "legitimate",
      FraudScore: transactions[index]?.fraudScore || 0,
    }));
  } else {
    tableColumns = defaultTableColumns;
    tableRows = transactions.map((r) => ({
      Date: r.date,
      Description: r.description,
      Reference: r.ref,
      Withdrawal: r.withdrawal,
      Deposit: r.deposit,
      Balance: r.balance,
      Fraud: r.fraudLabel,
      FraudStatus: r.fraudStatus,
      FraudScore: r.fraudScore,
      Category: r.category,
    }));
  }
  categoryClusters = analytics.category_clusters || analytics.categoryClusters || { points: [], clusters: [], k: 0, features: [] };
  renderMetrics();
  renderFlowChart();
  renderBalanceTrend();
  renderCategories();
  renderCategoryClusters();
  renderFraudDetection();
  renderTransactions();
  updateProfileStatus();
}

function updateProfileStatus() {
  updateAccountMenu();
}

function resetVisibleDatasetState() {
  transactions = [];
  tableColumns = [];
  tableRows = [];
  categoryClusters = { points: [], clusters: [], k: 0, features: [] };
  fraudDetection = { summary: { legitimate: 0, warning: 0, danger: 0 }, points: [], features: [] };
  backendReady = false;
  activeStatementId = null;
  selectedFileName = "";
  const status = document.getElementById("datasetStatus");
  status.textContent = "No statement loaded";
  status.classList.remove("loaded");
  document.getElementById("dropTitle").textContent = "Attach bank statement";
  document.getElementById("dropCopy").textContent = "PDF, CSV or Excel - saved in My Statements";
  renderMetrics();
  renderFlowChart();
  renderBalanceTrend();
  renderCategories();
  renderCategoryClusters();
  renderFraudDetection();
  renderTransactions();
  renderStatements();
  updateProfileStatus();
}

async function refreshBackendAnalytics() {
  try {
    const response = await fetch(`${API_BASE}/api/analytics`, { headers: authHeaders() });
    if (!response.ok) return false;
    const payload = await response.json();
    if (payload.transactions?.length) {
      backendReady = true;
      if (payload.statement?.id) {
        activeStatementId = payload.statement.id;
        selectedFileName = payload.statement.filename || selectedFileName;
      }
      setTransactionsFromApi(payload.transactions, payload.table, payload);
      document.getElementById("datasetStatus").textContent = "Statement loaded";
      return true;
    }
  } catch (_error) {
    return false;
  }
  return false;
}

function statementMetaText(statement) {
  const rows = Number(statement?.row_count || 0).toLocaleString("en-IN");
  const date = statement?.created_at
    ? new Date(statement.created_at).toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })
    : "Saved statement";
  return `${rows} rows - ${date}`;
}

function renderStatements() {
  const list = document.getElementById("statementList");
  const activeName = document.getElementById("activeStatementName");
  const activeMeta = document.getElementById("activeStatementMeta");
  if (!list) return;
  const active = savedStatements.find((item) => String(item.id) === String(activeStatementId) || item.selected);
  if (activeName && activeMeta) {
    activeName.textContent = active?.filename || "None selected";
    activeMeta.textContent = active ? statementMetaText(active) : "Select a statement to start querying.";
  }
  if (!savedStatements.length) {
    list.innerHTML = `<div class="empty-state">No saved statements yet. Upload one above and it will stay available here for future querying.</div>`;
    return;
  }
  list.innerHTML = savedStatements.map((statement) => {
    const isActive = String(statement.id) === String(activeStatementId) || statement.selected;
    return `
      <article class="statement-card ${isActive ? "active" : ""}">
        <div class="statement-main">
          <strong title="${escapeHtml(statement.filename || "Statement")}">${escapeHtml(statement.filename || "Statement")}</strong>
          <small>${escapeHtml(statementMetaText(statement))}</small>
        </div>
        <div class="statement-actions">
          ${isActive ? `<span class="statement-selected-pill">Selected</span>` : ""}
          <button class="${isActive ? "ghost-btn" : "primary-btn"}" type="button" data-statement-select="${statement.id}">
            ${isActive ? "Use now" : "Select"}
          </button>
          <button class="statement-delete-btn" type="button" data-statement-delete="${statement.id}" aria-label="Delete statement">
            <svg width="13" height="13" viewBox="0 0 12 12" fill="none"><path d="M2.5 3.5h7M5 1.8h2M4 5v4M8 5v4M3.2 3.5l.4 6.2a1 1 0 0 0 1 .9h2.8a1 1 0 0 0 1-.9l.4-6.2" stroke="currentColor" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </button>
        </div>
      </article>`;
  }).join("");
}

async function loadStatements() {
  try {
    const response = await fetch(`${API_BASE}/api/statements`, { headers: authHeaders() });
    if (!response.ok) return false;
    const payload = await response.json();
    savedStatements = Array.isArray(payload.statements) ? payload.statements : [];
    activeStatementId = payload.active_statement?.id || savedStatements.find((item) => item.selected)?.id || null;
    selectedFileName = payload.active_statement?.filename || "";
    if (!activeStatementId) {
      backendReady = false;
      transactions = [];
      tableColumns = [];
      tableRows = [];
      categoryClusters = { points: [], clusters: [], k: 0, features: [] };
      fraudDetection = { summary: { legitimate: 0, warning: 0, danger: 0 }, points: [], features: [] };
      const status = document.getElementById("datasetStatus");
      status.textContent = "No statement loaded";
      status.classList.remove("loaded");
      renderMetrics();
      renderFlowChart();
      renderBalanceTrend();
      renderCategories();
      renderCategoryClusters();
      renderFraudDetection();
      renderTransactions();
    }
    renderStatements();
    return true;
  } catch (_error) {
    renderStatements();
    return false;
  }
}

async function selectStatement(statementId) {
  if (!statementId) return;
  const status = document.getElementById("datasetStatus");
  status.textContent = "Loading statement...";
  status.classList.remove("loaded");
  const response = await fetch(`${API_BASE}/api/statements/select`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ statement_id: statementId }),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `Backend returned ${response.status}`);
  backendReady = true;
  activeStatementId = payload.statement?.id || statementId;
  selectedFileName = payload.statement?.filename || selectedFileName;
  setTransactionsFromApi(payload.transactions || [], payload.table, payload);
  savedStatements = savedStatements.map((item) => ({ ...item, selected: String(item.id) === String(activeStatementId) }));
  status.textContent = "Statement loaded";
  status.classList.add("loaded");
  document.getElementById("dropTitle").textContent = selectedFileName || "Statement selected";
  document.getElementById("dropCopy").textContent = "Ready - ask questions in chat";
  renderStatements();
}

async function uploadStatementFile(file) {
  if (!file) return;
  const known = savedStatements.find((statement) => statement.filename === file.name);
  if (known) {
    addMessage(
      "assistant",
      `<h3>Statement already saved</h3>
       <p class="answer-summary">${escapeHtml(file.name)} already exists in My Statements. I did not upload it again, so your current selected statement was not disturbed.</p>
       <div class="calculation-grid">
         <div class="calc-pill"><span>Status</span><strong>Duplicate</strong></div>
         <div class="calc-pill"><span>Saved rows</span><strong>${Number(known.row_count || 0).toLocaleString("en-IN")}</strong></div>
         <div class="calc-pill"><span>Action</span><strong>Select in My Statements</strong></div>
       </div>`,
      { persist: false }
    );
    switchView("statements");
    return;
  }
  selectedFileName = file.name;
  const pill = document.getElementById("datasetStatus");
  const title = document.getElementById("dropTitle");
  const copy = document.getElementById("dropCopy");
  const s = activeSession();
  if (s) {
    s.statementName = file.name;
    s.requiresStatement = false;
    s.showStatementReminder = false;
    saveStoredSessions();
  }
  pill.textContent = "Processing statement...";
  pill.classList.remove("loaded");
  title.textContent = file.name;
  copy.textContent = "Saving statement and building analytics...";
  addMessage("user", `<strong>Uploaded:</strong> ${escapeHtml(file.name)}`, { persist: false });
  const processingMessage = addMessage("assistant", `<h3>Processing statement</h3>
    <div class="processing-loader"><span class="loader-ring"></span><span>Saving this statement to My Statements...</span></div>`, { persist: false });

  try {
    const formData = new FormData();
    formData.append("file", file, file.name);
    const response = await fetch(`${API_BASE}/api/statements`, { method: "POST", headers: authHeaders(), body: formData });
    const payload = await response.json();
    if (!response.ok) {
      if (payload.code === "duplicate_statement") {
        await loadStatements();
        updateMessage(
          processingMessage,
          `<h3>Statement already saved</h3>
           <p class="answer-summary">${escapeHtml(payload.message || payload.error || "This statement already exists in My Statements.")}</p>
           <div class="calculation-grid">
             <div class="calc-pill"><span>Status</span><strong>Duplicate</strong></div>
             <div class="calc-pill"><span>Current data</span><strong>Unchanged</strong></div>
             <div class="calc-pill"><span>Next</span><strong>Select saved file</strong></div>
           </div>`
        );
        switchView("statements");
        return;
      }
      throw new Error(payload.error || `Backend returned ${response.status}`);
    }
    backendReady = true;
    activeStatementId = payload.statement?.id || null;
    selectedFileName = payload.statement?.filename || file.name;
    setTransactionsFromApi(payload.transactions || [], payload.table, payload);
    await loadStatements();
    pill.textContent = "Statement loaded";
    pill.classList.add("loaded");
    copy.textContent = "Saved - ask questions in chat";
    const summary = payload.summary || {};
    updateMessage(
      processingMessage,
      `<h3>Statement ready</h3>
       <p class="answer-summary">${escapeHtml(payload.message || "Your statement has been saved and selected.")}</p>
       <div class="calculation-grid">
         <div class="calc-pill"><span>Rows</span><strong>${summary.rows || payload.row_count || transactions.length}</strong></div>
         <div class="calc-pill"><span>Preprocess</span><strong>${summary.preprocess_seconds ?? "-"}s</strong></div>
         <div class="calc-pill"><span>Saved as</span><strong>My Statements</strong></div>
       </div>`
    );
  } catch (error) {
    backendReady = false;
    pill.textContent = "Backend offline";
    pill.classList.remove("loaded");
    copy.textContent = "Start the FIN-ONE API server, then upload again.";
    updateMessage(
      processingMessage,
      `<h3>Could not process statement</h3>
       <p class="answer-summary">${escapeHtml(error.message)}. Start the backend server at <code>http://127.0.0.1:8000</code> and upload again.</p>`
    );
  }
}

/* ─── Rendering ──────────────────────────────────────────────────────── */
function renderSessions() {
  const list = document.getElementById("sessionList");
  list.innerHTML = sessions
    .map(
      (s) => `
      <div class="session-row ${s.id === activeSessionId ? "active" : ""}">
        <button class="session-item" type="button" data-session-id="${s.id}">
          <strong>${escapeHtml(cleanSessionTitle(s.title, s.messages))}</strong>
          <small>${escapeHtml(s.updated)}</small>
        </button>
        <button class="session-delete-btn" type="button" data-session-delete="${s.id}" aria-label="Delete chat">
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none"><path d="M2.5 3.5h7M5 1.8h2M4 5v4M8 5v4M3.2 3.5l.4 6.2a1 1 0 0 0 1 .9h2.8a1 1 0 0 0 1-.9l.4-6.2" stroke="currentColor" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </button>
      </div>`
    )
    .join("");
  list.querySelectorAll(".session-item").forEach((btn) =>
    btn.addEventListener("click", () => {
      const nextSession = sessions.find((s) => String(s.id) === String(btn.dataset.sessionId));
      if (nextSession && String(activeSessionId) !== String(nextSession.id)) {
        nextSession.showStatementReminder = Boolean(nextSession.requiresStatement);
      }
      activeSessionId = btn.dataset.sessionId;
      saveStoredSessions();
      renderSessions();
      renderMessages();
      switchView("chat");
    })
  );
  list.querySelectorAll("[data-session-delete]").forEach((btn) =>
    btn.addEventListener("click", async (event) => {
      event.stopPropagation();
      await deleteSession(btn.dataset.sessionDelete);
    })
  );
}

async function deleteSession(sessionId) {
  const index = sessions.findIndex((s) => String(s.id) === String(sessionId));
  if (index < 0) return;
  const session = sessions[index];
  sessions.splice(index, 1);
  if (!sessions.length) sessions = [newSession()];
  if (String(activeSessionId) === String(sessionId)) activeSessionId = sessions[0].id;
  saveStoredSessions();
  renderSessions();
  renderMessages();
  if (authToken && currentUser && Number.isFinite(Number(session.id))) {
    try {
      await fetch(`${API_BASE}/api/chats/${session.id}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
    } catch (_error) {
      // Local deletion already happened; remote sync can catch up later.
    }
  }
}

function isChatNearBottom() {
  const scroll = document.getElementById("chatScroll");
  if (!scroll) return true;
  return scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 90;
}

function scrollChatToBottom(behavior = "smooth") {
  const scroll = document.getElementById("chatScroll");
  if (!scroll) return;
  scroll.scrollTo({ top: scroll.scrollHeight, behavior });
  updateScrollBottomButton();
}

function updateScrollBottomButton() {
  const button = document.getElementById("scrollBottomBtn");
  const scroll = document.getElementById("chatScroll");
  if (!button || !scroll) return;
  const shouldShow = scroll.scrollHeight > scroll.clientHeight + 120 && !isChatNearBottom();
  button.classList.toggle("is-hidden", !shouldShow);
}

function renderMessages(options = {}) {
  const list = document.getElementById("messageList");
  const shouldStickToBottom = options.forceScroll || isChatNearBottom();
  const messages = activeSession().messages;
  const welcome = document.getElementById("welcomePanel");
  if (welcome) {
    welcome.classList.toggle("is-hidden", messages.length > 0);
  }
  list.innerHTML = `${statementReminderHtml()}${messages.map(
      (m) => `
      <article class="message ${m.role}">
        <div class="avatar">${m.role === "user" ? "U" : '<img src="logo.png" alt="FIN-ONE">'}</div>
        <div class="message-body">${m.html}</div>
      </article>`
    )
    .join("")}`;
  list.querySelectorAll("[data-reference-id]").forEach((button) => {
    button.addEventListener("click", () => openReferenceDialog(button.dataset.referenceId));
  });
  if (shouldStickToBottom) scrollChatToBottom(options.instant ? "auto" : "smooth");
  updateScrollBottomButton();
}

function openReferenceDialog(referenceId) {
  const dialog = document.getElementById("referenceDialog");
  const rowsEl = document.getElementById("referenceRows");
  const rows = referenceStore.get(referenceId) || [];
  if (!rowsEl) return;
  rowsEl.innerHTML = rows.length
    ? rows.map((row) => `
        <tr>
          <td>${escapeHtml(row.date)}</td>
          <td>${escapeHtml(row.description)}</td>
          <td>${escapeHtml(row.amount)}</td>
          <td>${escapeHtml(row.category || "-")}</td>
        </tr>`).join("")
    : `<tr><td colspan="4">No reference rows available.</td></tr>`;
  dialog?.showModal();
}

function addMessage(role, html, options = {}) {
  const s = activeSession();
  const message = { role, html, persist: options.persist !== false };
  s.messages.push(message);
  s.updated = "Just now";
  if (role === "user" && shouldPersistMessage(message)) {
    const hasPreviousQuery = s.messages.some((m) => m !== message && m.role === "user" && shouldPersistMessage(m));
    if (!hasPreviousQuery || /^Uploaded:/i.test(s.title) || s.title === "New conversation") {
      s.title = cleanSessionTitle("", [message]);
    }
  }
  saveStoredSessions();
  renderSessions();
  renderMessages({ forceScroll: options.forceScroll !== false });
  if (shouldPersistMessage(message)) syncActiveSession();
  return message;
}

function updateMessage(message, html, options = {}) {
  message.html = html;
  if (options.persist === true) message.persist = true;
  if (options.persist !== false) saveStoredSessions();
  renderMessages({ forceScroll: options.forceScroll === true });
  if (options.sync !== false && shouldPersistMessage(message)) syncActiveSession();
}

async function askQuestion(q) {
  const clean = q.trim();
  if (!clean) return;
  if (isAnswering) return;
  isAnswering = true;
  const session = activeSession();
  const shouldGreet = !session.messages.some((m) => m.role === "assistant" && shouldPersistMessage(m));
  const previousUserQuestion = [...session.messages]
    .reverse()
    .find((m) => m.role === "user" && shouldPersistMessage(m));
  addMessage("user", escapeHtml(clean));
  const generationId = ++activeGenerationId;
  const assistantMessage = addMessage("assistant", thinkingHtml(), { persist: false });
  const startedAt = Date.now();
  try {
    const response = await fetch(`${API_BASE}/api/ask`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        question: clean,
        statement_id: activeStatementId,
        previous_question: previousUserQuestion ? plainMessageText(previousUserQuestion.html) : "",
      }),
    });
    const result = await response.json().catch(() => ({}));
    await sleep(Math.max(0, 1000 - (Date.now() - startedAt)));
    if (!response.ok) {
      const message = result.answer || result.error || `FIN-ONE could not complete this request. Server returned ${response.status}.`;
      updateMessage(
        assistantMessage,
        `<h3>Request needs attention</h3>
         <p class="answer-summary">${escapeHtml(message)}</p>
         <div class="calculation-grid">
           <div class="calc-pill"><span>Status</span><strong>${result.needs_statement ? "Statement needed" : "Request failed"}</strong></div>
           <div class="calc-pill"><span>Question saved</span><strong>Yes</strong></div>
           <div class="calc-pill"><span>Data source</span><strong>${activeStatementId ? "Selected statement" : "None"}</strong></div>
         </div>`,
        { persist: true, sync: true, forceScroll: isChatNearBottom() }
      );
      if (result.needs_statement) {
        activeStatementId = null;
        backendReady = false;
        await loadStatements();
      }
      return;
    }
    if (result.needs_statement) {
      activeStatementId = null;
      backendReady = false;
      await loadStatements();
    } else if (result.uses_statement) {
      backendReady = true;
    }
    await revealAssistantAnswer(
      assistantMessage,
      withFirstGreeting(backendAnswerToHtml(result), shouldGreet, result.intent, result.uses_statement),
      generationId
    );
  } catch (error) {
    await sleep(Math.max(0, 1000 - (Date.now() - startedAt)));
    updateMessage(
      assistantMessage,
      `<h3>Backend unavailable</h3>
       <p class="answer-summary">FIN-ONE cannot reach the local API server right now, so I cannot answer from your uploaded statement. Start the backend at <code>http://127.0.0.1:8000</code>, refresh the page, upload the statement again, and then ask this question.</p>
       <div class="calculation-grid">
         <div class="calc-pill"><span>Status</span><strong>Offline</strong></div>
         <div class="calc-pill"><span>Question saved</span><strong>Yes</strong></div>
         <div class="calc-pill"><span>Data source</span><strong>None</strong></div>
       </div>`,
      { persist: true, sync: true, forceScroll: isChatNearBottom() }
    );
  } finally {
    isAnswering = false;
  }
}

function switchView(viewId) {
  document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.view === viewId));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === viewId));
  placeFooter(viewId);
}

function placeFooter(viewId) {
  const footer = document.querySelector(".site-footer");
  if (!footer) return;
  if (viewId === "chat") {
    footer.style.display = "none";
    document.querySelector(".main-area")?.appendChild(footer);
    return;
  }
  const target = document.querySelector(`#${viewId} .scroll-inner`);
  if (target) {
    footer.style.display = "block";
    target.appendChild(footer);
  }
}

/* ─── Analytics renderers ────────────────────────────────────────────── */
function renderMetrics() {
  const totalW = sum(transactions, "withdrawal");
  const totalD = sum(transactions, "deposit");
  const latestBalance = [...transactions].reverse().find((r) => Number.isFinite(Number(r.balance)))?.balance || 0;
  const items = [
    { label: "Current balance", value: formatINR(latestBalance), note: "From last statement row" },
    { label: "Total withdrawals", value: formatINR(totalW), note: "All debit entries" },
    { label: "Total deposits", value: formatINR(totalD), note: "All credit entries" },
    { label: "Net movement", value: formatINR(totalD - totalW), note: "Deposits minus withdrawals" },
  ];
  document.getElementById("metricsGrid").innerHTML = items
    .map(
      (m) => `
      <article class="metric-card">
        <p class="eyebrow">${m.label}</p>
        <strong>${m.value}</strong>
        <small>${m.note}</small>
      </article>`
    )
    .join("");
}

function monthlyFlow() {
  const buckets = {};
  transactions.forEach((r) => {
    const key = r.date ? r.date.slice(0, 7) : "Unknown";
    if (!buckets[key]) {
      buckets[key] = { label: key, withdrawals: 0, deposits: 0 };
    }
    buckets[key].withdrawals += Number(r.withdrawal || 0);
    buckets[key].deposits += Number(r.deposit || 0);
  });
  return Object.keys(buckets)
    .sort()
    .slice(-12)
    .map((key) => ({
      ...buckets[key],
      label: key === "Unknown" ? key : new Date(`${key}-01T00:00:00`).toLocaleDateString("en-IN", { month: "short", year: "2-digit" }),
    }));
}

function renderFlowChart() {
  const data = monthlyFlow();
  const max = Math.max(...data.flatMap((d) => [d.withdrawals, d.deposits]), 1);
  document.getElementById("flowChart").innerHTML = data
    .map((d) => {
      const dh = Math.max((d.deposits / max) * 100, d.deposits ? 3 : 0);
      const wh = Math.max((d.withdrawals / max) * 100, d.withdrawals ? 3 : 0);
      return `
        <div class="bar-group" title="${d.label}: ↑${formatINR(d.deposits)} ↓${formatINR(d.withdrawals)}">
          <div class="bar-stack">
            <span class="bar deposit" style="height:${dh}%"></span>
            <span class="bar withdrawal" style="height:${wh}%"></span>
          </div>
          <span class="bar-label">${d.label}</span>
        </div>`;
    })
    .join("");
}

function smoothPath(coords) {
  if (coords.length < 2) return "";
  return coords
    .map((point, index) => {
      if (index === 0) return `M ${point.x.toFixed(2)} ${point.y.toFixed(2)}`;
      const previous = coords[index - 1];
      const controlX = previous.x + (point.x - previous.x) / 2;
      return `C ${controlX.toFixed(2)} ${previous.y.toFixed(2)}, ${controlX.toFixed(2)} ${point.y.toFixed(2)}, ${point.x.toFixed(2)} ${point.y.toFixed(2)}`;
    })
    .join(" ");
}

function renderBalanceTrend() {
  const el = document.getElementById("balanceTrendChart");
  if (!el) return;
  const points = transactions
    .filter((r) => r.date && Number.isFinite(Number(r.balance)))
    .sort((a, b) => a.date.localeCompare(b.date));
  if (points.length < 2) {
    el.innerHTML = `<div class="empty-chart">Upload a statement to see balance trend.</div>`;
    return;
  }
  const sampled = points.length > 70 ? points.filter((_, i) => i % Math.ceil(points.length / 70) === 0) : points;
  const balances = sampled.map((r) => Number(r.balance));
  const min = Math.min(...balances);
  const max = Math.max(...balances);
  const spread = Math.max(max - min, 1);
  const pad = Math.max(spread * 0.08, 1);
  const domainMin = min - pad;
  const domainMax = max + pad;
  const domainSpread = Math.max(domainMax - domainMin, 1);
  const coords = sampled.map((r, i) => {
    const x = sampled.length === 1 ? 0 : (i / (sampled.length - 1)) * 100;
    const y = 88 - ((Number(r.balance) - domainMin) / domainSpread) * 76;
    return { x, y, row: r };
  });
  const path = smoothPath(coords);
  const area = `${path} L 100 96 L 0 96 Z`;
  const first = sampled[0];
  const last = sampled.at(-1);
  const netChange = Number(last.balance) - Number(first.balance);
  const axisValues = [domainMax, domainMin + domainSpread / 2, domainMin];
  const dateTicks = [sampled[0], sampled[Math.floor(sampled.length / 2)], sampled.at(-1)];
  const peak = sampled[balances.indexOf(max)];
  const trough = sampled[balances.indexOf(min)];
  el.innerHTML = `
    <div class="trend-axis-y">
      ${axisValues.map((value) => `<span>${formatINR(value)}</span>`).join("")}
    </div>
    <svg class="line-chart-svg" viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="Balance trend line chart">
      <defs>
        <linearGradient id="balanceTrendFill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stop-color="#f59e0b" stop-opacity="0.28"></stop>
          <stop offset="70%" stop-color="#7c3aed" stop-opacity="0.08"></stop>
          <stop offset="100%" stop-color="#7c3aed" stop-opacity="0"></stop>
        </linearGradient>
        <linearGradient id="balanceTrendStroke" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0%" stop-color="#fb923c"></stop>
          <stop offset="52%" stop-color="#fbbf24"></stop>
          <stop offset="100%" stop-color="#a78bfa"></stop>
        </linearGradient>
      </defs>
      <path class="trend-area" d="${area}"></path>
      <path class="trend-line" d="${path}"></path>
    </svg>
    <div class="trend-guide" id="trendGuide"></div>
    <div class="trend-tooltip" id="trendTooltip"></div>
    <div class="trend-hit-area" id="trendHitArea" aria-hidden="true"></div>
    ${coords.map((p) => `
      <button class="trend-point" type="button"
        data-x="${p.x.toFixed(2)}"
        data-y="${p.y.toFixed(2)}"
        data-date="${escapeHtml(p.row.date)}"
        data-value="${Number(p.row.balance)}"
        data-description="${escapeHtml(p.row.description || "Balance snapshot")}"
        aria-label="${escapeHtml(prettyDate(p.row.date))} balance ${escapeHtml(formatINR(Number(p.row.balance)))}"></button>`).join("")}
    <div class="trend-axis-x">
      ${dateTicks.map((item) => `<span>${prettyDate(item.date).replace(", ", " ")}</span>`).join("")}
    </div>
    <div class="trend-callout trend-peak">
      <span>Peak</span><strong>${formatINR(max)}</strong><small>${prettyDate(peak.date)}</small>
    </div>
    <div class="trend-callout trend-trough">
      <span>Low</span><strong>${formatINR(min)}</strong><small>${prettyDate(trough.date)}</small>
    </div>
    <div class="trend-stats">
      <span><strong>${formatINR(min)}</strong><small>Low</small></span>
      <span><strong>${formatINR(max)}</strong><small>High</small></span>
      <span class="${netChange >= 0 ? "positive" : "negative"}"><strong>${formatINR(netChange)}</strong><small>Change</small></span>
    </div>`;
  const tooltip = document.getElementById("trendTooltip");
  const guide = document.getElementById("trendGuide");
  const svg = el.querySelector(".line-chart-svg");
  const hitArea = document.getElementById("trendHitArea");
  const pointButtons = Array.from(el.querySelectorAll(".trend-point"));

  const chartPosition = (coord) => {
    const chartRect = el.getBoundingClientRect();
    const svgRect = svg.getBoundingClientRect();
    return {
      left: svgRect.left - chartRect.left + (coord.x / 100) * svgRect.width,
      top: svgRect.top - chartRect.top + (coord.y / 100) * svgRect.height,
    };
  };

  const showCoord = (coord) => {
    const pos = chartPosition(coord);
    tooltip.innerHTML = `
      <strong>${escapeHtml(formatINR(Number(coord.row.balance)))}</strong>
      <small>${escapeHtml(prettyDate(coord.row.date))}</small>
      <em>${escapeHtml(coord.row.description || "Balance snapshot")}</em>`;
    tooltip.style.left = `${pos.left}px`;
    tooltip.style.top = `${pos.top}px`;
    guide.style.left = `${pos.left}px`;
    tooltip.classList.add("is-visible");
    guide.classList.add("is-visible");
    pointButtons.forEach((button) => {
      button.classList.toggle("is-active", button.dataset.date === coord.row.date && Number(button.dataset.value) === Number(coord.row.balance));
    });
  };

  const hideTrendHover = () => {
    tooltip.classList.remove("is-visible");
    guide.classList.remove("is-visible");
    pointButtons.forEach((button) => button.classList.remove("is-active"));
  };

  const coordFromPointer = (event) => {
    const svgRect = svg.getBoundingClientRect();
    const rawX = ((event.clientX - svgRect.left) / svgRect.width) * 100;
    const clampedX = Math.max(0, Math.min(100, rawX));
    return coords.reduce((nearest, coord) =>
      Math.abs(coord.x - clampedX) < Math.abs(nearest.x - clampedX) ? coord : nearest
    , coords[0]);
  };

  pointButtons.forEach((point, index) => {
    const coord = coords[index];
    const positionPoint = () => {
      const pos = chartPosition(coord);
      point.style.left = `${pos.left}px`;
      point.style.top = `${pos.top}px`;
    };
    positionPoint();
    point.addEventListener("mouseenter", () => showCoord(coord));
    point.addEventListener("focus", () => showCoord(coord));
    point.addEventListener("mouseleave", hideTrendHover);
    point.addEventListener("blur", hideTrendHover);
  });

  const trackPointer = (pointer) => {
    showCoord(coordFromPointer(pointer));
  };
  hitArea.addEventListener("mousemove", trackPointer);
  hitArea.addEventListener("touchmove", (event) => {
    event.preventDefault();
    if (event.touches[0]) trackPointer(event.touches[0]);
  }, { passive: false });
  hitArea.addEventListener("mouseleave", hideTrendHover);
  hitArea.addEventListener("touchend", hideTrendHover);
}

function renderCategories() {
  const totals = transactions.reduce((acc, r) => {
    if (r.withdrawal <= 0) return acc;
    acc[r.category] = (acc[r.category] || 0) + r.withdrawal;
    return acc;
  }, {});
  const entries = Object.entries(totals).sort((a, b) => b[1] - a[1]);
  const max = Math.max(...entries.map((e) => e[1]), 1);
  document.getElementById("categoryChart").innerHTML = entries
    .map(
      ([cat, val]) => `
      <div class="category-row">
        <span>${cat}</span>
        <span class="category-track"><span class="category-fill" style="width:${(val / max) * 100}%"></span></span>
        <strong>${formatINR(val)}</strong>
      </div>`
    )
    .join("");
}

function renderCategoryClusters() {
  const chart = document.getElementById("categoryClusterChart");
  const summary = document.getElementById("categoryClusterSummary");
  const pill = document.getElementById("clusterCountPill");
  if (!chart || !summary || !pill) return;

  const categoryPoints = Array.isArray(categoryClusters?.points) ? categoryClusters.points : [];
  const points = Array.isArray(categoryClusters?.transaction_points) && categoryClusters.transaction_points.length
    ? categoryClusters.transaction_points
    : categoryPoints;
  const clusters = Array.isArray(categoryClusters?.clusters) ? categoryClusters.clusters : [];
  if (!points.length) {
    pill.textContent = "No clusters";
    chart.innerHTML = `<div class="empty-chart">Upload a statement to see K-means category clusters.</div>`;
    summary.innerHTML = "";
    return;
  }

  const palette = ["#fb923c", "#a78bfa", "#22c55e", "#38bdf8", "#f43f5e", "#facc15"];
  const xAxis = ["Low", "Medium", "High"];
  const yAxis = ["Dense", "Active", "Light"];
  pill.textContent = `${categoryClusters.k || clusters.length || 1} clusters`;

  chart.innerHTML = `
    <div class="cluster-axis-y">
      ${yAxis.map((value) => `<span>${escapeHtml(String(value))}</span>`).join("")}
    </div>
    <svg class="cluster-chart-svg" viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="K-means scatter plot of spending categories">
      <g class="cluster-grid">
        <path d="M 8 10 H 96 M 8 23 H 96 M 8 36 H 96 M 8 49 H 96 M 8 62 H 96 M 8 75 H 96 M 8 88 H 96 M 8 10 V 88 M 25.6 10 V 88 M 43.2 10 V 88 M 60.8 10 V 88 M 78.4 10 V 88 M 96 10 V 88"></path>
      </g>
      ${points.map((point) => {
        const x = Math.max(8, Math.min(96, Number(point.x || 0)));
        const y = Math.max(10, Math.min(88, 98 - Number(point.y || 0)));
        const radius = categoryClusters?.transaction_points?.length ? Math.max(1.15, Math.min(2.6, Math.sqrt(Number(point.amount || 1)) / 22)) : Math.max(2.5, Math.min(5.4, Number(point.size || 12) / 5));
        const color = palette[Math.abs(Number(point.cluster || 0)) % palette.length];
        const label = `${point.cluster_label || `Cluster ${Number(point.cluster || 0) + 1}`} - ${point.category}: ${formatINR(Number(point.amount || point.total_spend || 0))}`;
        return `
          <g class="cluster-point-wrap">
            <circle class="cluster-point" cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${radius.toFixed(2)}" style="--cluster-color:${color}">
              <title>${escapeHtml(label)}</title>
            </circle>
          </g>`;
      }).join("")}
    </svg>
    <div class="cluster-axis-x">
      ${xAxis.map((value) => `<span>${escapeHtml(String(value))}</span>`).join("")}
    </div>
    <div class="cluster-axis-label x-label">Spend intensity</div>
    <div class="cluster-axis-label y-label">Category behavior</div>`;

  summary.innerHTML = clusters
    .map((cluster, index) => {
      const color = palette[Math.abs(Number(cluster.cluster ?? index)) % palette.length];
      return `
        <span class="cluster-chip">
          <i style="background:${color}"></i>
          <strong>${escapeHtml(cluster.label || `Cluster ${index + 1}`)}</strong>
          <small>${Number(cluster.count || 0).toLocaleString("en-IN")} categories · ${formatINR(Number(cluster.total_spend || 0))}</small>
        </span>`;
    })
    .join("");
  const clusterCategories = clusters.reduce((acc, cluster) => {
    acc[cluster.cluster] = categoryPoints
      .filter((point) => Number(point.cluster) === Number(cluster.cluster))
      .map((point) => point.category)
      .slice(0, 3);
    return acc;
  }, {});
  summary.innerHTML = clusters
    .map((cluster, index) => {
      const color = palette[Math.abs(Number(cluster.cluster ?? index)) % palette.length];
      const names = clusterCategories[cluster.cluster]?.length
        ? clusterCategories[cluster.cluster].join(", ")
        : `${Number(cluster.count || 0).toLocaleString("en-IN")} categories`;
      return `
        <span class="cluster-chip">
          <i style="background:${color}"></i>
          <strong>${escapeHtml(cluster.label || `Cluster ${index + 1}`)}</strong>
          <small>${escapeHtml(names)} - ${formatINR(Number(cluster.total_spend || 0))}</small>
        </span>`;
    })
    .join("");
}

function renderFraudDetection() {
  const chart = document.getElementById("fraudRiskChart");
  const summaryEl = document.getElementById("fraudRiskSummary");
  const pill = document.getElementById("fraudRiskPill");
  if (!chart || !summaryEl || !pill) return;

  const summary = fraudDetection?.summary || { legitimate: 0, warning: 0, danger: 0 };
  const total = Math.max(Number(summary.legitimate || 0) + Number(summary.warning || 0) + Number(summary.danger || 0), 1);
  const danger = Number(summary.danger || 0);
  const warning = Number(summary.warning || 0);
  const legitimate = Number(summary.legitimate || 0);
  const points = Array.isArray(fraudDetection?.points) ? fraudDetection.points.slice(-160) : [];
  const maxScore = Math.max(...points.map((point) => Number(point.score || 0)), 100);
  pill.textContent = `${danger + warning} flagged`;

  chart.innerHTML = `
    <div class="risk-bars">
      ${[
        ["legitimate", "Legitimate", legitimate],
        ["warning", "Warning", warning],
        ["danger", "Danger", danger],
      ].map(([status, label, value]) => `
        <div class="risk-bar-row">
          <span>${label}</span>
          <strong>${Number(value).toLocaleString("en-IN")}</strong>
          <i><b class="${status}" style="width:${Math.max((Number(value) / total) * 100, Number(value) ? 4 : 0)}%"></b></i>
        </div>`).join("")}
    </div>
    <svg class="risk-spark-svg" viewBox="0 0 100 42" preserveAspectRatio="none" role="img" aria-label="Fraud risk score graph">
      <path class="risk-grid" d="M 0 8 H 100 M 0 21 H 100 M 0 34 H 100"></path>
      ${points.map((point, index) => {
        const x = points.length <= 1 ? 4 : 4 + (index / (points.length - 1)) * 92;
        const y = 36 - (Number(point.score || 0) / maxScore) * 30;
        return `<circle class="risk-dot ${escapeHtml(point.status || "legitimate")}" cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="1.45">
          <title>${escapeHtml(`${point.label || "Legitimate"}: ${Number(point.score || 0).toFixed(0)} - ${point.category || "Other"} ${formatINR(Number(point.amount || 0))}`)}</title>
        </circle>`;
      }).join("")}
    </svg>`;

  summaryEl.innerHTML = [
    ["legitimate", "Legitimate", legitimate],
    ["warning", "Warning", warning],
    ["danger", "Danger", danger],
  ].map(([status, label, value]) => `
    <span class="cluster-chip risk-chip">
      <i class="${status}"></i>
      <strong>${label}</strong>
      <small>${Number(value).toLocaleString("en-IN")} transactions</small>
    </span>`).join("");
}

function renderTransactions(filter = "") {
  const text = filter.trim().toLowerCase();
  const columns = tableColumns.length ? tableColumns : defaultTableColumns;
  const rows = (tableRows.length ? tableRows : transactions.map((r) => ({
    Date: r.date,
    Description: r.description,
    Reference: r.ref,
    Withdrawal: r.withdrawal,
    Deposit: r.deposit,
    Balance: r.balance,
    Fraud: r.fraudLabel,
    FraudStatus: r.fraudStatus,
    FraudScore: r.fraudScore,
    Category: r.category,
  }))).filter((r) => (!text ? true : rowSearchText(r).includes(text)));
  const header = document.getElementById("transactionHead");
  if (header) {
    header.innerHTML = `<tr>${columns.map((col) => `<th>${escapeHtml(col)}</th>`).join("")}</tr>`;
  }
  if (!rows.length) {
    document.getElementById("transactionRows").innerHTML = `
      <tr>
        <td colspan="${Math.max(columns.length, 1)}" style="text-align:center;color:var(--text-3);padding:28px;">No statement loaded yet.</td>
      </tr>`;
    return;
  }
  document.getElementById("transactionRows").innerHTML = rows
    .map(
      (r) => `
      <tr>
        ${columns.map((col) => {
          if (/^fraud$/i.test(col)) return `<td class="fraud-cell">${fraudCellHtml(r)}</td>`;
          const cls = /(withdraw|debit|dr)/i.test(col) ? "money withdrawal" : /(deposit|credit|cr)/i.test(col) ? "money deposit" : /balance/i.test(col) ? "balance" : "";
          return `<td class="${cls}">${escapeHtml(displayValue(r[col], col))}</td>`;
        }).join("")}
      </tr>`
    )
    .join("");
}

/* ─── Event bindings ─────────────────────────────────────────────────── */
function bindNavigation() {
  document.querySelectorAll(".nav-tab").forEach((b) =>
    b.addEventListener("click", () => switchView(b.dataset.view))
  );
}

function bindComposer() {
  const form = document.getElementById("queryForm");
  const input = document.getElementById("queryInput");

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    askQuestion(input.value);
    input.value = "";
    resizeTextarea(input);
  });

  input.addEventListener("input", () => resizeTextarea(input));
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
  });
}

function resizeTextarea(ta) {
  ta.style.height = "auto";
  ta.style.height = Math.min(ta.scrollHeight, 160) + "px";
}

function bindChatScroll() {
  const scroll = document.getElementById("chatScroll");
  const button = document.getElementById("scrollBottomBtn");
  scroll?.addEventListener("scroll", updateScrollBottomButton, { passive: true });
  button?.addEventListener("click", () => scrollChatToBottom("smooth"));
  updateScrollBottomButton();
}

function bindUpload() {
  const zone = document.getElementById("initialDropZone");
  const initialInput = document.getElementById("initialFileInput");
  const input = document.getElementById("fileInput");
  const plus = document.getElementById("uploadPlusBtn");

  async function setFile(file) {
    await uploadStatementFile(file);
  }

  input?.addEventListener("change", () => setFile(input.files[0]));
  initialInput?.addEventListener("change", () => setFile(initialInput.files[0]));
  plus?.addEventListener("click", () => input?.click());
  zone?.addEventListener("click", () => initialInput?.click());

  ["dragenter", "dragover"].forEach((ev) =>
    zone?.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.add("is-dragging"); })
  );
  ["dragleave", "drop"].forEach((ev) =>
    zone?.addEventListener(ev, (e) => {
      e.preventDefault();
      zone.classList.remove("is-dragging");
      if (ev === "drop") setFile(e.dataTransfer.files[0]);
    })
  );
}

function bindStatements() {
  const input = document.getElementById("statementFileInput");
  const uploadBtn = document.getElementById("statementUploadBtn");
  const uploadPanel = document.getElementById("statementUploadPanel");
  const list = document.getElementById("statementList");
  const refresh = document.getElementById("refreshStatementsBtn");

  const chooseFile = () => input?.click();
  uploadBtn?.addEventListener("click", chooseFile);
  uploadPanel?.addEventListener("click", chooseFile);
  input?.addEventListener("change", () => uploadStatementFile(input.files[0]));
  refresh?.addEventListener("click", () => loadStatements());
  list?.addEventListener("click", async (event) => {
    const deleteButton = event.target.closest("[data-statement-delete]");
    if (deleteButton) {
      event.stopPropagation();
      await deleteStatement(deleteButton.dataset.statementDelete);
      return;
    }
    const button = event.target.closest("[data-statement-select]");
    if (!button) return;
    try {
      await selectStatement(button.dataset.statementSelect);
      switchView("chat");
    } catch (error) {
      addMessage("assistant", `<h3>Could not select statement</h3><p class="answer-summary">${escapeHtml(error.message)}</p>`);
    }
  });

  ["dragenter", "dragover"].forEach((ev) =>
    uploadPanel?.addEventListener(ev, (e) => { e.preventDefault(); uploadPanel.classList.add("is-dragging"); })
  );
  ["dragleave", "drop"].forEach((ev) =>
    uploadPanel?.addEventListener(ev, (e) => {
      e.preventDefault();
      uploadPanel.classList.remove("is-dragging");
      if (ev === "drop") uploadStatementFile(e.dataTransfer.files[0]);
    })
  );
}

async function deleteStatement(statementId) {
  if (!statementId) return;
  try {
    const response = await fetch(`${API_BASE}/api/statements/${statementId}`, {
      method: "DELETE",
      headers: authHeaders(),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.error || "Could not delete statement.");
    savedStatements = savedStatements.filter((item) => String(item.id) !== String(statementId));
    if (String(activeStatementId) === String(statementId)) {
      resetVisibleDatasetState();
    }
    await loadStatements();
  } catch (error) {
    addMessage("assistant", `<h3>Could not delete statement</h3><p class="answer-summary">${escapeHtml(error.message)}</p>`);
  }
}

function bindNewChat() {
  document.getElementById("newChatBtn").addEventListener("click", () => {
    const s = newSession();
    sessions = [s, ...sessions];
    activeSessionId = s.id;
    saveStoredSessions();
    renderSessions();
    renderMessages();
    switchView("chat");
  });
}

function bindExplorer() {
  document.getElementById("tableSearch").addEventListener("input", (e) => renderTransactions(e.target.value));
  document.getElementById("downloadCleanedBtn").addEventListener("click", () => {
    if (backendReady) {
      const a = Object.assign(document.createElement("a"), {
        href: `${API_BASE}/api/cleaned.csv`,
        download: selectedFileName ? `${selectedFileName.replace(/\.[^.]+$/, "")}-cleaned.csv` : "fin-one-cleaned-data.csv",
      });
      a.click();
      return;
    }
    const headers = ["Date", "Description", "Ref", "Withdrawal", "Deposit", "Balance", "Fraud", "Fraud Score", "Category"];
    const rows = transactions.map((r) => [r.date, r.description, r.ref, r.withdrawal, r.deposit, r.balance, r.fraudLabel, r.fraudScore, r.category]);
    const csv = [headers, ...rows].map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n");
    const a = Object.assign(document.createElement("a"), {
      href: URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" })),
      download: selectedFileName ? `${selectedFileName.replace(/\.[^.]+$/, "")}-cleaned.csv` : "fin-one-transactions.csv",
    });
    a.click();
    URL.revokeObjectURL(a.href);
  });
}

function bindDialogs() {
  const dialog = document.getElementById("infoDialog");
  const title = document.getElementById("dialogTitle");
  const copy = document.getElementById("dialogCopy");

  document.getElementById("profileBtn").addEventListener("click", () => {
    if (!currentUser) {
      openAuthDialog();
      return;
    }
    document.getElementById("accountPopover")?.classList.toggle("is-open");
  });

  document.querySelectorAll("[data-menu-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.dataset.menuAction;
      if (action === "logout") {
        logoutUser();
      } else if (action === "profile" && currentUser && !currentUser.nickname) {
        openNicknameDialog();
      } else {
        title.textContent = btn.textContent.trim();
        copy.textContent = accountDialogCopy(action);
        dialog.showModal();
      }
      document.getElementById("accountPopover")?.classList.remove("is-open");
    });
  });

  document.getElementById("aboutBtn").addEventListener("click", () => {
    title.textContent = "About FIN-ONE";
    copy.textContent = "FIN-ONE powered by AxonLogs turns bank statements into chat-based analytics - with cleaned data, calculations, and transparent proof rows.";
    dialog.showModal();
  });
}

function accountDialogCopy(action) {
  const name = currentUser?.nickname || currentUser?.display_name || "FIN-ONE user";
  if (action === "profile") return `${name} is signed in as ${currentUser?.email || ""}.`;
  if (action === "upgrade") return "Plan upgrades can be connected here when billing is ready.";
  if (action === "settings") return "Settings are stored per user in the database and can be expanded from this menu.";
  return "Need help? Upload a statement, ask a question, or export cleaned data from Explorer.";
}

function logoutUser() {
  authToken = "";
  currentUser = null;
  savedStatements = [];
  activeStatementId = null;
  sessions = [newSession()];
  activeSessionId = sessions[0].id;
  localStorage.removeItem("finOneAuthToken");
  document.getElementById("accountPopover")?.classList.remove("is-open");
  document.getElementById("nicknameDialog")?.close();
  document.getElementById("infoDialog")?.close();
  updateAccountMenu();
  resetVisibleDatasetState();
  renderSessions();
  renderMessages();
  syncAuthMode("login");
  openAuthDialog();
}

function updateAccountMenu() {
  const avatar = document.getElementById("accountAvatar");
  const name = document.getElementById("accountName");
  const email = document.getElementById("accountEmail");
  if (!avatar || !name || !email) return;
  if (!currentUser) {
    avatar.textContent = "F";
    name.textContent = "Sign in";
    email.textContent = "Use FIN-ONE";
    return;
  }
  const label = currentUser.nickname || currentUser.display_name || currentUser.email.split("@")[0];
  avatar.textContent = label.slice(0, 1).toUpperCase();
  name.textContent = label;
  email.textContent = currentUser.email;
}

function openAuthDialog() {
  const dialog = document.getElementById("authDialog");
  syncAuthMode(authMode);
  if (dialog && !dialog.open) dialog.showModal();
}

function openNicknameDialog() {
  const dialog = document.getElementById("nicknameDialog");
  if (dialog && !dialog.open) dialog.showModal();
}

function handleAuthResult(payload) {
  authToken = payload.token;
  currentUser = payload.user;
  localStorage.setItem("finOneAuthToken", authToken);
  sessions = [newSession()];
  activeSessionId = sessions[0].id;
  resetVisibleDatasetState();
  updateAccountMenu();
  document.getElementById("authDialog")?.close();
  loadRemoteChatSessions({ keepNewChatActive: true });
  loadStatements();
  if (payload.needs_nickname_setup && !currentUser?.nickname) openNicknameDialog();
}

async function initAuth() {
  await loadAppConfig();
  updateAccountMenu();
  if (authToken) {
    try {
      const response = await fetch(`${API_BASE}/api/auth/me`, { headers: authHeaders() });
      const payload = await response.json();
      if (payload.authenticated) currentUser = payload.user;
    } catch (_error) {
      currentUser = null;
    }
    updateAccountMenu();
    if (currentUser) {
      await loadRemoteChatSessions({ keepNewChatActive: true });
      await loadStatements();
      await refreshBackendAnalytics();
    }
  }
  if (!currentUser) setTimeout(openAuthDialog, 250);
}

async function loadRemoteChatSessions(options = {}) {
  if (!authToken || !currentUser) return;
  const keepNewChatActive = options.keepNewChatActive !== false;
  try {
    const response = await fetch(`${API_BASE}/api/chats`, { headers: authHeaders() });
    if (!response.ok) return;
    const payload = await response.json();
    const remote = Array.isArray(payload.sessions) ? payload.sessions.map(normalizeSession) : [];
    const fresh = newSession();
    if (!remote.length) {
      sessions = [fresh];
      activeSessionId = fresh.id;
      saveStoredSessions();
      renderSessions();
      renderMessages();
      return;
    }
    sessions = remote
      .sort((a, b) => String(b.updated).localeCompare(String(a.updated)))
      .slice(0, 50);
    if (keepNewChatActive) {
      sessions = [fresh, ...sessions.filter((s) => cleanSessionTitle(s.title, s.messages) !== "New conversation" || s.messages.length)];
      activeSessionId = fresh.id;
    } else {
      activeSessionId = sessions[0]?.id || newSession().id;
    }
    sessions.forEach((session) => { session.showStatementReminder = false; });
    saveStoredSessions();
    renderSessions();
    renderMessages();
  } catch (_error) {
    // Local chat history remains available when server sync is unavailable.
  }
}

async function loadAppConfig() {
  try {
    const response = await fetch(`${API_BASE}/api/config`);
    const payload = await response.json();
    googleClientId = payload.google_client_id || "";
  } catch (_error) {
    googleClientId = "";
  }
}

function syncAuthMode(mode) {
  authMode = mode;
  document.querySelectorAll("[data-auth-mode]").forEach((button) => {
    button.classList.toggle("active", button.dataset.authMode === authMode);
  });
  const title = document.getElementById("authTitle");
  const copy = document.getElementById("authCopy");
  const password = document.getElementById("authPassword");
  const confirmLabel = document.getElementById("authConfirmPasswordLabel");
  const confirmPassword = document.getElementById("authConfirmPassword");
  const submit = document.querySelector("#authForm .auth-submit");
  if (title) title.textContent = authMode === "signup" ? "Sign up for FIN-ONE" : "Login to FIN-ONE";
  if (copy) copy.textContent = authMode === "signup"
    ? "Create an account first, then choose your nickname."
    : "Login to your saved FIN-ONE profile and statement workspace.";
  if (password) password.autocomplete = authMode === "signup" ? "new-password" : "current-password";
  if (confirmLabel) confirmLabel.classList.toggle("is-hidden", authMode !== "signup");
  if (confirmPassword) {
    confirmPassword.required = authMode === "signup";
    if (authMode !== "signup") confirmPassword.value = "";
  }
  if (submit) submit.textContent = authMode === "signup" ? "Create account" : "Continue";
  renderGoogleButton();
}

function renderGoogleButton() {
  const slot = document.getElementById("googleSlot");
  if (!slot) return;
  slot.innerHTML = `<button class="google-btn" id="googleLoginBtn" type="button"><span>G</span>${authMode === "signup" ? "Sign up" : "Continue"} with Google</button>`;
  if (!googleClientId || !window.google?.accounts?.id) {
    const button = document.getElementById("googleLoginBtn");
    button.addEventListener("click", () => {
      const status = document.getElementById("authStatus");
      status.textContent = "Add GOOGLE_CLIENT_ID in .env to enable real Google accounts.";
      status.className = "form-status error";
    });
    return;
  }
  slot.innerHTML = "";
  window.google.accounts.id.initialize({
    client_id: googleClientId,
    callback: handleGoogleCredential,
  });
  window.google.accounts.id.renderButton(slot, {
    theme: "outline",
    size: "large",
    width: Math.min(slot.clientWidth || 340, 360),
    text: authMode === "signup" ? "signup_with" : "signin_with",
  });
}

async function handleGoogleCredential(response) {
  const status = document.getElementById("authStatus");
  status.textContent = authMode === "signup" ? "Verifying Google signup..." : "Verifying Google login...";
  status.className = "form-status";
  try {
    const result = await fetch(`${API_BASE}/api/auth/google`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ credential: response.credential, mode: authMode }),
    });
    const payload = await result.json();
    if (!result.ok) throw new Error(payload.error || "Could not verify Google account.");
    handleAuthResult(payload);
  } catch (error) {
    status.textContent = error.message;
    status.className = "form-status error";
  }
}

function bindAuth() {
  const authForm = document.getElementById("authForm");
  const authStatus = document.getElementById("authStatus");
  window.addEventListener("load", () => renderGoogleButton());
  document.querySelectorAll("[data-auth-mode]").forEach((button) => {
    button.addEventListener("click", () => {
      authStatus.textContent = "";
      authStatus.className = "form-status";
      syncAuthMode(button.dataset.authMode);
    });
  });
  authForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    authStatus.textContent = authMode === "signup" ? "Creating account..." : "Checking account...";
    authStatus.className = "form-status";
    try {
      const passwordValue = document.getElementById("authPassword").value;
      const confirmPasswordValue = document.getElementById("authConfirmPassword")?.value || "";
      if (authMode === "signup" && passwordValue !== confirmPasswordValue) {
        throw new Error("Passwords do not match.");
      }
      const body = {
        email: document.getElementById("authEmail").value,
        password: passwordValue,
      };
      if (authMode === "signup") body.confirm_password = confirmPasswordValue;
      const response = await fetch(`${API_BASE}${authMode === "signup" ? "/api/auth/signup" : "/api/auth/email"}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || "Could not login.");
      handleAuthResult(payload);
    } catch (error) {
      authStatus.textContent = error.message;
      authStatus.className = "form-status error";
    }
  });

  bindNickname();
}

function bindNickname() {
  const form = document.getElementById("nicknameForm");
  const input = document.getElementById("nicknameInput");
  const status = document.getElementById("nicknameStatus");
  const submit = document.getElementById("nicknameSubmit");
  let timer = null;

  async function checkNickname() {
    const nickname = input.value.trim();
    submit.disabled = true;
    status.className = "form-status";
    if (nickname.length < 3) {
      status.textContent = "Use at least 3 characters.";
      return;
    }
    try {
      const response = await fetch(`${API_BASE}/api/users/nickname?nickname=${encodeURIComponent(nickname)}`, { headers: authHeaders() });
      const payload = await response.json();
      if (payload.available) {
        status.textContent = "Nickname is available.";
        status.className = "form-status ok";
        submit.disabled = false;
      } else {
        status.textContent = "That nickname is already taken.";
        status.className = "form-status error";
      }
    } catch (_error) {
      status.textContent = "Could not check nickname yet.";
      status.className = "form-status error";
    }
  }

  input?.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(checkNickname, 250);
  });

  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const response = await fetch(`${API_BASE}/api/users/nickname`, {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ nickname: input.value.trim() }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || "Could not save nickname.");
      currentUser = payload.user;
      updateAccountMenu();
      document.getElementById("nicknameDialog")?.close();
    } catch (error) {
      status.textContent = error.message;
      status.className = "form-status error";
    }
  });
}

/* ─── Dynamic background canvas ─────────────────────────────────────── */
function initSignalField() {
  const canvas = document.getElementById("signal-field");
  const ctx = canvas.getContext("2d");

  // Floating nodes
  const nodeCount = 48;
  const nodes = Array.from({ length: nodeCount }, () => ({
    x: Math.random(),
    y: Math.random(),
    vx: (Math.random() - 0.5) * 0.00018,
    vy: (Math.random() - 0.5) * 0.00018,
    r: Math.random() * 0.8 + 0.4,
    pulse: Math.random() * Math.PI * 2,
    pulseSpeed: Math.random() * 0.008 + 0.004,
  }));

  // Flowing lines
  const lineCount = 6;
  const lines = Array.from({ length: lineCount }, () => ({
    y: Math.random(),
    vy: (Math.random() - 0.5) * 0.0003,
    opacity: Math.random() * 0.4 + 0.1,
    width: Math.random() * 0.6 + 0.2,
  }));

  let W = 0, H = 0;

  function resize() {
    W = canvas.width = window.innerWidth * devicePixelRatio;
    H = canvas.height = window.innerHeight * devicePixelRatio;
    ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
  }
  resize();
  window.addEventListener("resize", resize);

  const CONNECT_DIST = 0.14; // fraction of screen width

  function draw() {
    const w = window.innerWidth;
    const h = window.innerHeight;

    ctx.clearRect(0, 0, w, h);

    // Update nodes
    nodes.forEach((n) => {
      n.x += n.vx;
      n.y += n.vy;
      n.pulse += n.pulseSpeed;
      if (n.x < 0 || n.x > 1) n.vx *= -1;
      if (n.y < 0 || n.y > 1) n.vy *= -1;
    });

    // Update flowing lines
    lines.forEach((l) => {
      l.y += l.vy;
      if (l.y < 0 || l.y > 1) l.vy *= -1;
    });

    // Draw connection lines between nearby nodes
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i], b = nodes[j];
        const dx = (a.x - b.x) * (w / h); // aspect-correct
        const dy = a.y - b.y;
        const dist = Math.sqrt(dx * dx + dy * dy);
        if (dist < CONNECT_DIST) {
          const alpha = (1 - dist / CONNECT_DIST) * 0.35;
          ctx.beginPath();
          ctx.moveTo(a.x * w, a.y * h);
          ctx.lineTo(b.x * w, b.y * h);
          ctx.strokeStyle = `rgba(212, 168, 83, ${alpha})`;
          ctx.lineWidth = 0.5;
          ctx.stroke();
        }
      }
    }

    // Draw horizontal flow lines
    lines.forEach((l) => {
      const y = l.y * h;
      const grad = ctx.createLinearGradient(0, y, w, y);
      grad.addColorStop(0, "transparent");
      grad.addColorStop(0.2, `rgba(196, 113, 74, ${l.opacity})`);
      grad.addColorStop(0.5, `rgba(212, 168, 83, ${l.opacity * 1.4})`);
      grad.addColorStop(0.8, `rgba(196, 113, 74, ${l.opacity})`);
      grad.addColorStop(1, "transparent");
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.strokeStyle = grad;
      ctx.lineWidth = l.width;
      ctx.stroke();
    });

    // Draw nodes
    nodes.forEach((n) => {
      const x = n.x * w, y = n.y * h;
      const pulse = (Math.sin(n.pulse) * 0.5 + 0.5);
      const brightness = 0.3 + pulse * 0.5;
      
      ctx.beginPath();
      ctx.arc(x, y, n.r * (1 + pulse * 0.5), 0, Math.PI * 2);
      ctx.fillStyle = `rgba(212, 168, 83, ${brightness})`;
      ctx.fill();
    });

    requestAnimationFrame(draw);
  }

  draw();
}

/* ─── Expose API adapter ─────────────────────────────────────────────── */
function exposeApiAdapter() {
  window.finOneApi = {
    processStatement: (file) => {
      const formData = new FormData();
      formData.append("file", file, file.name);
      return fetch(`${API_BASE}/api/statements`, { method: "POST", headers: authHeaders(), body: formData });
    },
    ask: (q) => fetch(`${API_BASE}/api/ask`, { method: "POST", headers: authHeaders({ "Content-Type": "application/json" }), body: JSON.stringify({ question: q }) }),
    transactions: () => fetch(`${API_BASE}/api/transactions`, { headers: authHeaders() }),
    analytics: () => fetch(`${API_BASE}/api/analytics`, { headers: authHeaders() }),
    statements: () => fetch(`${API_BASE}/api/statements`, { headers: authHeaders() }),
    reset: () => fetch(`${API_BASE}/api/reset`, { method: "POST", headers: authHeaders() }),
  };
}

async function resetBackendOnEntry() {
  resetVisibleDatasetState();
  await loadStatements();
  await refreshBackendAnalytics();
}

/* ─── Init ───────────────────────────────────────────────────────────── */
loadStoredSessions();
renderSessions();
renderMessages();
renderMetrics();
renderFlowChart();
renderBalanceTrend();
renderCategories();
renderCategoryClusters();
renderFraudDetection();
renderTransactions();
bindNavigation();
bindComposer();
bindChatScroll();
bindUpload();
bindStatements();
bindNewChat();
bindExplorer();
bindDialogs();
bindAuth();
initSignalField();
exposeApiAdapter();
updateProfileStatus();
resetBackendOnEntry();
initAuth();

// Footer year
const yearEl = document.getElementById("footerYear");
if (yearEl) yearEl.textContent = new Date().getFullYear();

if (window.location.hash === "#suggestions") {
  setTimeout(() => document.getElementById("queryInput")?.focus(), 100);
}
