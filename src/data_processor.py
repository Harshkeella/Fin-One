
import pandas as pd
import numpy as np
import os
import re
import hashlib
from datetime import datetime

# ML imports
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import (
    StandardScaler,
    MinMaxScaler,
    LabelEncoder,
    OneHotEncoder,
)
from sklearn.pipeline import Pipeline


# ─────────────────────────────────────────────────────────────
# STEP 1 — LOADERS
# ─────────────────────────────────────────────────────────────

def load_csv(file_path: str) -> pd.DataFrame:
    """Load a CSV bank statement into a DataFrame."""
    print(f"[CSV] Loading: {file_path}")
    try:
        # Try common encodings
        for enc in ["utf-8", "latin-1", "cp1252"]:
            try:
                df = pd.read_csv(file_path, encoding=enc)
                print(f"  Loaded {len(df)} rows with encoding={enc}")
                return df
            except UnicodeDecodeError:
                continue
    except Exception as e:
        print(f"  Error loading CSV: {e}")
    return pd.DataFrame()


def load_excel(file_path: str) -> pd.DataFrame:
    """Load an Excel (.xlsx / .xls) bank statement into a DataFrame."""
    print(f"[Excel] Loading: {file_path}")
    try:
        xl = pd.ExcelFile(file_path)
        print(f"  Sheets found: {xl.sheet_names}")
        # Use the first sheet by default
        df = pd.read_excel(file_path, sheet_name=0)
        print(f"  Loaded {len(df)} rows from sheet '{xl.sheet_names[0]}'")
        return df
    except Exception as e:
        print(f"  Error loading Excel: {e}")
    return pd.DataFrame()


def load_pdf_as_df(file_path: str) -> pd.DataFrame:
    """Load a PDF and return structured DataFrame using pdfplumber."""
    import pdfplumber
    print(f"[PDF] Loading: {file_path}")
    rows = []
    metadata = {}
    with pdfplumber.open(file_path) as pdf:
        for page_index, page in enumerate(pdf.pages):
            if page_index == 0:
                page_text = page.extract_text() or ""
                account_name = re.search(r"Account Name\s+([^\n]+)", page_text, flags=re.IGNORECASE)
                if account_name:
                    metadata["account_holder"] = re.sub(
                        r"\s+", " ", account_name.group(1)
                    ).strip()
            tables = page.extract_tables()
            for table in tables:
                for row in table:
                    if row and any(cell for cell in row):
                        rows.append([str(c).strip() if c else "" for c in row])
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df.columns = [f"col_{i}" for i in range(df.shape[1])]
    df = normalize_pdf_table(df)
    for key, value in metadata.items():
        df[key] = value
    return df


def _looks_like_pdf_statement_header(values: list[str]) -> bool:
    normalized = [re.sub(r"\s+", " ", str(value or "")).strip().lower() for value in values]
    row_text = " ".join(normalized)
    has_date = any(re.search(r"\b(date|txn date|transaction date|value date)\b", value) for value in normalized)
    has_description = any(
        re.search(r"\b(description|remarks|narration|particulars|details)\b", value)
        for value in normalized
    )
    has_amount_data = any(
        term in row_text
        for term in ["amount", "debit", "credit", "withdrawal", "deposit", "balance"]
    )
    return has_date and has_description and has_amount_data


def normalize_pdf_table(df: pd.DataFrame) -> pd.DataFrame:
    """Promote bank-statement table headers extracted as ordinary PDF rows."""
    if df.empty:
        return df

    working = df.copy()
    normalized = working.fillna("").astype(str).apply(lambda col: col.str.strip())

    header_idx = None
    for idx, row in normalized.iterrows():
        if _looks_like_pdf_statement_header(row.tolist()):
            header_idx = idx
            break

    if header_idx is None:
        return working

    headers = normalized.loc[header_idx].tolist()
    clean_headers = []
    seen = {}
    for i, header in enumerate(headers):
        header = re.sub(r"\s+", " ", header).strip() or f"col_{i}"
        if header in seen:
            seen[header] += 1
            header = f"{header}_{seen[header]}"
        else:
            seen[header] = 0
        clean_headers.append(header)

    working = working.iloc[header_idx + 1:].copy()
    working.columns = clean_headers

    first_col = working.columns[0]
    working = working[
        ~working[first_col].astype(str).str.contains("Savings Account Transactions", case=False, na=False)
    ]
    repeated_header_mask = working.astype(str).apply(
        lambda row: _looks_like_pdf_statement_header(row.tolist()),
        axis=1,
    ).astype(bool)
    working = working[~repeated_header_mask]

    if "#" in working.columns:
        working = working[working["#"].astype(str).str.strip().str.match(r"^\d+$", na=False)]

    working = working.replace(r"^\s*$", np.nan, regex=True).reset_index(drop=True)
    return working


