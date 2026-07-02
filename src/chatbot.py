import os
import re
import time
import traceback
from functools import lru_cache
from typing import Any, TypedDict

import pandas as pd
from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate
from langchain_openrouter import ChatOpenRouter
from langgraph.graph import END, StateGraph

from src.charts import normalize_transactions
from src.vector_store import get_all_transaction_records, search_transactions

load_dotenv()

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
CHATBOT_LOG = os.path.join(LOG_DIR, "chatbot.log")


def _log(message: str):
    try:
        print(message)
    except Exception:
        pass
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(CHATBOT_LOG, "a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except Exception:
        pass

FREE_MODELS = [
    "openrouter/auto",
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemini-2.0-flash-exp:free",
    "qwen/qwen3-8b:free",
    "openai/gpt-oss-120b:free",
    "nvidia/llama-3.1-nemotron-ultra-253b-v1:free",
    "mistralai/mistral-7b-instruct:free",
]


PROMPT_TEMPLATE = """
You are FIN-ONE's financial analyst, accountant, and business advisor.
Use ONLY the computed facts and transactions below for numeric claims.
Do not invent missing transactions, dates, merchants, categories, returns, or totals.
If computed facts are available, trust them over your own arithmetic.
If the facts are not enough, say what is missing instead of guessing.
Do not include a Proof section or repeat the transaction table. The app shows supporting rows separately in View Reference.

QUESTION-SPECIFIC INSTRUCTIONS:
{answer_style}

For savings, investment, budgeting, business, or advisory questions:
- Give a practical analyst-style recommendation, not just a list of transactions.
- Structure the response as: Snapshot, Diagnosis, Action plan, Risks/assumptions, Next data needed.
- Mention that investment suggestions are educational and should be checked against risk tolerance and local regulations.
- Do not recommend specific stocks, funds, crypto, or insurance products unless the user provides goals, risk profile, timeline, and location.
- Prefer concrete habits, ratios, emergency fund targets, cash-flow controls, debt/EMI checks, and category cuts grounded in the facts.

COMPUTED FACTS:
{facts}

RELEVANT TRANSACTIONS:
{context}

USER QUESTION: {question}

Answer clearly and concisely. Prefer this pattern when relevant:
Answer
Calculation
Insight
Next step
"""

QUERY_ROUTING_INSTRUCTION = """
Do not force every query through bank statement RAG.
Classify the user query first.
If the query is about general finance, investments, SIP, mutual funds, budgeting, loans, insurance, or personal finance education, answer directly using the LLM.
If the query asks about my spending, my statement, my transactions, my savings, my income, or similar personal data, use bank statement analysis.
If the query asks for financial advice and user transaction data exists, combine calculated financial metrics with general finance guidance.
"""

GENERAL_FINANCE_PROMPT = """
You are FinOne, a smart personal finance assistant for users in India.
This is a GENERAL FINANCE EDUCATION question. Answer it directly from reliable general financial knowledge.
Do not use, request, cite, or make claims about the user's bank statement or transactions in this answer.

You cover personal finance, budgeting, savings, investments, SIPs, mutual funds, debt funds, emergency funds,
fixed deposits, PPF, NPS, stocks, bonds, loans, EMI, credit cards, insurance, tax basics, risk, and wealth planning.

Rules:
- Explain in simple, beginner-friendly language and use Indian context and INR examples when useful.
- Give a useful answer even when no bank statement exists.
- Never promise or guarantee returns.
- Distinguish market-linked products from guaranteed or government-backed products.
- For debt mutual funds, call CDs certificates of deposit, not bank fixed deposits; explain that debt funds are market-linked and are not FDs.
- For mutual funds, explain that investor returns are reflected through NAV changes or distributions; do not describe interest as guaranteed or automatically paid to investors.
- For investment questions, mention risk, goals, time horizon, liquidity, and that the guidance is educational.
- Do not invent current rates, returns, tax limits, laws, or product rankings. If those are requested, say they should be verified from a current official source.
- Do not turn a general educational question into personalized advice.

Use this structure when suitable:
**Simple answer**
**How it works**
**Who it may suit**
**Risks**
**Next steps**

USER QUESTION: {question}
"""

PERSONALIZED_FINANCE_PROMPT = """
You are FinOne, a smart personal finance assistant for users in India.
This is a PERSONALIZED FINANCE ADVICE question.
Combine the calculated bank-statement metrics below with sound general finance education.

Rules:
- Use only the calculated facts below for claims about the user's income, spending, savings, balance, or transactions.
- Do not invent salary stability, debt, dependants, goals, age, risk appetite, or future returns.
- If no statement facts are available, still answer generally and explain that uploading a statement enables personalization.
- Recommendations must be practical and proportional to observed surplus. Prioritize essential expenses and a 3-6 month emergency fund before market-linked investing.
- Mention SIP only as a method of investing regularly, not as a product or guarantee.
- Never guarantee returns or recommend a specific stock, fund, insurer, or loan without goals, horizon, risk profile, and current-product verification.
- Use simple language, Indian context, and clearly label the guidance as educational.

Use this structure:
**Simple answer**
**Personalized insight**
**Suggested next steps**
**Risk and assumptions**

CALCULATED STATEMENT FACTS:
{facts}

USER QUESTION: {question}
"""


DEBIT_TERMS = {
    "spend", "spending", "spent", "expense", "expenses", "debit", "paid",
    "withdraw", "withdrawal", "withdrawals", "withdrew", "withdrawn",
}
CREDIT_TERMS = {
    "income", "salary", "credit", "deposit", "deposits", "deposited",
    "deposite", "received", "receive", "earning", "earnings",
}
STOP_TERMS = {
    "how", "much", "did", "i", "my", "the", "a", "an", "in", "on", "for",
    "to", "from", "of", "and", "or", "total", "show", "give", "me", "what",
    "was", "were", "is", "are", "month", "monthly", "summary", "spend",
    "spends", "spending", "spent", "expense", "expenses", "income", "credit", "debit",
    "top", "biggest", "highest", "largest", "last", "this", "year", "receive",
    "received", "withdraw", "withdrawal", "withdrawals", "withdrawn",
    "deposit", "deposits", "deposite", "deposited", "column", "columns",
    "transaction", "transactions", "details", "list", "find", "search",
    "all", "every", "proof", "evidence", "many", "made", "with", "about",
    "tell", "please", "can", "you", "analysis", "quarter", "quarterly",
    "quater", "quaterly", "which", "more", "most", "should", "each",
    "category", "categories", "invest", "investment", "investments",
    "that", "would", "could", "want", "need", "statement", "bank",
    "account", "money", "balance", "closing", "opening", "ending",
}

SEMANTIC_SYNONYMS = {
    "food": {"food", "dining", "restaurant", "cafe", "zomato", "swiggy", "hotel", "chai"},
    "dining": {"food", "dining", "restaurant", "cafe", "zomato", "swiggy", "hotel", "chai"},
    "transport": {"transport", "uber", "ola", "rapido", "metro", "fuel", "petrol", "atl"},
    "travel": {"transport", "uber", "ola", "rapido", "metro", "fuel", "petrol", "atl"},
    "recharge": {"recharge", "jio", "myjio", "airtel", "vi", "mobile", "bill"},
    "jio": {"jio", "myjio"},
    "myjio": {"jio", "myjio"},
    "mobile": {"recharge", "jio", "myjio", "airtel", "vi", "mobile", "bill"},
    "utility": {"utility", "utilities", "bill", "electricity", "water", "gas", "recharge", "mobile"},
    "utilities": {"utility", "utilities", "bill", "electricity", "water", "gas", "recharge", "mobile"},
    "shopping": {"shopping", "amazon", "flipkart", "myntra", "store", "shop"},
    "health": {"health", "medical", "medicine", "pharmacy", "hospital", "clinic"},
    "education": {"education", "school", "college", "course", "fee", "itvedant"},
    "loan": {"loan", "emi", "nach", "mandate", "bajaj", "finance"},
    "emi": {"loan", "emi", "nach", "mandate", "bajaj", "finance"},
    "salary": {"salary", "payroll", "wages", "income"},
    "cash": {"cash", "atm", "atl"},
    "atm": {"cash", "atm", "atl"},
}

ADVISORY_TERMS = {
    "improve", "advice", "advise", "advisor", "suggest", "recommend", "plan",
    "budget", "budgeting", "save", "saving", "savings", "invest", "investment",
    "investments", "portfolio", "wealth", "goal", "goals", "emergency", "fund",
    "accountant", "analyst", "business", "advisor", "profit", "financial",
}

OVERVIEW_TERMS = {
    "summary", "summarize", "summarise", "overview", "review", "analyze",
    "analyse", "analysis", "explain", "understand", "health", "insights",
}

GREETING_TERMS = {"hi", "hii", "hello", "hey", "yo", "thanks", "thank", "ok", "okay"}

GENERAL_FINANCE_TOPICS = {
    "finance", "financial", "budget", "budgeting", "saving", "savings",
    "investment", "investing", "sip", "mutual", "fund", "funds", "stock",
    "stocks", "market", "equity", "equities", "bond", "bonds", "debt",
    "portfolio", "diversification", "return", "returns", "risk", "wealth",
    "emergency", "fd", "deposit", "ppf", "nps", "insurance", "loan", "loans",
    "emi", "credit", "card", "tax", "taxation", "inflation", "compounding",
    "retirement", "pension", "gold", "etf", "liquidity",
}

PERSONAL_DATA_PHRASES = (
    "my statement", "my bank statement", "my transactions", "my transaction",
    "my spending", "my expenses", "my expense", "my income", "my salary",
    "my savings", "my deposits", "my withdrawals", "my balance", "my cash flow",
    "my investments", "my loans", "my emi", "my subscriptions",
    "from my statement", "in my statement", "according to my statement",
    "based on my statement", "as per my statement", "where is my money going",
    "did i spend", "have i spent", "am i spending", "do i spend",
    "in this statement", "from this statement", "the statement",
    "my closing balance", "my opening balance", "closing balance",
    "opening balance", "account holder", "holder name", "did i receive",
    "money did i receive", "have i received",
)

PERSONAL_ADVICE_PHRASES = (
    "how much should i invest", "how much can i invest", "can i afford",
    "can i start a sip", "should i start a sip", "should i invest",
    "am i ready to invest", "recommend for me", "suggest for me",
    "what should i do with my", "based on my savings", "as per my savings",
    "make me a budget", "budget for me", "help me budget",
)

GENERAL_EDUCATION_PREFIXES = (
    "what is ", "what are ", "tell me about ", "explain ", "how does ",
    "how do ", "difference between ", "compare ", "basics of ",
)

GENERAL_QUERY_INTENTS = {
    "general_finance_query", "investment_education", "budgeting_help",
}

STATEMENT_QUERY_INTENTS = {
    "bank_statement_query", "transaction_search", "risk_or_fraud_detection",
}


def get_llm(model: str):
    return ChatOpenRouter(
        model=model,
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY"),
        temperature=0.0,
        max_tokens=800,
    )


class FinanceAgentState(TypedDict, total=False):
    question: str
    transaction_data: Any
    facts: str
    evidence_transactions: list[str]
    direct_answer: str | None
    relevant_transactions: list[str]
    answer: str
    model_used: str
    transactions: list[str]


def _money(value: float) -> str:
    return f"₹{abs(float(value)):,.2f}"


def _signed_money(value: float) -> str:
    value = float(value)
    return f"{'+' if value >= 0 else '-'}{_money(value)}"


def _question_terms(question: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", question.lower())


def classify_finance_query(question: str) -> str:
    """Route before retrieval so educational questions never receive statement RAG."""
    q = " ".join(str(question or "").lower().split())
    terms = set(_question_terms(q))
    has_finance_topic = bool(terms & GENERAL_FINANCE_TOPICS)

    if any(term in q for term in ["fraud", "fraudulent", "suspicious", "unusual transaction", "anomaly"]):
        return "risk_or_fraud_detection"

    if any(phrase in q for phrase in PERSONAL_ADVICE_PHRASES):
        return "personalized_finance_advice"

    asks_for_advice = any(term in terms for term in [
        "advice", "advise", "recommend", "suggest", "plan", "afford", "ready",
    ]) or q.startswith(("should i ", "can i ", "how much should i "))
    if asks_for_advice and has_finance_topic:
        return "personalized_finance_advice"

    has_personal_data_reference = any(phrase in q for phrase in PERSONAL_DATA_PHRASES)
    transaction_search = (
        q.startswith(("show my ", "find my ", "list my "))
        or any(phrase in q for phrase in [
            "subscriptions am i", "payments did i", "transactions with",
            "paid to", "received from", "merchant in my", "category did i",
        ])
    )
    if transaction_search:
        return "transaction_search"
    if has_personal_data_reference:
        return "bank_statement_query"

    if any(topic in q for topic in ["budget", "save money", "saving money", "emergency fund"]):
        return "budgeting_help"
    if has_finance_topic and (
        q.startswith(GENERAL_EDUCATION_PREFIXES)
        or bool(terms & {
            "sip", "mutual", "fund", "funds", "stock", "stocks", "equity",
            "bond", "bonds", "debt", "ppf", "nps", "fd", "insurance",
        })
    ):
        return "investment_education"
    if has_finance_topic:
        return "general_finance_query"

    # FIN-ONE is finance-scoped, but an unknown non-personal query still belongs
    # with the LLM rather than arbitrary transaction retrieval.
    return "general_finance_query"


def _question_flags(question: str) -> dict:
    q = question.lower()
    terms = set(_question_terms(question))
    return {
        "account_holder": (
            ("account" in terms and ("holder" in terms or "name" in terms))
            or "account holder" in q
            or "holder name" in q
        ),
        "advisory": bool(terms & ADVISORY_TERMS) or any(phrase in q for phrase in [
            "what should i do", "how can i improve", "improve my savings",
            "improve savings", "improve investments", "financial advice",
            "business advice", "as an accountant", "as a data analyst",
        ]),
        "overview": bool(terms & OVERVIEW_TERMS) or any(phrase in q for phrase in [
            "tell me about my statement", "talk to me about my statement",
            "how am i doing", "what do you see", "read my statement",
            "explain my bank statement", "analyse my bank statement",
            "analyze my bank statement",
        ]),
        "end_balance": "balance" in q and any(t in terms for t in ["end", "ending", "last", "closing"]),
        "monthly": "month" in q or "monthly" in q,
        "quarterly": (
            "quarter" in q
            or "quarterly" in q
            or "quater" in q
            or "quaterly" in q
            or "q1" in terms
            or "q2" in terms
            or "q3" in terms
            or "q4" in terms
        ),
        "category": "category" in q or "breakdown" in q or "where" in q,
        "top": "top" in q or "biggest" in q or "highest" in q or "largest" in q,
        "average": "average" in q or "avg" in terms or "mean" in terms,
        "count": "count" in q or "number" in q or "how many" in q,
        "balance": "balance" in q,
        "net": "net" in q or "cashflow" in q or "cash flow" in q or "save" in q or "savings" in q,
        "merchant": any(t in terms for t in ["merchant", "payee", "upi"]) or (
            "person" in terms and "account" not in terms
        ),
        "expanded_proof": any(t in terms for t in ["all", "every", "list", "show", "proof", "evidence", "transactions"]),
        "withdrawal": bool(terms & DEBIT_TERMS),
        "deposit": bool(terms & CREDIT_TERMS),
        "greeting": bool(terms) and terms <= GREETING_TERMS,
    }


def _amount_targets(question: str) -> list[float]:
    values = []
    for match in re.finditer(r"(?:rs\.?|inr|₹)?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(k|thousand|lakh|lac)?", question.lower()):
        number = float(match.group(1).replace(",", ""))
        scale = match.group(2) or ""
        if scale == "k" or scale == "thousand":
            number *= 1_000
        elif scale in {"lakh", "lac"}:
            number *= 100_000
        if number >= 1:
            values.append(number)
    return values


def _is_balance_proximity_question(question: str) -> bool:
    q = question.lower()
    flags = _question_flags(question)
    if not flags["balance"] or not _amount_targets(question):
        return False
    return any(term in q for term in ["close", "near", "nearest", "around", "approximately", "approx", "about"])


def _is_advisory_question(question: str) -> bool:
    return bool(_question_flags(question).get("advisory"))


def _contextualize_question(question: str, previous_question: str | None = None) -> str:
    question = str(question or "").strip()
    previous_question = str(previous_question or "").strip()
    if not question or not previous_question:
        return question
    terms = _question_terms(question)
    q = question.lower()
    previous_flags = _question_flags(previous_question)
    current_flags = _question_flags(question)
    if previous_flags["category"] and current_flags["deposit"]:
        return "in which category did I receive more deposits"
    if previous_flags["category"] and current_flags["withdrawal"]:
        return "in which category did I spend more"
    if previous_flags["monthly"] and current_flags["deposit"]:
        return "show monthly deposits"
    if previous_flags["monthly"] and current_flags["withdrawal"]:
        return "show monthly spends or withdrawals"
    if previous_flags["quarterly"] and current_flags["deposit"]:
        return "show quarterly deposits"
    if previous_flags["quarterly"] and current_flags["withdrawal"]:
        return "show quarterly spends or withdrawals"
    followup_markers = {
        "it", "that", "this", "there", "them", "those", "same", "also",
        "and", "what", "about", "compare", "then",
    }
    is_short_followup = len(terms) <= 7 and (
        bool(set(terms) & followup_markers)
        or q.startswith(("what about", "and ", "also ", "then ", "compare it", "same for"))
    )
    if not is_short_followup:
        return question
    return f"{previous_question}. Follow-up question: {question}"


def _answer_style(question: str) -> str:
    flags = _question_flags(question)
    if flags["account_holder"]:
        return (
            "This is an account-holder or statement-header question. "
            "Answer only if the computed facts contain the holder name. "
            "If the holder name is missing from computed facts, clearly say it was not captured from the statement header and do not infer it from UPI payee names."
        )
    if _is_balance_proximity_question(question):
        return (
            "This is a balance-nearest-value question. Use the balance proximity rows from computed facts. "
            "Report the closest date, balance, difference, and the transaction on that row."
        )
    if flags["quarterly"]:
        return (
            "This is a quarterly analytics question. Summarize each quarter using withdrawals as spends, deposits as inflow, and net as deposits minus withdrawals. "
            "Call out the highest-spend quarter and any unusual quarter-to-quarter movement."
        )
    if flags["monthly"]:
        return (
            "This is a monthly analytics question. Compare monthly withdrawals, deposits, net flow, and transaction counts. "
            "Highlight the highest and lowest month when the facts support it."
        )
    if flags["count"] or flags["merchant"]:
        return (
            "This is an exact matching/counting question. Use only the matched rows in computed facts. "
            "Do not add similar-looking people or merchants unless the facts explicitly say the match is partial."
        )
    if flags["advisory"]:
        return (
            "This is an advisory question. Give practical financial guidance grounded in the computed facts, but avoid regulated product recommendations. "
            "Mention assumptions and what extra user data is needed for personalized advice."
        )
    return (
        "This is a transaction analytics question. Start with the direct answer, then show the calculation and one short insight. "
        "Keep the response compact and avoid generic finance explanations."
    )


def _semantic_keyword_groups(question: str) -> list[set[str]]:
    terms = [
        t for t in _question_terms(question)
        if len(t) > 2 and t not in STOP_TERMS and not re.fullmatch(r"20\d{2}", t) and not t.isdigit()
    ]
    if _is_balance_proximity_question(question):
        terms = [t for t in terms if t not in {"close", "near", "nearest", "around", "approximately", "approx", "about", "balance", "bank"}]
    if len(terms) > 1:
        terms = [t for t in terms if t not in {"upi", "neft", "imps", "atl", "mb"}]
    if any(t in terms for t in {"jio", "myjio"}):
        terms = [t for t in terms if t not in {"recharge", "mobile", "utility", "utilities", "bill"}]

    groups = []
    for term in terms:
        group = {term}
        group.update(SEMANTIC_SYNONYMS.get(term, set()))
        groups.append(group)
    return groups


def _apply_semantic_query(df: pd.DataFrame, question: str) -> pd.DataFrame:
    groups = _semantic_keyword_groups(question)
    if not groups or df.empty:
        return df

    text_cols = [c for c in ["clean_description", "category", "txn_type"] if c in df.columns]
    if not text_cols:
        return df

    haystack = df[text_cols].fillna("").astype(str).apply(
        lambda row: " ".join(row.values).lower(),
        axis=1,
    )

    def term_matches(text: str, term: str) -> bool:
        tokens = re.findall(r"[a-z0-9]+", text)
        return any(token == term or token.startswith(term) for token in tokens)

    def score_text(text: str) -> int:
        score = 0
        for group in groups:
            if any(term_matches(text, term) for term in group):
                score += 1
        return score

    scores = haystack.apply(score_text)
    required = len(groups)
    matched = df[scores >= required].copy()
    q = question.lower()
    is_person_lookup = any(phrase in q for phrase in [" with ", " payee", " person", " merchant", " name"])
    if matched.empty and required > 1 and not is_person_lookup:
        matched = df[scores > 0].copy()
    if matched.empty and is_person_lookup and required > 1:
        matched = df[scores >= 1].copy()
    if matched.empty:
        return df.iloc[0:0].copy()

    matched["_query_score"] = scores.loc[matched.index]
    return matched.sort_values(["_query_score", "clean_date"], ascending=[False, True])


def _ensure_analytics_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in ["unified_amount", "clean_debit", "clean_credit", "clean_balance"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if "clean_debit" not in df.columns:
        df["clean_debit"] = df["unified_amount"].clip(upper=0).abs()
    if "clean_credit" not in df.columns:
        df["clean_credit"] = df["unified_amount"].clip(lower=0)
    df["clean_debit"] = df["clean_debit"].fillna(0.0)
    df["clean_credit"] = df["clean_credit"].fillna(0.0)
    if df["clean_debit"].gt(0).any() or df["clean_credit"].gt(0).any():
        df["unified_amount"] = df["clean_credit"] - df["clean_debit"]
    else:
        df["unified_amount"] = pd.to_numeric(df.get("unified_amount", 0), errors="coerce").fillna(0.0)
    return df


def _filter_by_question(df: pd.DataFrame, question: str) -> pd.DataFrame:
    terms = _question_terms(question)
    flags = _question_flags(question)
    filtered = df.copy()

    if flags["overview"]:
        return filtered

    if flags["withdrawal"] and not flags["deposit"]:
        filtered = filtered[filtered["clean_debit"] > 0]
    elif flags["deposit"] and not flags["withdrawal"]:
        filtered = filtered[filtered["clean_credit"] > 0]

    if "clean_date" in filtered.columns and filtered["clean_date"].notna().any():
        month_lookup = {
            "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
            "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7,
            "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
            "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11,
            "dec": 12, "december": 12,
        }
        months = {month_lookup[t] for t in terms if t in month_lookup}
        years = {int(t) for t in terms if re.fullmatch(r"20\d{2}", t)}
        if months:
            filtered = filtered[filtered["clean_date"].dt.month.isin(months)]
        if years:
            filtered = filtered[filtered["clean_date"].dt.year.isin(years)]
        latest_date = df["clean_date"].dropna().max()
        q = question.lower()
        if pd.notna(latest_date) and any(phrase in q for phrase in ["this month", "current month", "latest month"]):
            latest_period = latest_date.to_period("M")
            filtered = filtered[filtered["clean_date"].dt.to_period("M") == latest_period]
        elif pd.notna(latest_date) and "last month" in q and not re.search(r"last\s+\d+\s+months", q):
            previous_period = latest_date.to_period("M") - 1
            filtered = filtered[filtered["clean_date"].dt.to_period("M") == previous_period]

    if flags["advisory"] or flags["category"] or flags["monthly"] or flags["quarterly"]:
        groups = _semantic_keyword_groups(question)
        if not groups:
            return filtered
        broad_advisory = flags["advisory"] and not (
            flags["category"]
            or flags["monthly"]
            or flags["quarterly"]
            or flags["merchant"]
            or flags["withdrawal"]
            or flags["deposit"]
        )
        if broad_advisory:
            return filtered

    return _apply_semantic_query(filtered, question)


def _top_transactions(df: pd.DataFrame, limit: int = 8, sort_by_amount: bool = True) -> list[str]:
    if df.empty:
        return []

    rows = df.copy()
    if "_query_score" in rows.columns:
        rows = rows.drop(columns=["_query_score"])
    rows["sort_amount"] = rows["unified_amount"].abs()
    if sort_by_amount:
        rows = rows.sort_values("sort_amount", ascending=False).head(limit)
    elif "clean_date" in rows.columns:
        rows = rows.sort_values("clean_date").head(limit)
    else:
        rows = rows.head(limit)
    output = []
    for _, row in rows.iterrows():
        date_value = row.get("clean_date")
        date = date_value.strftime("%d %b %Y") if pd.notna(date_value) and hasattr(date_value, "strftime") else "Unknown date"
        desc = row.get("clean_description", "Unknown")
        amount = row.get("unified_amount", 0.0)
        txn_type = "Credit" if amount > 0 else ("Debit" if amount < 0 else "Zero")
        category = row.get("category", "Other")
        output.append(f"{date} | {desc} | {_money(amount)} ({txn_type}) | {category}")
    return output


def _balance_proximity_facts(question: str, df: pd.DataFrame) -> tuple[str, list[str]] | None:
    if not _is_balance_proximity_question(question) or "clean_balance" not in df.columns:
        return None
    targets = _amount_targets(question)
    if not targets:
        return None
    target = targets[0]
    rows = df.copy()
    rows["clean_balance"] = pd.to_numeric(rows["clean_balance"], errors="coerce")
    rows = rows[rows["clean_balance"].notna()].copy()
    if rows.empty:
        return None
    rows["_balance_diff"] = (rows["clean_balance"] - target).abs()
    rows = rows.sort_values(["_balance_diff", "clean_date"], ascending=[True, True]).head(10)
    closest = rows.iloc[0]
    date_value = closest.get("clean_date")
    date = date_value.strftime("%d %b %Y") if pd.notna(date_value) and hasattr(date_value, "strftime") else "Unknown date"
    balance = float(closest["clean_balance"])
    facts = [
        f"Closest observed balance to {_money(target)}: {_money(balance)} on {date}",
        f"Difference from target: {_money(abs(balance - target))}",
        f"Rows compared: {len(df)} transactions with balance values",
        "Nearest balance rows:",
    ]
    evidence = []
    for _, row in rows.iterrows():
        date_value = row.get("clean_date")
        row_date = date_value.strftime("%d %b %Y") if pd.notna(date_value) and hasattr(date_value, "strftime") else "Unknown date"
        desc = row.get("clean_description", "Unknown")
        amount = row.get("unified_amount", 0.0)
        txn_type = "Credit" if amount > 0 else ("Debit" if amount < 0 else "Zero")
        facts.append(
            f"- {row_date}: balance {_money(row['clean_balance'])}, "
            f"difference {_money(row['_balance_diff'])}, transaction {_money(amount)} ({txn_type})"
        )
        evidence.append(
            f"{row_date} | {desc} | Balance {_money(row['clean_balance'])}; diff {_money(row['_balance_diff'])} | {row.get('category', 'Other')}"
        )
    return "\n".join(facts), evidence


def _compute_facts(question: str, transaction_data=None) -> tuple[str, list[str]]:
    data = transaction_data if transaction_data is not None else get_all_transaction_records()
    df = _ensure_analytics_columns(normalize_transactions(data))
    if df.empty:
        return "", []

    flags = _question_flags(question)
    if flags["account_holder"]:
        possible_cols = [
            "account_holder", "account_holder_name", "holder_name", "customer_name",
            "name", "Account Holder", "Account Holder Name", "Customer Name",
        ]
        found = []
        for col in possible_cols:
            if col in df.columns:
                values = (
                    df[col]
                    .dropna()
                    .astype(str)
                    .map(str.strip)
                )
                values = values[values.ne("")]
                found.extend(values.unique().tolist())
        if found:
            unique = list(dict.fromkeys(found))
            return (
                "Account holder name found in the uploaded statement metadata: "
                + ", ".join(unique[:3]),
                [],
            )
        return (
            "Account holder name is not available in the cleaned transaction table. "
            "The current extractor has transaction rows, dates, descriptions, debit, credit, and balance fields, "
            "but it did not capture the statement header/customer metadata. To answer this correctly, "
            "the PDF header extraction must store account-holder fields during preprocessing.",
            [],
        )

    balance_proximity = _balance_proximity_facts(question, df)
    if balance_proximity:
        return balance_proximity

    filtered = _filter_by_question(df, question)
    if filtered.empty:
        return (
            "Matched transactions: 0\n"
            "No transactions matched the requested name, merchant, date, or filter terms exactly enough to calculate a reliable answer.",
            [],
        )

    limit_match = re.search(r"\btop\s+(\d{1,2})\b", question.lower())
    top_limit = min(max(int(limit_match.group(1)), 1), 25) if limit_match else 10

    withdrawal_total = filtered["clean_debit"].sum()
    deposit_total = filtered["clean_credit"].sum()
    withdrawal_count = int(filtered["clean_debit"].gt(0).sum())
    deposit_count = int(filtered["clean_credit"].gt(0).sum())
    signed_spend = filtered.loc[filtered["unified_amount"] < 0, "unified_amount"].abs().sum()
    signed_income = filtered.loc[filtered["unified_amount"] > 0, "unified_amount"].sum()
    net_total = deposit_total - withdrawal_total

    facts = [
        f"Matched transactions: {len(filtered)}",
        f"Withdrawal (Dr.) column total: {_money(withdrawal_total)} across {withdrawal_count} entries",
        f"Deposit (Cr.) column total: {_money(deposit_total)} across {deposit_count} entries",
        f"Signed debit/spending total: {_money(signed_spend)}",
        f"Signed credit/income total: {_money(signed_income)}",
        f"Net flow (deposits - withdrawals): {_signed_money(net_total)}",
    ]
    groups = _semantic_keyword_groups(question)
    if groups and "_query_score" in filtered.columns and int(filtered["_query_score"].max()) < len(groups):
        matched_terms = []
        text_cols = [c for c in ["clean_description", "category", "txn_type"] if c in filtered.columns]
        haystack = " ".join(
            filtered[text_cols].fillna("").astype(str).apply(lambda row: " ".join(row.values).lower(), axis=1).tolist()
        )
        for group in groups:
            term = sorted(group, key=len)[0]
            if any(re.search(rf"\b{re.escape(candidate)}", haystack) for candidate in group):
                matched_terms.append(term)
        if matched_terms:
            facts.insert(
                1,
                "Exact full-name/phrase match was not found; showing partial matches for: "
                + ", ".join(dict.fromkeys(matched_terms))
            )

    full_withdrawal_total = df["clean_debit"].sum()
    full_deposit_total = df["clean_credit"].sum()
    full_net_total = full_deposit_total - full_withdrawal_total
    full_dates = df["clean_date"].dropna()

    if flags["advisory"] or flags["overview"]:
        facts.append("")
        facts.append("Statement snapshot using the full uploaded statement:")
        facts.append(f"- Total income/deposits: {_money(full_deposit_total)}")
        facts.append(f"- Total expenses/withdrawals: {_money(full_withdrawal_total)}")
        facts.append(f"- Statement-level net cash flow: {_signed_money(full_net_total)}")
        if full_deposit_total > 0:
            savings_rate = (full_net_total / full_deposit_total) * 100
            facts.append(f"- Approximate savings rate: {savings_rate:.1f}% of deposits")
        if not full_dates.empty:
            month_count = max(1, len(full_dates.dt.to_period("M").unique()))
            avg_monthly_net = full_net_total / month_count
            facts.append(f"- Months covered: {month_count}")
            facts.append(f"- Average monthly deposits: {_money(full_deposit_total / month_count)}")
            facts.append(f"- Average monthly withdrawals: {_money(full_withdrawal_total / month_count)}")
            facts.append(f"- Average monthly net flow: {_signed_money(avg_monthly_net)}")
            if any(term in question.lower() for term in ["invest", "investment", "investments"]):
                if avg_monthly_net <= 0:
                    facts.append(
                        "- Suggested monthly investment from this statement: ₹0 for now, because average monthly net flow is not positive. "
                        "First create a consistent surplus by reducing withdrawals or increasing stable income."
                    )
                else:
                    conservative = avg_monthly_net * 0.30
                    moderate = avg_monthly_net * 0.50
                    facts.append(
                        f"- Suggested monthly investment range from observed surplus: {_money(conservative)} to {_money(moderate)} "
                        "after keeping emergency cash and required bills aside."
                    )
        balances = pd.to_numeric(df.get("clean_balance"), errors="coerce").dropna()
        if not balances.empty:
            facts.append(f"- Lowest observed balance: {_money(balances.min())}")
            facts.append(f"- Highest observed balance: {_money(balances.max())}")
            facts.append(f"- Latest observed balance: {_money(balances.iloc[-1])}")

        debit_rows = df[df["clean_debit"] > 0].copy()
        if not debit_rows.empty:
            category_spend = (
                debit_rows.groupby("category")["clean_debit"]
                .sum()
                .sort_values(ascending=False)
                .head(6)
            )
            facts.append("- Largest spending categories:")
            for category, amount in category_spend.items():
                share = (amount / full_withdrawal_total * 100) if full_withdrawal_total else 0
                facts.append(f"  - {category}: {_money(amount)} ({share:.1f}% of withdrawals)")

            desc_spend = (
                debit_rows.groupby("clean_description")["clean_debit"]
                .agg(["sum", "count"])
                .sort_values("sum", ascending=False)
                .head(6)
            )
            facts.append("- Largest recurring/merchant-style debit descriptions:")
            for desc, row in desc_spend.iterrows():
                facts.append(f"  - {desc}: {_money(row['sum'])} across {int(row['count'])} entries")

    valid_dates = filtered["clean_date"].dropna()
    if not valid_dates.empty:
        facts.append(f"Date range: {valid_dates.min().date()} to {valid_dates.max().date()}")

    if flags["count"]:
        facts.append(f"Transaction count: {len(filtered)}")
        facts.append(f"Withdrawal count: {withdrawal_count}")
        facts.append(f"Deposit count: {deposit_count}")

    if flags["average"]:
        if withdrawal_count:
            facts.append(f"Average withdrawal: {_money(withdrawal_total / withdrawal_count)}")
        if deposit_count:
            facts.append(f"Average deposit: {_money(deposit_total / deposit_count)}")

    if flags["balance"] and "clean_balance" in filtered.columns:
        balances = pd.to_numeric(filtered["clean_balance"], errors="coerce").dropna()
        dated = filtered[filtered["clean_date"].notna()].sort_values("clean_date")
        dated_balances = pd.to_numeric(dated.get("clean_balance"), errors="coerce").dropna()
        if flags["end_balance"] and not dated.empty:
            last_row = dated[pd.to_numeric(dated["clean_balance"], errors="coerce").notna()].tail(1)
            if not last_row.empty:
                balance = float(last_row.iloc[0]["clean_balance"])
                date = last_row.iloc[0]["clean_date"].date()
                facts.insert(0, f"Bank balance at the end of the selected period: {_money(balance)} on {date}")
        if not balances.empty:
            facts.append(f"Minimum balance: {_money(balances.min())}")
            facts.append(f"Maximum balance: {_money(balances.max())}")
        if not dated_balances.empty:
            facts.append(f"First available balance: {_money(dated_balances.iloc[0])}")
            facts.append(f"Last available balance: {_money(dated_balances.iloc[-1])}")

    if flags["monthly"] or flags["advisory"] or flags["overview"]:
        monthly = (
            filtered[filtered["month_period"] != "Unknown"]
            .groupby("month_period", as_index=False)[["clean_debit", "clean_credit"]]
            .sum()
            .sort_values("month_period")
        )
        if not monthly.empty:
            facts.append("Monthly breakdown:")
            for _, row in monthly.tail(12).iterrows():
                net = row["clean_credit"] - row["clean_debit"]
                facts.append(
                    f"- {row['month_period']}: withdrawals {_money(row['clean_debit'])}, "
                    f"deposits {_money(row['clean_credit'])}, net {_signed_money(net)}"
                )

    if flags["quarterly"]:
        dated = filtered[filtered["clean_date"].notna()].copy()
        if not dated.empty:
            dated["quarter_period"] = dated["clean_date"].dt.to_period("Q").astype(str)
            quarterly = (
                dated.groupby("quarter_period", as_index=False)
                .agg(
                    withdrawals=("clean_debit", "sum"),
                    deposits=("clean_credit", "sum"),
                    transaction_count=("clean_debit", "size"),
                    withdrawal_count=("clean_debit", lambda s: int((s > 0).sum())),
                )
                .sort_values("quarter_period")
            )
            facts.append("Quarterly spending breakdown:")
            for _, row in quarterly.iterrows():
                net = row["deposits"] - row["withdrawals"]
                facts.append(
                    f"- {row['quarter_period']}: spends/withdrawals {_money(row['withdrawals'])} "
                    f"across {int(row['withdrawal_count'])} debit entries, deposits {_money(row['deposits'])}, "
                    f"net {_signed_money(net)}, transactions {int(row['transaction_count'])}"
                )
            highest = quarterly.sort_values("withdrawals", ascending=False).head(1)
            if not highest.empty:
                row = highest.iloc[0]
                facts.append(
                    f"Highest spending quarter: {row['quarter_period']} with {_money(row['withdrawals'])} withdrawals."
                )

    if flags["category"] or flags["advisory"] or flags["overview"]:
        category_totals = (
            filtered.groupby("category")[["clean_debit", "clean_credit"]]
            .sum()
            .assign(total=lambda x: x["clean_debit"] + x["clean_credit"])
            .sort_values("total", ascending=False)
            .head(8)
        )
        if not category_totals.empty:
            facts.append("Top categories:")
            top_category = category_totals.head(1)
            if not top_category.empty:
                category = top_category.index[0]
                row = top_category.iloc[0]
                if flags["deposit"] and not flags["withdrawal"]:
                    facts.append(
                        f"Highest deposit category: {category} with deposits {_money(row['clean_credit'])}."
                    )
                else:
                    facts.append(
                        f"Highest spending category: {category} with withdrawals {_money(row['clean_debit'])}."
                    )
            for category, row in category_totals.iterrows():
                facts.append(
                    f"- {category}: withdrawals {_money(row['clean_debit'])}, deposits {_money(row['clean_credit'])}"
                )

    if flags["merchant"]:
        merchant_totals = (
            filtered.groupby("clean_description")[["clean_debit", "clean_credit"]]
            .agg({"clean_debit": "sum", "clean_credit": "sum"})
            .assign(
                count=filtered.groupby("clean_description").size(),
                total=lambda x: x["clean_debit"] + x["clean_credit"],
            )
            .sort_values("total", ascending=False)
            .head(8)
        )
        if not merchant_totals.empty:
            facts.append("Top matching descriptions/payees:")
            for desc, row in merchant_totals.iterrows():
                facts.append(
                    f"- {desc}: {int(row['count'])} txns, withdrawals {_money(row['clean_debit'])}, "
                    f"deposits {_money(row['clean_credit'])}"
                )

    if flags["top"]:
        facts.append("Largest matching transactions:")
        facts.extend(f"- {line}" for line in _top_transactions(filtered, top_limit))

    evidence_limit = 30 if flags["expanded_proof"] else max(top_limit, 12)
    evidence = _top_transactions(
        filtered,
        evidence_limit,
        sort_by_amount=flags["top"],
    )
    return "\n".join(facts), evidence


def _direct_answer(question: str, facts: str, evidence: list[str]) -> str | None:
    if not facts:
        return None
    if _question_flags(question).get("overview"):
        return _local_statement_overview_answer(facts, evidence)
    if _is_advisory_question(question):
        return _local_advisory_answer(facts, evidence)

    q = question.lower()
    flags = _question_flags(question)
    if flags["account_holder"]:
        return facts

    direct_intents = [
        "how much", "total", "spent", "spend", "income", "salary", "monthly",
        "quarter", "quarterly", "category", "breakdown", "top", "biggest", "highest", "largest",
        "summary", "withdraw", "withdrawal",
        "deposit", "deposite", "balance", "average", "avg", "count", "number",
        "merchant", "payee", "upi", "net", "cash flow", "cashflow", "paid to", "payment to",
        "transaction", "transactions",
    ]
    broad_terms = ["find", "search", "show", "list", "proof", "evidence", "all", "every"]
    has_specific_intent = any(intent in q for intent in direct_intents)
    has_broad_transaction_intent = any(intent in q for intent in broad_terms) and (
        flags["withdrawal"]
        or flags["deposit"]
        or flags["balance"]
        or flags["monthly"]
        or flags["quarterly"]
        or flags["category"]
        or flags["merchant"]
        or bool(_semantic_keyword_groups(question))
    )
    if not (has_specific_intent or has_broad_transaction_intent):
        return None

    answer = [
        "**Answer**",
        "I checked the selected bank statement and calculated this directly from the cleaned transaction rows.",
        "",
        "**Calculation**",
        facts,
    ]
    return "\n".join(answer)


def _local_statement_overview_answer(facts: str, evidence: list[str]) -> str:
    lines = [line.strip() for line in facts.splitlines() if line.strip()]

    def find_line(prefix: str) -> str:
        return next((line for line in lines if line.startswith(prefix)), "")

    key_lines = [
        find_line("Matched transactions:"),
        find_line("- Total income/deposits:"),
        find_line("- Total expenses/withdrawals:"),
        find_line("- Statement-level net cash flow:"),
        find_line("- Approximate savings rate:"),
        find_line("- Lowest observed balance:"),
        find_line("- Latest observed balance:"),
    ]
    key_lines = [line.lstrip("- ") for line in key_lines if line]

    categories = []
    capture = False
    for line in lines:
        if line == "- Largest spending categories:":
            capture = True
            continue
        if capture:
            if line.startswith("- Largest recurring") or len(categories) >= 5:
                break
            if line.startswith("- "):
                categories.append(line.lstrip("- "))

    monthly = [line.lstrip("- ") for line in lines if re.match(r"^- \d{4}-\d{2}:", line)]
    recent_months = monthly[-4:]

    answer = [
        "**Answer**",
        "I read the selected statement like a financial snapshot, not just a keyword search. Here is the plain-English view.",
        "",
        "**What I see**",
        *(f"- {line}" for line in key_lines),
    ]
    if categories:
        answer.extend(["", "**Big spending areas**", *(f"- {line}" for line in categories)])
    if recent_months:
        answer.extend(["", "**Recent monthly pattern**", *(f"- {line}" for line in recent_months)])
    answer.extend([
        "",
        "**My take**",
        "- If net flow is positive, protect part of that surplus before spending it.",
        "- If net flow is negative, focus first on the biggest repeated debit categories and keep enough cash for essential payments.",
        "- Treat this as statement-based guidance. For personal investment products, I would still need your goals, debt/EMI position, time horizon, and risk comfort.",
    ])
    if evidence:
        answer.extend(["", "**Reference rows I checked**", *(f"- {row}" for row in evidence[:5])])
    return "\n".join(answer)


def _local_advisory_answer(facts: str, evidence: list[str]) -> str:
    lines = [line.strip() for line in facts.splitlines() if line.strip()]

    def find_line(prefix: str) -> str:
        return next((line for line in lines if line.startswith(prefix)), "")

    investment_line = next((line for line in lines if "Suggested monthly investment" in line), "")
    if investment_line:
        key_lines = [
            find_line("- Average monthly deposits:"),
            find_line("- Average monthly withdrawals:"),
            find_line("- Average monthly net flow:"),
            find_line("- Statement-level net cash flow:"),
            find_line("- Latest observed balance:"),
        ]
        top_categories = []
        capture = False
        for line in lines:
            if line == "- Largest spending categories:":
                capture = True
                continue
            if capture:
                if line.startswith("- Largest recurring") or len(top_categories) >= 4:
                    break
                if line.startswith("- "):
                    top_categories.append(line)
        answer = [
            "**Answer**",
            investment_line.lstrip("- "),
            "",
            "**Calculation**",
            *[line.lstrip("- ") for line in key_lines if line],
            "",
            "**Insight**",
            "Your statement does not show a stable monthly surplus yet, so investing automatically every month would be risky until cash flow improves.",
        ]
        if top_categories:
            answer.extend(["", "**Where to improve first**", *top_categories])
        answer.extend([
            "",
            "**Action plan**",
            "- First target a positive monthly net flow for 2-3 months.",
            "- Keep emergency cash aside before investing.",
            "- Once monthly surplus becomes positive, start with 30-50% of that surplus as the monthly investment amount.",
            "- This is educational guidance based only on the uploaded statement, not personalized regulated investment advice.",
        ])
        return "\n".join(answer)

    answer = [
        "Snapshot",
        facts,
        "",
        "Diagnosis",
        "- Your savings and investment capacity depends first on stable positive monthly cash flow.",
        "- Focus on the largest spending categories and repeated debits before choosing investment products.",
        "- If net cash flow is negative or the lowest balance is very low, treat liquidity as the first priority.",
        "",
        "Action plan",
        "- Build or protect an emergency fund before increasing risk investments.",
        "- Set an automatic monthly saving target after every major income/deposit credit.",
        "- Review the largest categories above and pick 2-3 cuts that do not affect essentials.",
        "- Separate money into operating cash, emergency savings, short-term goals, and long-term investments.",
        "- Track monthly deposits, withdrawals, and net flow inside FIN-ONE after each statement upload.",
        "",
        "Risks/assumptions",
        "- This is educational guidance based only on the uploaded statement.",
        "- I need your income stability, debts/EMIs, age, goals, timeline, and risk tolerance before naming investment products.",
        "",
        "Next data needed",
        "- Monthly income source stability, existing debts, emergency fund amount, investment horizon, and target goals.",
    ]
    return "\n".join(answer)


def _invoke_finance_llm(
    prompt_text: str,
    transactions: list[str] | None = None,
    fallback_answer: str = "",
) -> dict:
    formatted_prompt = ChatPromptTemplate.from_template("{content}").format_messages(content=prompt_text)
    for model in FREE_MODELS:
        try:
            _log(f"Trying model: {model}")
            llm = get_llm(model)
            response = llm.invoke(formatted_prompt)
            _log(f"Success with model: {model}")
            return {
                "answer": response.content,
                "transactions": transactions or [],
                "model_used": model,
            }
        except Exception as e:
            _log(f"Model {model} failed: {e}")
            time.sleep(1)

    try:
        import requests

        headers = {
            "Authorization": f"Bearer {os.getenv('OPENROUTER_API_KEY')}",
            "Content-Type": "application/json",
        }
        body = {
            "model": "openrouter/auto",
            "max_tokens": 800,
            "temperature": 0.0,
            "messages": [
                {
                    "role": "user",
                    "content": prompt_text,
                }
            ],
        }
        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers=headers,
            json=body,
            timeout=30,
        )
        data = response.json()
        if "choices" not in data:
            raise Exception(str(data))
        return {
            "answer": data["choices"][0]["message"]["content"],
            "transactions": transactions or [],
            "model_used": f"fallback: {data.get('model', 'openrouter/auto')}",
        }
    except Exception as e:
        return {
            "answer": fallback_answer or (
                "I could not reach the finance model right now. Please wait a minute and try again."
            ),
            "transactions": transactions or [],
            "model_used": "local finance fallback",
        }


def _general_finance_fallback(question: str) -> str:
    q = question.lower()
    if "debt" in q and ("mutual" in q or "fund" in q):
        return (
            "**Simple answer**\n"
            "Debt mutual funds pool investors' money mainly into bonds and other fixed-income instruments "
            "issued by governments, banks, and companies. They aim for steadier returns than equity funds, "
            "but their returns are not guaranteed.\n\n"
            "**How they work**\n"
            "The fund earns interest from its holdings and its value also changes when market interest rates "
            "or the credit quality of issuers changes. Different debt funds hold securities with different maturities.\n\n"
            "**Risks**\n"
            "Important risks include interest-rate risk, credit/default risk, and liquidity risk. A debt fund is "
            "not the same as an FD and can have negative periods.\n\n"
            "**Next steps**\n"
            "Match the fund duration to your goal, check portfolio credit quality and costs, and compare it with "
            "FD or government-backed options. This is educational guidance, not a return guarantee."
        )
    if "sip" in q:
        return (
            "**Simple answer**\nA SIP is a method of investing a fixed amount regularly into a mutual fund. "
            "It builds discipline and spreads purchases over time, but it does not guarantee returns.\n\n"
            "**Next steps**\nBuild emergency savings first, define your goal and time horizon, then choose a "
            "fund category that matches your risk level."
        )
    if "stock" in q or "equity" in q:
        return (
            "**Simple answer**\nThe stock market lets investors buy and sell ownership shares in companies. "
            "Prices move with company performance, expectations, interest rates, and market sentiment.\n\n"
            "**Risks**\nStocks can create long-term growth but can fall sharply, so beginners should diversify, "
            "avoid borrowed money, and invest only money they can leave for years."
        )
    return (
        "**Simple answer**\nI can explain this as a general finance topic without a bank statement.\n\n"
        "**Next steps**\nConsider your goal, time horizon, liquidity needs, and risk tolerance before making a decision. "
        "Investment guidance is educational and returns are never guaranteed."
    )


def _general_finance_answer(question: str) -> dict:
    prompt_text = GENERAL_FINANCE_PROMPT.format(question=question)
    return _invoke_finance_llm(
        prompt_text,
        transactions=[],
        fallback_answer=_general_finance_fallback(question),
    )


def _transaction_data_available(transaction_data) -> bool:
    if isinstance(transaction_data, pd.DataFrame):
        return not transaction_data.empty
    if isinstance(transaction_data, (list, tuple, dict, set)):
        return bool(transaction_data)
    return transaction_data is not None


def _personalized_finance_answer(question: str, transaction_data=None) -> dict:
    facts = ""
    if _transaction_data_available(transaction_data):
        facts, _evidence = _compute_facts(question, transaction_data)
    if not facts:
        facts = (
            "No uploaded bank-statement metrics are available. Give general guidance and explain that "
            "the user can upload a statement for income, expense, surplus, and affordability calculations."
        )
    prompt_text = PERSONALIZED_FINANCE_PROMPT.format(facts=facts, question=question)
    fallback = (
        _local_advisory_answer(facts, [])
        if _transaction_data_available(transaction_data)
        else _general_finance_fallback(question)
        + "\n\nUpload a bank statement if you want me to calculate an affordable amount from your actual cash flow."
    )
    return _invoke_finance_llm(prompt_text, transactions=[], fallback_answer=fallback)


def _openrouter_answer(question: str, facts: str, context_rows: list[str]) -> dict:
    context = "\n".join([f"- {txn}" for txn in context_rows])
    prompt_text = PROMPT_TEMPLATE.format(
        facts=facts or "No computed facts available.",
        context=context,
        answer_style=_answer_style(question),
        question=question,
    )
    fallback = (
        _local_advisory_answer(facts, context_rows)
        if _is_advisory_question(question)
        else "I could not reach the finance model right now. Your calculated statement facts remain available, so please try again."
    )
    return _invoke_finance_llm(
        prompt_text,
        transactions=context_rows,
        fallback_answer=fallback,
    )


def _compute_node(state: FinanceAgentState) -> FinanceAgentState:
    facts, evidence = _compute_facts(
        state["question"],
        state.get("transaction_data"),
    )
    direct = _direct_answer(state["question"], facts, evidence)
    return {
        **state,
        "facts": facts,
        "evidence_transactions": evidence,
        "direct_answer": direct,
    }


def _route_after_compute(state: FinanceAgentState) -> str:
    return "emit_direct_answer" if state.get("direct_answer") else "retrieve"


def _direct_answer_node(state: FinanceAgentState) -> FinanceAgentState:
    flags = _question_flags(state["question"])
    transactions = [] if flags["quarterly"] or flags["advisory"] else state.get("evidence_transactions", [])
    return {
        **state,
        "answer": state.get("direct_answer") or "",
        "transactions": transactions,
        "model_used": "deterministic analytics",
    }


def _retrieve_node(state: FinanceAgentState) -> FinanceAgentState:
    relevant = search_transactions(state["question"], n_results=30)
    return {**state, "relevant_transactions": relevant}


def _route_after_retrieve(state: FinanceAgentState) -> str:
    if state.get("relevant_transactions") or state.get("evidence_transactions"):
        return "openrouter_answer"
    return "missing_data"


def _missing_data_node(state: FinanceAgentState) -> FinanceAgentState:
    return {
        **state,
        "answer": "I couldn't find any transactions in the database. Please upload your bank statement first.",
        "transactions": [],
        "model_used": "none",
    }


def _openrouter_answer_node(state: FinanceAgentState) -> FinanceAgentState:
    context_rows = state.get("evidence_transactions") or state.get("relevant_transactions", [])
    result = _openrouter_answer(
        question=state["question"],
        facts=state.get("facts", ""),
        context_rows=context_rows,
    )
    return {**state, **result}


@lru_cache(maxsize=1)
def get_finance_graph():
    graph = StateGraph(FinanceAgentState)
    graph.add_node("compute_analytics", _compute_node)
    graph.add_node("emit_direct_answer", _direct_answer_node)
    graph.add_node("retrieve", _retrieve_node)
    graph.add_node("openrouter_answer", _openrouter_answer_node)
    graph.add_node("missing_data", _missing_data_node)

    graph.set_entry_point("compute_analytics")
    graph.add_conditional_edges(
        "compute_analytics",
        _route_after_compute,
        {
            "emit_direct_answer": "emit_direct_answer",
            "retrieve": "retrieve",
        },
    )
    graph.add_conditional_edges(
        "retrieve",
        _route_after_retrieve,
        {
            "openrouter_answer": "openrouter_answer",
            "missing_data": "missing_data",
        },
    )
    graph.add_edge("emit_direct_answer", END)
    graph.add_edge("openrouter_answer", END)
    graph.add_edge("missing_data", END)
    return graph.compile()


def ask_chatbot(question: str, transaction_data=None, previous_question: str | None = None) -> dict:
    effective_question = _contextualize_question(question, previous_question)
    intent = classify_finance_query(effective_question)
    uses_statement = intent in STATEMENT_QUERY_INTENTS or (
        intent == "personalized_finance_advice" and _transaction_data_available(transaction_data)
    )
    try:
        if intent in GENERAL_QUERY_INTENTS:
            result = _general_finance_answer(effective_question)
        elif intent == "personalized_finance_advice":
            result = _personalized_finance_answer(effective_question, transaction_data)
        else:
            result = get_finance_graph().invoke({
                "question": effective_question,
                "transaction_data": transaction_data,
            })
    except Exception as exc:
        _log("FIN-ONE chatbot request failed:")
        _log(traceback.format_exc())
        return {
            "answer": (
                "**Answer**\n"
                "I could not complete this question because the analytics engine hit an internal error. "
                "Your statement is still selected, so please try again or rephrase the question.\n\n"
                "**Next step**\n"
                f"If this repeats, check the backend terminal for: {type(exc).__name__}: {exc}"
            ),
            "transactions": [],
            "model_used": "error-safe fallback",
            "intent": intent,
            "uses_statement": uses_statement,
        }
    return {
        "answer": result.get("answer", ""),
        "transactions": result.get("transactions", []),
        "model_used": result.get("model_used", "unknown"),
        "intent": intent,
        "uses_statement": uses_statement,
    }


if __name__ == "__main__":
    result = ask_chatbot("How much did I spend?")
    print("\nAnswer:", result["answer"])
    print("Model used:", result["model_used"])