def load_file(file_path: str) -> pd.DataFrame:
    """Auto-detect file type and load it."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        return load_csv(file_path)
    elif ext in [".xlsx", ".xls"]:
        return load_excel(file_path)
    elif ext == ".pdf":
        return load_pdf_as_df(file_path)
    else:
        print(f"Unsupported file type: {ext}")
        return pd.DataFrame()


def load_all_files(data_folder: str = "data") -> pd.DataFrame:
    """Load ALL supported files from the data folder into one DataFrame."""
    supported = [".csv", ".xlsx", ".xls", ".pdf"]
    files = [
        f for f in os.listdir(data_folder)
        if os.path.splitext(f)[1].lower() in supported
    ]
    if not files:
        print(f"No supported files found in '{data_folder}'")
        return pd.DataFrame()

    dfs = []
    for f in files:
        path = os.path.join(data_folder, f)
        df = load_file(path)
        if not df.empty:
            df["_source_file"] = f
            dfs.append(df)

    if not dfs:
        return pd.DataFrame()

    combined = pd.concat(dfs, ignore_index=True)
    print(f"\nTotal rows loaded from {len(dfs)} file(s): {len(combined)}")
    return combined


def get_data_fingerprint(data_folder: str = "data") -> str:
    """Return a stable fingerprint for supported input files."""
    supported = {".csv", ".xlsx", ".xls", ".pdf"}
    digest = hashlib.sha256()

    if not os.path.isdir(data_folder):
        return "no-data-folder"

    for name in sorted(os.listdir(data_folder)):
        path = os.path.join(data_folder, name)
        ext = os.path.splitext(name)[1].lower()
        if not os.path.isfile(path) or ext not in supported:
            continue

        stat = os.stat(path)
        digest.update(name.encode("utf-8", errors="ignore"))
        digest.update(str(stat.st_size).encode())
        digest.update(str(int(stat.st_mtime)).encode())

    return digest.hexdigest()


# ─────────────────────────────────────────────────────────────
# STEP 2 — COLUMN DETECTION (smart mapping)
# ─────────────────────────────────────────────────────────────

DATE_KEYWORDS    = ["date", "dt", "time", "txn date", "value date", "trans date", "posted"]
DESC_KEYWORDS    = ["description", "desc", "narration", "particulars", "details",
                    "remarks", "transaction", "merchant", "payee", "name"]
DEBIT_KEYWORDS   = ["debit", "dr", "withdrawal", "withdrawl", "paid", "expense", "amount dr"]
CREDIT_KEYWORDS  = ["credit", "cr", "deposit", "received", "income", "amount cr"]
AMOUNT_KEYWORDS  = ["amount", "amt", "value", "sum", "total"]
BALANCE_KEYWORDS = ["balance", "bal", "closing", "running"]
DRCR_KEYWORDS    = ["drcr", "dr/cr", "debit credit", "transaction type", "txn type"]


def _best_match(columns: list, keywords: list) -> str | None:
    cols_lower = [c.lower().strip() for c in columns]
    for kw in keywords:
        for i, col in enumerate(cols_lower):
            if len(kw) <= 2:
                if re.search(rf"(^|[^a-z0-9]){re.escape(kw)}([^a-z0-9]|$)", col):
                    return columns[i]
            elif kw in col:
                return columns[i]
    return None


def detect_columns(df: pd.DataFrame) -> dict:
    """
    Automatically detect which column is date / description /
    debit / credit / balance — regardless of bank format.
    """
    cols = list(df.columns)
    mapping = {
        "date":        _best_match(cols, DATE_KEYWORDS),
        "description": _best_match(cols, DESC_KEYWORDS),
        "debit":       _best_match(cols, DEBIT_KEYWORDS),
        "credit":      _best_match(cols, CREDIT_KEYWORDS),
        "amount":      _best_match(cols, AMOUNT_KEYWORDS),
        "balance":     _best_match(cols, BALANCE_KEYWORDS),
        "drcr":        _best_match(cols, DRCR_KEYWORDS),
    }
    print("\nAuto-detected columns:")
    for k, v in mapping.items():
        print(f"  {k:12s} → {v}")
    return mapping


# ─────────────────────────────────────────────────────────────
# STEP 3 — BASIC CLEANING
# ─────────────────────────────────────────────────────────────

def clean_amount(value) -> float:
    """Convert any amount string to a clean float."""
    if pd.isna(value) or str(value).strip() in ["", "-", "nan", "None"]:
        return np.nan
    s = str(value).strip()
    indicator = None
    indicator_match = re.search(
        r"\s*\((dr|db|debit|cr|credit)\)\s*$",
        s,
        flags=re.IGNORECASE,
    )
    if indicator_match:
        indicator = indicator_match.group(1).lower()
        s = s[:indicator_match.start()]
    # Remove currency symbols, commas, spaces
    s = re.sub(r"[₹$€£,\s]", "", s)
    # Handle parentheses as negative: (1200) → -1200
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        amount = float(s)
        if indicator in {"dr", "db", "debit"}:
            return -abs(amount)
        if indicator in {"cr", "credit"}:
            return abs(amount)
        return amount
    except ValueError:
        return np.nan


def clean_date(value) -> pd.Timestamp | None:
    """Try multiple date formats and return a Timestamp."""
    if pd.isna(value) or str(value).strip() == "":
        return pd.NaT
    s = str(value).strip()
    formats = [
        "%d/%m/%Y", "%m/%d/%Y", "%Y-%m-%d", "%d-%m-%Y",
        "%d %b %Y", "%d-%b-%Y", "%d/%b/%Y", "%b %d, %Y",
        "%d.%m.%Y", "%Y/%m/%d", "%d %B %Y",
    ]
    for fmt in formats:
        try:
            return pd.to_datetime(s, format=fmt)
        except Exception:
            continue
    try:
        return pd.to_datetime(s, infer_datetime_format=True)
    except Exception:
        return pd.NaT


def clean_text(value) -> str:
    """Normalize description text."""
    if pd.isna(value):
        return ""
    s = str(value).strip()
    s = re.sub(r"\s+", " ", s)          # collapse whitespace
    s = re.sub(r"[^\w\s\-\./,&@#]", "", s)  # remove special chars
    return s.title()                     # Title Case


def _is_drcr_indicator(series: pd.Series) -> bool:
    values = (
        series.dropna()
        .astype(str)
        .str.strip()
        .str.lower()
        .head(50)
    )
    if values.empty:
        return False
    return values.isin(["dr", "db", "debit", "cr", "credit"]).mean() >= 0.8


def _signed_amount_from_indicator(amounts: pd.Series, indicators: pd.Series) -> pd.Series:
    indicator = indicators.astype(str).str.strip().str.lower()
    sign = np.select(
        [
            indicator.isin(["dr", "db", "debit"]),
            indicator.isin(["cr", "credit"]),
        ],
        [-1, 1],
        default=np.nan,
    )
    return amounts * pd.Series(sign, index=amounts.index, dtype="float64")


def basic_clean(df: pd.DataFrame, col_map: dict) -> pd.DataFrame:
    """Apply basic cleaning to all detected columns."""
    df = df.copy()

    # Drop completely empty rows
    df.dropna(how="all", inplace=True)

    # Drop duplicate rows
    before = len(df)
    df.drop_duplicates(inplace=True)
    print(f"\nDuplicates removed: {before - len(df)}")

    # Clean date
    if col_map["date"]:
        df["clean_date"] = df[col_map["date"]].apply(clean_date)

    # Clean amounts
    for key in ["debit", "credit", "amount", "balance"]:
        if col_map[key]:
            df[f"clean_{key}"] = df[col_map[key]].apply(clean_amount)

    # Clean description
    if col_map["description"]:
        df["clean_description"] = df[col_map["description"]].apply(clean_text)
        fallback_cols = [
            c for c in ["mode", "Mode", "transaction_type", "txn_type", "DrCr"]
            if c in df.columns
        ]
        for fallback_col in fallback_cols:
            fallback = df[fallback_col].apply(clean_text)
            df["clean_description"] = df["clean_description"].where(
                df["clean_description"].str.strip() != "",
                fallback,
            )

    # Derive unified amount column (debit = negative, credit = positive)
    drcr_col = col_map.get("drcr")
    if "clean_amount" in df.columns and drcr_col:
        df["unified_amount"] = _signed_amount_from_indicator(
            df["clean_amount"],
            df[drcr_col],
        )
    elif (
        "clean_amount" in df.columns
        and col_map.get("debit")
        and col_map["debit"] == col_map.get("credit")
        and _is_drcr_indicator(df[col_map["debit"]])
    ):
        df["unified_amount"] = _signed_amount_from_indicator(
            df["clean_amount"],
            df[col_map["debit"]],
        )
    elif col_map["debit"] and col_map["credit"]:
        debit_col  = df.get("clean_debit",  pd.Series(dtype=float))
        credit_col = df.get("clean_credit", pd.Series(dtype=float))
        df["unified_amount"] = credit_col.fillna(0) - debit_col.fillna(0)
    elif "clean_amount" in df.columns:
        df["unified_amount"] = df["clean_amount"]
    else:
        df["unified_amount"] = np.nan

    print(f"Basic cleaning complete. Rows remaining: {len(df)}")
    return df


# ─────────────────────────────────────────────────────────────
# STEP 4 — ML PROCESSING PIPELINE
# ─────────────────────────────────────────────────────────────

def apply_ml_processing(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply ML-grade data processing:
      - SimpleImputer   → fill missing numeric values
      - StandardScaler  → zero mean, unit variance (for amount)
      - MinMaxScaler    → scale balance to [0,1]
      - LabelEncoder    → encode transaction type
      - OneHotEncoder   → encode category
    """
    df = df.copy()
    print("\n--- ML Processing Pipeline ---")

    # ── 4a. SimpleImputer — fill missing amounts ──────────────
    if "unified_amount" in df.columns:
        df["unified_amount"] = pd.to_numeric(
            df["unified_amount"],
            errors="coerce",
        ).fillna(0.0)

    numeric_cols = [c for c in ["clean_balance"] if c in df.columns]
    if numeric_cols:
        df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors="coerce")

        all_missing_cols = [c for c in numeric_cols if df[c].isna().all()]
        impute_cols = [c for c in numeric_cols if c not in all_missing_cols]

        if all_missing_cols:
            df[all_missing_cols] = 0.0
            print(f"Filled all-empty numeric columns with 0: {all_missing_cols}")

        if impute_cols:
            imputer = SimpleImputer(strategy="median")
            imputed = imputer.fit_transform(df[impute_cols])
            df.loc[:, impute_cols] = pd.DataFrame(
                imputed,
                columns=impute_cols,
                index=df.index,
            )
            print(f"SimpleImputer (median): filled NaNs in {impute_cols}")

    # ── 4b. StandardScaler — standardize transaction amount ───
    if "unified_amount" in df.columns:
        scaler = StandardScaler()
        df["amount_standardized"] = scaler.fit_transform(
            df[["unified_amount"]]
        )
        print("StandardScaler: created 'amount_standardized'")

    # ── 4c. MinMaxScaler — normalize balance to [0,1] ─────────
    if "clean_balance" in df.columns:
        mm = MinMaxScaler()
        df["balance_normalized"] = mm.fit_transform(df[["clean_balance"]])
        print("MinMaxScaler: created 'balance_normalized'")

    # ── 4d. Categorize transactions (keyword-based) ───────────
    if "clean_description" in df.columns:
        df["category"] = df["clean_description"].apply(_categorize)
        print("Category detection: created 'category' column")

        # ── 4e. LabelEncoder on category ─────────────────────
        le = LabelEncoder()
        df["category_encoded"] = le.fit_transform(df["category"].fillna("Other"))
        print(f"LabelEncoder: encoded {df['category'].nunique()} categories")

        # ── 4f. OneHotEncoder on category ─────────────────────
        ohe = OneHotEncoder(sparse_output=False, handle_unknown="ignore")
        ohe_array = ohe.fit_transform(df[["category"]])
        ohe_cols  = [f"cat_{c.replace(' ', '_').replace('/', '_')}"
                     for c in ohe.categories_[0]]
        ohe_df = pd.DataFrame(ohe_array, columns=ohe_cols, index=df.index)
        df = pd.concat([df, ohe_df], axis=1)
        print(f"OneHotEncoder: created {len(ohe_cols)} binary columns")

    # ── 4g. Transaction type flag ─────────────────────────────
    if "unified_amount" in df.columns:
        df["txn_type"] = df["unified_amount"].apply(
            lambda x: "Credit" if x > 0 else ("Debit" if x < 0 else "Zero")
        )
        le2 = LabelEncoder()
        df["txn_type_encoded"] = le2.fit_transform(df["txn_type"])
        print("LabelEncoder: encoded 'txn_type'")

    # ── 4h. Date feature engineering ─────────────────────────
    if "clean_date" in df.columns:
        df["clean_date"] = pd.to_datetime(df["clean_date"], errors="coerce")
        df["day_of_week"]  = df["clean_date"].dt.dayofweek      # 0=Mon
        df["day_of_month"] = df["clean_date"].dt.day
        df["month"]        = df["clean_date"].dt.month
        df["year"]         = df["clean_date"].dt.year
        df["week_number"]  = df["clean_date"].dt.isocalendar().week.astype("Int64")
        df["is_weekend"]   = df["day_of_week"].isin([5, 6]).astype(int)
        df["quarter"]      = df["clean_date"].dt.quarter
        print("Date features: day_of_week, month, quarter, is_weekend, etc.")

    print(f"\nML Processing complete. DataFrame shape: {df.shape}")
    return df


CATEGORIES = {
    "Food & Dining":   ["swiggy", "zomato", "restaurant", "cafe", "food",
                        "pizza", "burger", "biryani", "hotel", "eat"],
    "Shopping":        ["amazon", "flipkart", "myntra", "meesho", "nykaa",
                        "mall", "shop", "store", "market"],
    "Transport":       ["uber", "ola", "rapido", "metro", "petrol", "fuel",
                        "irctc", "railway", "bus", "cab", "toll"],
    "Utilities":       ["electricity", "water", "gas", "broadband", "internet",
                        "recharge", "mobile", "phone", "bill", "bsnl", "airtel",
                        "jio", "vi "],
    "Entertainment":   ["netflix", "hotstar", "spotify", "youtube", "prime",
                        "zee5", "sonyliv", "cinema", "movie", "bookmyshow"],
    "Health":          ["pharmacy", "hospital", "clinic", "medicine", "apollo",
                        "medplus", "doctor", "health", "medical", "lab"],
    "Salary / Income": ["salary", "income", "bonus", "cashback", "refund",
                        "interest", "dividend"],
    "Investment":      ["mutual fund", "sip", "zerodha", "groww", "stocks",
                        "nps", "ppf", "fd", "fixed deposit", "etmoney",
                        "nach/mut"],
    "Transfers":       ["transfer", "neft", "imps", "upi", "rtgs", "send",
                        "received", "payment"],
    "Education":       ["school", "college", "university", "course", "udemy",
                        "coursera", "fee", "tuition"],
    "Insurance":       ["insurance", "lic", "policy", "premium", "cover"],
}


def _categorize(description: str) -> str:
    desc = description.lower()
    for category, keywords in CATEGORIES.items():
        if any(kw in desc for kw in keywords):
            return category
    return "Other"


# ─────────────────────────────────────────────────────────────
# STEP 5 — ENRICHMENT & STATS
# ─────────────────────────────────────────────────────────────

def enrich(df: pd.DataFrame) -> pd.DataFrame:
    """Add analytics-ready derived columns."""
    df = df.copy()

    if "unified_amount" in df.columns and "clean_date" in df.columns:
        df_sorted = df.sort_values("clean_date")
        # Rolling 7-day spend (absolute value of debits)
        debits = df_sorted["unified_amount"].clip(upper=0).abs()
        df["rolling_7d_spend"] = debits.rolling(7, min_periods=1).sum().values

        # Cumulative balance proxy
        df["cumulative_amount"] = df_sorted["unified_amount"].cumsum().values

    # High-value transaction flag (top 10%)
    if "unified_amount" in df.columns:
        threshold = df["unified_amount"].abs().quantile(0.90)
        df["is_high_value"] = (df["unified_amount"].abs() >= threshold).astype(int)

    print("Enrichment complete: rolling spend, cumulative, high-value flag.")
    return df


# ─────────────────────────────────────────────────────────────
# STEP 6 — EXPORT TO TEXT CHUNKS (for vector DB)
# ─────────────────────────────────────────────────────────────

def df_to_text_chunks(df: pd.DataFrame) -> list[str]:
    """
    Convert the cleaned, ML-processed DataFrame into rich text
    chunks ready for embedding and storage in ChromaDB.
    """
    chunks = []
    for _, row in df.iterrows():
        parts = []

        # Date
        if "clean_date" in df.columns and pd.notna(row.get("clean_date")):
            parts.append(f"Date: {pd.Timestamp(row['clean_date']).strftime('%d %b %Y')}")

        # Description
        if "clean_description" in df.columns and row.get("clean_description"):
            parts.append(f"Description: {row['clean_description']}")

        # Amount
        if "unified_amount" in df.columns and pd.notna(row.get("unified_amount")):
            amt = row["unified_amount"]
            sign = "Credit" if amt >= 0 else "Debit"
            parts.append(f"Amount: ₹{abs(amt):,.2f} ({sign})")

        # Balance
        if "clean_balance" in df.columns and pd.notna(row.get("clean_balance")):
            parts.append(f"Balance: ₹{row['clean_balance']:,.2f}")

        # Category
        if "category" in df.columns and row.get("category"):
            parts.append(f"Category: {row['category']}")

        # Extra context
        if "is_weekend" in df.columns:
            parts.append(f"Weekend: {'Yes' if row.get('is_weekend') else 'No'}")

        if "is_high_value" in df.columns and row.get("is_high_value"):
            parts.append("High-Value: Yes")

        if "month" in df.columns and pd.notna(row.get("month")):
            month_name = datetime(2000, int(row["month"]), 1).strftime("%B")
            parts.append(f"Month: {month_name}")

        if parts:
            chunks.append(" | ".join(parts))

    print(f"\nGenerated {len(chunks)} rich text chunks for embedding.")
    return chunks


# ─────────────────────────────────────────────────────────────
# MASTER PIPELINE — call this from app.py
# ─────────────────────────────────────────────────────────────

def run_pipeline(data_folder: str = "data") -> tuple[list[str], pd.DataFrame]:
    """
    Full pipeline:
      load → detect columns → clean → ML process → enrich → text chunks

    Returns:
      (text_chunks, processed_dataframe)
    """
    print("=" * 55)
    print("  BANK STATEMENT PROCESSING PIPELINE")
    print("=" * 55)

    # 1. Load all files
    df = load_all_files(data_folder)
    if df.empty:
        print("No data loaded.")
        return [], pd.DataFrame()

    # 2. Detect columns
    col_map = detect_columns(df)

    # 3. Basic cleaning
    df = basic_clean(df, col_map)

    # 4. ML processing
    df = apply_ml_processing(df)

    # 5. Enrich
    df = enrich(df)

    # 6. Export to text chunks
    chunks = df_to_text_chunks(df)

    print("\n" + "=" * 55)
    print(f"  PIPELINE COMPLETE — {len(chunks)} chunks ready")
    print("=" * 55)
    return chunks, df


if __name__ == "__main__":
    chunks, df = run_pipeline("data")
    print("\nSample chunks:")
    for c in chunks[:3]:
        print(f"  {c}")
    print("\nDataFrame columns:", list(df.columns))
    print("DataFrame shape:", df.shape)
