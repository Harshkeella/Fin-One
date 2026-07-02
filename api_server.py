from __future__ import annotations

import json
import mimetypes
import os
import shutil
import hashlib
import tempfile
import time
import traceback
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from dotenv import load_dotenv

from src.chatbot import GENERAL_QUERY_INTENTS, STATEMENT_QUERY_INTENTS
from src.chatbot import _question_flags, ask_chatbot, classify_finance_query
from src.auth_store import AuthStore
from src.data_processor import df_to_text_chunks, run_pipeline
from src.vector_store import get_all_transaction_records, reset_vector_store, store_transactions


BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = BASE_DIR / "data"
CLEANED_CSV = DATA_DIR / "cleaned_transactions.csv"
USER_STATEMENTS_DIR = BASE_DIR / "user_data" / "statements"
LOG_DIR = BASE_DIR / "logs"
API_LOG = LOG_DIR / "api_server.log"
SUPPORTED_EXTENSIONS = {".pdf", ".csv", ".xlsx", ".xls"}

load_dotenv(BASE_DIR / ".env")

STATE = {
    "processed": False,
    "processed_df": pd.DataFrame(),
    "fingerprint": None,
    "files": [],
    "last_summary": {},
    "active_statement_id": None,
    "active_user_id": None,
}
AUTH = AuthStore()


def _log(message: str):
    try:
        print(message)
    except Exception:
        pass
    try:
        LOG_DIR.mkdir(exist_ok=True)
        with API_LOG.open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except Exception:
        pass


def _clear_runtime_state():
    STATE.update({
        "processed": False,
        "processed_df": pd.DataFrame(),
        "fingerprint": None,
        "files": [],
        "last_summary": {},
        "active_statement_id": None,
        "active_user_id": None,
    })


def _json_default(value):
    if pd.isna(value):
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _send_json(handler, payload: dict, status: int = 200):
    body = json.dumps(payload, default=_json_default).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.send_header("Access-Control-Allow-Headers", "Content-Type, X-Filename, X-Auth-Token")
    handler.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
    handler.end_headers()
    try:
        handler.wfile.write(body)
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError) as exc:
        _log(f"Client disconnected while sending JSON response: {exc}")


def _safe_filename(filename: str) -> str:
    name = Path(filename or "statement").name
    name = "".join(ch for ch in name if ch.isalnum() or ch in " ._-").strip()
    return name or "statement"


def _reset_data_folder():
    DATA_DIR.mkdir(exist_ok=True)
    for path in DATA_DIR.iterdir():
        if path.is_file() and (path.suffix.lower() in SUPPORTED_EXTENSIONS or path.name == CLEANED_CSV.name):
            path.unlink()


def _parse_multipart(content_type: str, body: bytes) -> list[tuple[str, str, bytes]]:
    marker = "boundary="
    if marker not in content_type:
        return []
    boundary = content_type.split(marker, 1)[1].strip().strip('"')
    if not boundary:
        return []

    delimiter = ("--" + boundary).encode("utf-8")
    parts = []
    for raw_part in body.split(delimiter):
        raw_part = raw_part.strip(b"\r\n")
        if not raw_part or raw_part == b"--" or raw_part.endswith(b"--") and len(raw_part) <= 2:
            continue
        if b"\r\n\r\n" not in raw_part:
            continue
        header_bytes, content = raw_part.split(b"\r\n\r\n", 1)
        headers = header_bytes.decode("utf-8", errors="ignore").split("\r\n")
        disposition = next((h for h in headers if h.lower().startswith("content-disposition:")), "")
        name = ""
        filename = ""
        for chunk in disposition.split(";"):
            chunk = chunk.strip()
            if chunk.startswith("name="):
                name = chunk.split("=", 1)[1].strip('"')
            elif chunk.startswith("filename="):
                filename = chunk.split("=", 1)[1].strip('"')
        parts.append((name, filename, content.rstrip(b"\r\n")))
    return parts


def _read_uploaded_files(handler) -> list[tuple[str, bytes]]:
    length = int(handler.headers.get("Content-Length", "0"))
    body = handler.rfile.read(length)
    content_type = handler.headers.get("Content-Type", "")

    if "multipart/form-data" in content_type:
        files = []
        for _name, filename, content in _parse_multipart(content_type, body):
            if filename:
                files.append((_safe_filename(filename), content))
        return files

    filename = _safe_filename(unquote(handler.headers.get("X-Filename", "statement.pdf")))
    return [(filename, body)] if body else []


def _read_json_body(handler) -> dict:
    length = int(handler.headers.get("Content-Length", "0"))
    if length <= 0:
        return {}
    return json.loads(handler.rfile.read(length).decode("utf-8") or "{}")


def _auth_user(handler) -> dict | None:
    return AUTH.user_from_token(handler.headers.get("X-Auth-Token"))


def _user_id(user: dict | None) -> int:
    return int(user["id"]) if user and user.get("id") is not None else 0


def _to_number(value) -> float:
    try:
        if pd.isna(value):
            return 0.0
        return float(value)
    except Exception:
        return 0.0


def _clean_cell(value):
    if pd.isna(value):
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _table_from_df(df: pd.DataFrame) -> dict:
    if df is None or df.empty:
        return {"columns": [], "rows": []}
    columns = [str(col) for col in df.columns]
    rows = []
    for record in df.to_dict(orient="records"):
        rows.append({str(key): _clean_cell(value) for key, value in record.items()})
    return {"columns": columns, "rows": rows}


def _record_from_row(row: pd.Series) -> dict:
    date_value = row.get("clean_date", row.get("Date", row.get("date", "")))
    if hasattr(date_value, "strftime") and not pd.isna(date_value):
        date_text = date_value.strftime("%Y-%m-%d")
    else:
        date_text = str(date_value or "")

    description = row.get("clean_description", row.get("Description", row.get("description", "")))
    ref = row.get("clean_ref", row.get("Chq/Ref. No.", row.get("ref", "")))
    withdrawal = _to_number(row.get("clean_debit", row.get("Withdrawal (Dr.)", row.get("withdrawal", 0))))
    deposit = _to_number(row.get("clean_credit", row.get("Deposit (Cr.)", row.get("deposit", 0))))
    balance = _to_number(row.get("clean_balance", row.get("Balance", row.get("balance", 0))))

    return {
        "date": date_text[:10],
        "description": str(description or ""),
        "ref": str(ref or ""),
        "withdrawal": withdrawal,
        "deposit": deposit,
        "balance": balance,
        "category": str(row.get("category", "Other") or "Other"),
    }


def _records_from_df(df: pd.DataFrame) -> list[dict]:
    if df is None or df.empty:
        return []
    records = [_record_from_row(row) for _, row in df.iterrows()]
    return records


def _record_amount(item: dict) -> float:
    return max(_to_number(item.get("withdrawal")), _to_number(item.get("deposit")), abs(_to_number(item.get("withdrawal")) - _to_number(item.get("deposit"))))


def _fraud_detection_payload(records: list[dict]) -> dict:
    active = [item for item in records if _record_amount(item) > 0]
    if not active:
        for item in records:
            item.update({"fraud_status": "legitimate", "fraud_label": "Legitimate", "fraud_score": 0})
        return {"summary": {"legitimate": len(records), "warning": 0, "danger": 0}, "points": [], "features": []}

    amounts = [_record_amount(item) for item in active]
    balances = [_to_number(item.get("balance")) for item in active]
    max_amount = max(amounts) or 1
    features = []
    for index, item in enumerate(active):
        amount = amounts[index]
        date_text = str(item.get("date") or "")
        try:
            day = pd.to_datetime(date_text).dayofweek
        except Exception:
            day = 0
        features.append([
            amount,
            _to_number(item.get("withdrawal")),
            _to_number(item.get("deposit")),
            balances[index],
            amount / max_amount,
            day,
        ])

    if len(active) >= 8:
        scaled = StandardScaler().fit_transform(features)
        model = IsolationForest(
            n_estimators=160,
            contamination=min(0.12, max(0.03, 8 / max(len(active), 1))),
            random_state=42,
        )
        model.fit(scaled)
        raw_scores = [-float(score) for score in model.decision_function(scaled)]
    else:
        median = sorted(amounts)[len(amounts) // 2] or 1
        raw_scores = [amount / median for amount in amounts]

    low = min(raw_scores)
    high = max(raw_scores)
    spread = high - low or 1
    normalized = [max(0, min(100, ((score - low) / spread) * 100)) for score in raw_scores]
    warning_cut = pd.Series(normalized).quantile(0.90) if len(normalized) > 1 else 75
    danger_cut = pd.Series(normalized).quantile(0.975) if len(normalized) > 1 else 92

    summary = {"legitimate": 0, "warning": 0, "danger": 0}
    points = []
    active_lookup = {id(item): idx for idx, item in enumerate(active)}
    for item in records:
        idx = active_lookup.get(id(item))
        if idx is None:
            item.update({"fraud_status": "legitimate", "fraud_label": "Legitimate", "fraud_score": 0})
            summary["legitimate"] += 1
            continue
        score = round(normalized[idx], 1)
        if score >= danger_cut:
            status, label = "danger", "Danger"
        elif score >= warning_cut:
            status, label = "warning", "Warning"
        else:
            status, label = "legitimate", "Legitimate"
        item.update({"fraud_status": status, "fraud_label": label, "fraud_score": score})
        summary[status] += 1
        points.append({
            "date": item.get("date") or "",
            "category": item.get("category") or "Other",
            "amount": round(amounts[idx], 2),
            "score": score,
            "status": status,
            "label": label,
        })

    return {
        "summary": summary,
        "points": points,
        "features": ["amount", "withdrawal", "deposit", "balance", "relative_amount", "day_of_week"],
    }


def _category_cluster_payload(records: list[dict]) -> dict:
    spend_records = [item for item in records if item.get("withdrawal", 0) > 0]
    if not spend_records:
        return {"points": [], "transaction_points": [], "clusters": [], "k": 0, "features": []}

    categories: dict[str, dict] = {}
    for item in spend_records:
        category = item.get("category") or "Other"
        amount = _to_number(item.get("withdrawal"))
        deposit = _to_number(item.get("deposit"))
        balance = _to_number(item.get("balance"))
        bucket = categories.setdefault(category, {
            "category": category,
            "total_spend": 0.0,
            "total_deposit": 0.0,
            "count": 0,
            "balances": [],
        })
        bucket["total_spend"] += amount
        bucket["total_deposit"] += deposit
        bucket["count"] += 1
        if balance:
            bucket["balances"].append(balance)

    rows = []
    total_spend = max(sum(item["total_spend"] for item in categories.values()), 1)
    max_count = max((item["count"] for item in categories.values()), default=1)
    for item in categories.values():
        avg_spend = item["total_spend"] / max(item["count"], 1)
        avg_balance = sum(item["balances"]) / len(item["balances"]) if item["balances"] else 0
        share = item["total_spend"] / total_spend
        rows.append({
            **item,
            "avg_spend": avg_spend,
            "avg_balance": avg_balance,
            "spend_share": share,
            "x": share * 100,
            "y": item["count"],
            "size": 10 + (item["count"] / max_count) * 18,
        })

    if len(rows) == 1:
        row = rows[0]
        transaction_points = [{
            "x": 50,
            "y": 50,
            "cluster": 0,
            "cluster_label": "Only category",
            "category": item.get("category") or "Other",
            "amount": round(_to_number(item.get("withdrawal")), 2),
            "date": item.get("date") or "",
        } for item in spend_records[:700]]
        return {
            "points": [{
                "category": row["category"],
                "cluster": 0,
                "x": round(row["x"], 2),
                "y": row["y"],
                "size": round(row["size"], 2),
                "total_spend": round(row["total_spend"], 2),
                "avg_spend": round(row["avg_spend"], 2),
                "count": row["count"],
                "spend_share": round(row["spend_share"], 4),
            }],
            "transaction_points": transaction_points,
            "clusters": [{"cluster": 0, "label": "Only category", "count": 1, "total_spend": round(row["total_spend"], 2)}],
            "k": 1,
            "features": ["spend_share", "count", "avg_spend", "avg_balance"],
        }

    features = [[row["spend_share"], row["count"], row["avg_spend"], row["avg_balance"]] for row in rows]
    scaled = StandardScaler().fit_transform(features)
    k = min(4, max(2, len(rows)))
    labels = KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(scaled)

    cluster_totals: dict[int, dict] = {}
    points = []
    for row, label in zip(rows, labels):
        cluster = int(label)
        cluster_totals.setdefault(cluster, {"cluster": cluster, "count": 0, "total_spend": 0.0})
        cluster_totals[cluster]["count"] += 1
        cluster_totals[cluster]["total_spend"] += row["total_spend"]
        points.append({
            "category": row["category"],
            "cluster": cluster,
            "x": round(row["x"], 2),
            "y": row["y"],
            "size": round(row["size"], 2),
            "total_spend": round(row["total_spend"], 2),
            "avg_spend": round(row["avg_spend"], 2),
            "count": row["count"],
            "spend_share": round(row["spend_share"], 4),
        })

    clusters = sorted(cluster_totals.values(), key=lambda item: item["total_spend"], reverse=True)
    for index, cluster in enumerate(clusters, start=1):
        cluster["label"] = f"Cluster {index}"
        cluster["total_spend"] = round(cluster["total_spend"], 2)
    label_lookup = {cluster["cluster"]: cluster["label"] for cluster in clusters}
    for point in points:
        point["cluster_label"] = label_lookup.get(point["cluster"], f"Cluster {point['cluster'] + 1}")

    category_cluster = {point["category"]: point["cluster"] for point in points}
    cluster_positions = [(30, 42), (46, 68), (72, 40), (62, 70), (82, 62), (22, 65)]
    cluster_rank = {cluster["cluster"]: index for index, cluster in enumerate(clusters)}
    max_withdrawal = max((_to_number(item.get("withdrawal")) for item in spend_records), default=1) or 1
    transaction_points = []
    for item in spend_records[:900]:
        category = item.get("category") or "Other"
        cluster = category_cluster.get(category, 0)
        rank = cluster_rank.get(cluster, cluster) % len(cluster_positions)
        center_x, center_y = cluster_positions[rank]
        amount = _to_number(item.get("withdrawal"))
        seed_text = f"{item.get('date')}|{item.get('ref')}|{item.get('description')}|{amount}"
        digest = hashlib.sha256(seed_text.encode("utf-8", errors="ignore")).digest()
        jitter_x = ((digest[0] / 255) - 0.5) * 16
        jitter_y = ((digest[1] / 255) - 0.5) * 15
        amount_push = (amount / max_withdrawal) ** 0.35
        x = center_x + jitter_x + (amount_push * 7)
        y = center_y + jitter_y + (amount_push * 10)
        transaction_points.append({
            "x": round(max(8, min(94, x)), 2),
            "y": round(max(12, min(88, y)), 2),
            "cluster": cluster,
            "cluster_label": label_lookup.get(cluster, f"Cluster {cluster + 1}"),
            "category": category,
            "amount": round(amount, 2),
            "date": item.get("date") or "",
        })

    return {
        "points": sorted(points, key=lambda item: item["total_spend"], reverse=True),
        "transaction_points": transaction_points,
        "clusters": clusters,
        "k": k,
        "features": ["spend_share", "count", "avg_spend", "avg_balance", "transaction_pca"],
    }


def _df_from_vector_records(records: list[dict]) -> pd.DataFrame:
    if not records:
        return pd.DataFrame()
    rows = []
    for item in records:
        rows.append({
            "date": item.get("clean_date") or item.get("date") or "",
            "description": item.get("clean_description") or item.get("description") or item.get("raw") or "",
            "ref": item.get("clean_ref") or item.get("ref") or "",
            "withdrawal": _to_number(item.get("clean_debit")),
            "deposit": _to_number(item.get("clean_credit")),
            "balance": _to_number(item.get("clean_balance")),
            "category": item.get("category") or "Other",
        })
    return pd.DataFrame(rows)


def _public_statement(statement: dict | None) -> dict | None:
    if not statement:
        return None
    summary = statement.get("summary") if isinstance(statement.get("summary"), dict) else {}
    return {
        "id": statement.get("id"),
        "filename": statement.get("filename"),
        "row_count": statement.get("row_count") or 0,
        "selected": bool(statement.get("selected")),
        "created_at": statement.get("created_at"),
        "updated_at": statement.get("updated_at") or statement.get("created_at"),
        "summary": summary,
    }


def _duplicate_payload(statement: dict) -> dict:
    return {
        "error": "This statement already exists in My Statements.",
        "code": "duplicate_statement",
        "statement": _public_statement(statement),
        "message": f"{statement.get('filename') or 'This statement'} is already saved. Select it from My Statements to use it for analysis.",
    }


def _statement_data_needs_rebuild(df: pd.DataFrame) -> bool:
    required = {"clean_date", "clean_description", "unified_amount", "clean_balance"}
    return df.empty or not required.issubset(df.columns)


def _rebuild_saved_statement(statement: dict, user_id: int) -> tuple[pd.DataFrame, list[str], dict]:
    original_path = Path(str(statement.get("original_path") or ""))
    cleaned_csv_value = str(statement.get("cleaned_csv_path") or "").strip()
    if not original_path.exists() or not cleaned_csv_value:
        raise ValueError("The saved statement source file is missing. Please upload it again.")
    cleaned_csv = Path(cleaned_csv_value)

    repair_root = BASE_DIR / "tmp" / "statement-repair"
    repair_root.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="finone-", dir=repair_root))
    try:
        repair_source = temp_dir / original_path.name
        shutil.copyfile(original_path, repair_source)
        started = time.perf_counter()
        chunks, repaired_df = run_pipeline(str(temp_dir))
        if repaired_df.empty or not chunks:
            raise ValueError("FIN-ONE could not recover transactions from the saved statement.")
        cleaned_csv.parent.mkdir(parents=True, exist_ok=True)
        repaired_df.to_csv(cleaned_csv, index=False)
        old_summary = statement.get("summary") if isinstance(statement.get("summary"), dict) else {}
        summary = {
            **old_summary,
            "rows": len(repaired_df),
            "chunks": len(chunks),
            "preprocess_seconds": round(time.perf_counter() - started, 2),
            "parser_repaired": True,
        }
        updated = AUTH.update_statement_analysis(
            user_id,
            int(statement["id"]),
            len(repaired_df),
            str(cleaned_csv),
            summary,
        ) or {**statement, "row_count": len(repaired_df), "summary": summary}
        _log(f"Repaired saved statement {statement.get('id')} with {len(repaired_df)} transactions.")
        return repaired_df, chunks, updated
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _load_statement_to_state(statement: dict, user_id: int) -> pd.DataFrame:
    csv_path = Path(str(statement.get("cleaned_csv_path") or ""))
    if not csv_path.exists():
        raise ValueError("Selected statement data file is missing. Please upload it again.")
    df = pd.read_csv(csv_path)
    chunks = None
    if _statement_data_needs_rebuild(df):
        df, chunks, statement = _rebuild_saved_statement(statement, user_id)
    summary = statement.get("summary") if isinstance(statement.get("summary"), dict) else {}
    if chunks is None:
        chunks = df_to_text_chunks(df)
    try:
        store_transactions(
            chunks,
            processed_df=df,
            fingerprint=summary.get("fingerprint"),
            force=False,
        )
    except Exception:
        _log("Could not refresh vector data for the selected statement:\n" + traceback.format_exc())
    DATA_DIR.mkdir(exist_ok=True)
    try:
        shutil.copyfile(csv_path, CLEANED_CSV)
    except Exception:
        pass
    STATE.update({
        "processed": not df.empty,
        "processed_df": df,
        "fingerprint": summary.get("fingerprint"),
        "files": [statement.get("filename") or "statement"],
        "last_summary": {
            "rows": int(statement.get("row_count") or len(df)),
            **{k: v for k, v in summary.items() if k != "rows"},
        },
        "active_statement_id": int(statement["id"]),
        "active_user_id": int(user_id),
    })
    return df


def _ensure_selected_statement_loaded(user: dict | None, statement_id: int | None = None) -> pd.DataFrame:
    uid = _user_id(user)
    if statement_id is not None:
        requested = AUTH.get_statement(uid, int(statement_id))
        if not requested:
            raise ValueError("Selected statement was not found. Choose a saved statement again.")
        if STATE.get("active_user_id") != uid or int(STATE.get("active_statement_id") or 0) != int(statement_id):
            AUTH.select_statement(uid, int(statement_id))
            return _load_statement_to_state(requested, uid)
    current = STATE.get("processed_df")
    if (
        isinstance(current, pd.DataFrame)
        and not current.empty
        and STATE.get("active_user_id") == uid
        and STATE.get("active_statement_id") is not None
    ):
        return current
    selected = AUTH.selected_statement(uid)
    if selected:
        return _load_statement_to_state(selected, uid)
    return pd.DataFrame()


def _current_df(user: dict | None = None, statement_id: int | None = None) -> pd.DataFrame:
    uid = _user_id(user)
    if statement_id is not None:
        return _ensure_selected_statement_loaded(user, statement_id)
    if AUTH.selected_statement(uid):
        return _ensure_selected_statement_loaded(user)
    df = STATE.get("processed_df")
    if isinstance(df, pd.DataFrame) and not df.empty:
        return df
    if not STATE.get("processed") and not CLEANED_CSV.exists():
        return pd.DataFrame()
    if CLEANED_CSV.exists():
        try:
            return pd.read_csv(CLEANED_CSV)
        except Exception:
            pass
    try:
        records = get_all_transaction_records()
    except Exception:
        return pd.DataFrame()
    return _df_from_vector_records(records)


def _analytics_payload(df: pd.DataFrame | None = None, statement: dict | None = None) -> dict:
    df = df if df is not None else _current_df()
    records = _records_from_df(df)
    if not records:
        return {
            "processed": False,
            "row_count": 0,
            "transactions": [],
            "table": {"columns": [], "rows": []},
            "metrics": {},
            "categories": {},
            "category_clusters": {"points": [], "clusters": [], "k": 0, "features": []},
            "fraud_detection": {"summary": {"legitimate": 0, "warning": 0, "danger": 0}, "points": [], "features": []},
            "monthly": [],
            "statement": _public_statement(statement),
        }

    fraud_detection = _fraud_detection_payload(records)
    total_withdrawal = sum(item["withdrawal"] for item in records)
    total_deposit = sum(item["deposit"] for item in records)
    latest_balance = next((item["balance"] for item in reversed(records) if item["balance"] is not None), 0)
    categories = {}
    monthly = {}
    for item in records:
        categories[item["category"]] = categories.get(item["category"], 0) + item["withdrawal"]
        month = item["date"][:7] if item["date"] else "Unknown"
        monthly.setdefault(month, {"label": month, "withdrawals": 0, "deposits": 0})
        monthly[month]["withdrawals"] += item["withdrawal"]
        monthly[month]["deposits"] += item["deposit"]

    return {
        "processed": True,
        "row_count": len(records),
        "transactions": records,
        "table": _table_from_df(df),
        "metrics": {
            "latest_balance": latest_balance,
            "total_withdrawals": total_withdrawal,
            "total_deposits": total_deposit,
            "net_movement": total_deposit - total_withdrawal,
        },
        "categories": categories,
        "category_clusters": _category_cluster_payload(records),
        "fraud_detection": fraud_detection,
        "monthly": [monthly[key] for key in sorted(monthly)],
        "statement": _public_statement(statement),
    }


def _statement_dir(user_id: int, filename: str) -> Path:
    stem = Path(_safe_filename(filename)).stem[:48] or "statement"
    token = f"{int(time.time())}-{uuid.uuid4().hex[:8]}-{stem}"
    return USER_STATEMENTS_DIR / str(user_id) / token


def _files_content_fingerprint(files: list[tuple[str, bytes]]) -> str:
    digest = hashlib.sha256()
    for filename, content in sorted(files, key=lambda item: _safe_filename(item[0]).lower()):
        safe = _safe_filename(filename).lower()
        digest.update(safe.encode("utf-8", errors="ignore"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(content).digest())
    return digest.hexdigest()


def _process_files(files: list[tuple[str, bytes]], user: dict | None = None) -> dict:
    if not files:
        raise ValueError("No file uploaded.")

    user_id = _user_id(user)
    fingerprint = _files_content_fingerprint(files)
    duplicate = AUTH.find_statement_by_fingerprint(user_id, fingerprint)
    if duplicate:
        raise FileExistsError(json.dumps(_duplicate_payload(duplicate)))

    saved = []
    statement_dir = _statement_dir(user_id, files[0][0])
    statement_dir.mkdir(parents=True, exist_ok=True)
    for filename, content in files:
        safe = _safe_filename(filename)
        ext = Path(safe).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported file type: {safe}")
        target = statement_dir / safe
        target.write_bytes(content)
        saved.append(safe)

    start = time.perf_counter()
    reset_vector_store()
    chunks, processed_df = run_pipeline(str(statement_dir))
    preprocess_seconds = time.perf_counter() - start
    if not chunks:
        raise ValueError("No transactions found in the uploaded statement.")

    start = time.perf_counter()
    vector_updated = store_transactions(chunks, processed_df=processed_df, fingerprint=fingerprint, force=True)
    vector_seconds = time.perf_counter() - start

    cleaned_csv = statement_dir / "cleaned_transactions.csv"
    processed_df.to_csv(cleaned_csv, index=False)
    DATA_DIR.mkdir(exist_ok=True)
    processed_df.to_csv(CLEANED_CSV, index=False)
    summary = {
        "rows": len(processed_df),
        "chunks": len(chunks),
        "preprocess_seconds": round(preprocess_seconds, 2),
        "vector_seconds": round(vector_seconds, 2),
        "vector_updated": vector_updated,
        "fingerprint": fingerprint,
    }
    statement = AUTH.create_statement(
        user_id,
        ", ".join(saved),
        len(processed_df),
        str(statement_dir),
        str(statement_dir / saved[0]),
        str(cleaned_csv),
        summary,
        select=True,
    )
    STATE.update({
        "processed": True,
        "processed_df": processed_df,
        "fingerprint": fingerprint,
        "files": saved,
        "last_summary": summary,
        "active_statement_id": statement.get("id"),
        "active_user_id": user_id,
    })

    payload = _analytics_payload(processed_df, statement)
    payload.update({
        "files": saved,
        "summary": STATE["last_summary"],
        "statement": _public_statement(statement),
        "message": f"Processed {len(chunks)} transactions from {', '.join(saved)}.",
    })
    return payload


def _reset_all_data():
    _reset_data_folder()
    try:
        reset_vector_store()
    except Exception:
        pass
    _clear_runtime_state()


def _statements_payload(user: dict | None) -> dict:
    uid = _user_id(user)
    statements = AUTH.list_statements(uid)
    selected = next((item for item in statements if item.get("selected")), None)
    return {
        "statements": [_public_statement(item) for item in statements],
        "active_statement": _public_statement(selected),
    }


class FinOneHandler(SimpleHTTPRequestHandler):
    server_version = "FINONE/1.0"

    def log_message(self, format, *args):
        try:
            _log("%s - %s" % (self.address_string(), format % args))
        except Exception:
            pass

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Filename, X-Auth-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def do_DELETE(self):
        parsed = urlparse(self.path)
        try:
            if parsed.path.startswith("/api/chats/"):
                user = _auth_user(self)
                if not user:
                    _send_json(self, {"error": "Login is required."}, 401)
                    return
                session_id = parsed.path.rsplit("/", 1)[-1]
                if not session_id.isdigit():
                    _send_json(self, {"error": "Chat session id is required."}, 400)
                    return
                deleted = AUTH.delete_chat_session(int(user["id"]), int(session_id))
                _send_json(self, {"ok": deleted})
                return
            if parsed.path.startswith("/api/statements/"):
                user = _auth_user(self)
                uid = _user_id(user)
                statement_id = parsed.path.rsplit("/", 1)[-1]
                if not str(statement_id).isdigit():
                    _send_json(self, {"error": "Statement id is required."}, 400)
                    return
                deleted = AUTH.delete_statement(uid, int(statement_id))
                if not deleted:
                    _send_json(self, {"error": "Statement was not found."}, 404)
                    return
                try:
                    storage_dir = deleted.get("storage_dir")
                    if storage_dir:
                        shutil.rmtree(Path(storage_dir), ignore_errors=True)
                except Exception:
                    pass
                if STATE.get("active_user_id") == uid and int(STATE.get("active_statement_id") or 0) == int(statement_id):
                    _clear_runtime_state()
                _send_json(self, {"ok": True, "deleted": _public_statement(deleted)})
                return
            _send_json(self, {"error": "Not found"}, 404)
        except Exception as exc:
            _log(traceback.format_exc())
            _send_json(self, {"error": str(exc), "trace": traceback.format_exc()}, 500)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/api/status":
                user = _auth_user(self)
                statement = AUTH.selected_statement(_user_id(user))
                _send_json(self, {
                    "ok": True,
                    "processed": STATE["processed"],
                    "summary": STATE["last_summary"],
                    "active_statement": _public_statement(statement),
                })
            elif path == "/api/config":
                _send_json(self, {"google_client_id": os.getenv("GOOGLE_CLIENT_ID", "").strip()})
            elif path == "/api/transactions":
                user = _auth_user(self)
                df = _current_df(user)
                _send_json(self, {"transactions": _analytics_payload(df)["transactions"]})
            elif path == "/api/analytics":
                user = _auth_user(self)
                df = _current_df(user)
                statement = AUTH.selected_statement(_user_id(user))
                _send_json(self, _analytics_payload(df, statement))
            elif path == "/api/statements":
                _send_json(self, _statements_payload(_auth_user(self)))
            elif path == "/api/auth/me":
                user = _auth_user(self)
                _send_json(self, {"authenticated": bool(user), "user": user})
            elif path == "/api/chats":
                user = _auth_user(self)
                if not user:
                    _send_json(self, {"sessions": []})
                    return
                _send_json(self, {"sessions": AUTH.list_chat_sessions(int(user["id"]))})
            elif path == "/api/users/nickname":
                query = dict(item.split("=", 1) for item in parsed.query.split("&") if "=" in item)
                nickname = unquote(query.get("nickname", "")).strip()
                user = _auth_user(self)
                _send_json(self, {"available": bool(nickname) and AUTH.nickname_available(nickname, int(user["id"]) if user else None)})
            elif path == "/api/cleaned.csv":
                self._send_cleaned_csv(_auth_user(self))
            elif path in {"/", "/index.html"}:
                self._send_static(FRONTEND_DIR / "index.html")
            else:
                self._send_static(FRONTEND_DIR / path.lstrip("/"))
        except Exception as exc:
            _log(traceback.format_exc())
            _send_json(self, {"error": str(exc), "trace": traceback.format_exc()}, 500)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/process":
                files = _read_uploaded_files(self)
                _send_json(self, _process_files(files, _auth_user(self)))
            elif parsed.path == "/api/statements":
                files = _read_uploaded_files(self)
                _send_json(self, _process_files(files, _auth_user(self)))
            elif parsed.path == "/api/statements/select":
                user = _auth_user(self)
                uid = _user_id(user)
                payload = _read_json_body(self)
                statement_id = payload.get("statement_id") or payload.get("id")
                if not str(statement_id).isdigit():
                    _send_json(self, {"error": "statement_id is required."}, 400)
                    return
                statement = AUTH.select_statement(uid, int(statement_id))
                if not statement:
                    _send_json(self, {"error": "Statement was not found."}, 404)
                    return
                df = _load_statement_to_state(statement, uid)
                response = _analytics_payload(df, statement)
                response.update({
                    "statement": _public_statement(statement),
                    "message": f"Selected {statement.get('filename')}.",
                })
                _send_json(self, response)
            elif parsed.path == "/api/reset":
                _reset_all_data()
                _send_json(self, {"ok": True, "message": "Current runtime cache cleared. Saved statements were kept."})
            elif parsed.path == "/api/auth/email":
                payload = _read_json_body(self)
                email = str(payload.get("email", "")).strip()
                password = str(payload.get("password", ""))
                if not email or not password:
                    _send_json(self, {"error": "Email and password are required."}, 400)
                    return
                _send_json(self, AUTH.login_email(email, password))
            elif parsed.path == "/api/auth/signup":
                payload = _read_json_body(self)
                email = str(payload.get("email", "")).strip()
                password = str(payload.get("password", ""))
                confirm_password = str(payload.get("confirm_password", ""))
                if not email or not password:
                    _send_json(self, {"error": "Email and password are required."}, 400)
                    return
                if password != confirm_password:
                    _send_json(self, {"error": "Passwords do not match."}, 400)
                    return
                _send_json(self, AUTH.signup_email(email, password))
            elif parsed.path == "/api/auth/google":
                payload = _read_json_body(self)
                credential = str(payload.get("credential", "")).strip()
                mode = str(payload.get("mode", "login")).strip().lower()
                if mode not in {"login", "signup"}:
                    _send_json(self, {"error": "Google auth mode must be login or signup."}, 400)
                    return
                if not credential:
                    _send_json(self, {"error": "Google credential is required."}, 400)
                    return
                _send_json(self, AUTH.auth_google(credential, mode))
            elif parsed.path == "/api/users/nickname":
                user = _auth_user(self)
                if not user:
                    _send_json(self, {"error": "Login is required."}, 401)
                    return
                payload = _read_json_body(self)
                updated = AUTH.set_nickname(int(user["id"]), str(payload.get("nickname", "")))
                _send_json(self, {"user": updated})
            elif parsed.path == "/api/chats":
                user = _auth_user(self)
                if not user:
                    _send_json(self, {"error": "Login is required."}, 401)
                    return
                payload = _read_json_body(self)
                session = AUTH.upsert_chat_session(
                    int(user["id"]),
                    str(payload.get("title", "New conversation")),
                    int(payload["id"]) if str(payload.get("id", "")).isdigit() else None,
                )
                _send_json(self, {"session": session})
            elif parsed.path == "/api/chats/sync":
                user = _auth_user(self)
                if not user:
                    _send_json(self, {"error": "Login is required."}, 401)
                    return
                payload = _read_json_body(self)
                session = AUTH.replace_chat_messages(
                    int(user["id"]),
                    int(payload["id"]) if str(payload.get("id", "")).isdigit() else None,
                    str(payload.get("title", "New conversation")),
                    payload.get("messages") if isinstance(payload.get("messages"), list) else [],
                )
                _send_json(self, {"session": session})
            elif parsed.path == "/api/ask":
                user = _auth_user(self)
                payload = _read_json_body(self)
                question = str(payload.get("question", "")).strip()
                statement_id = payload.get("statement_id")
                previous_question = str(payload.get("previous_question", "")).strip()
                if not question:
                    _send_json(self, {"error": "Question is required."}, 400)
                    return
                if _question_flags(question).get("greeting"):
                    _send_json(self, {
                        "answer": (
                            "**Answer**\n"
                            "Hi, I am ready. Ask me about your spends, deposits, balances, categories, merchants, monthly trends, or investment capacity."
                        ),
                        "transactions": [],
                        "model_used": "FIN-ONE assistant",
                    })
                    return
                intent = classify_finance_query(question)
                df = pd.DataFrame()
                if intent not in GENERAL_QUERY_INTENTS:
                    try:
                        df = _current_df(user, int(statement_id) if str(statement_id).isdigit() else None)
                    except ValueError:
                        if intent == "personalized_finance_advice":
                            df = pd.DataFrame()
                        else:
                            _send_json(self, {
                                "answer": "The selected statement is not available for this account. Please select a saved statement in My Statements or upload a new one before asking about personal transactions.",
                                "transactions": [],
                                "model_used": "none",
                                "intent": intent,
                                "needs_statement": True,
                            })
                            return
                if intent in STATEMENT_QUERY_INTENTS and df.empty:
                    _send_json(self, {
                        "answer": "Please upload or select a bank statement first so I can answer this personal transaction question accurately.",
                        "transactions": [],
                        "model_used": "none",
                        "intent": intent,
                        "needs_statement": True,
                    })
                    return
                result = ask_chatbot(question, transaction_data=df, previous_question=previous_question)
                _send_json(self, result)
            else:
                _send_json(self, {"error": "Not found"}, 404)
        except FileExistsError as exc:
            try:
                payload = json.loads(str(exc))
            except Exception:
                payload = {"error": str(exc), "code": "duplicate_statement"}
            _send_json(self, payload, 409)
        except Exception as exc:
            _log(traceback.format_exc())
            _send_json(self, {"error": str(exc), "trace": traceback.format_exc()}, 500)

    def _send_static(self, path: Path):
        path = path.resolve()
        if not str(path).startswith(str(FRONTEND_DIR.resolve())) or not path.exists() or not path.is_file():
            _send_json(self, {"error": "Not found"}, 404)
            return
        content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        content = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_cleaned_csv(self, user: dict | None = None):
        if user is not None:
            _current_df(user)
        if not CLEANED_CSV.exists():
            df = _current_df(user)
            if df.empty:
                self.send_response(404)
                self.end_headers()
                return
            df.to_csv(CLEANED_CSV, index=False)
        content = CLEANED_CSV.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="fin-one-cleaned-data.csv"')
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def run(host: str = "127.0.0.1", port: int = 8000):
    os.chdir(BASE_DIR)
    DATA_DIR.mkdir(exist_ok=True)
    USER_STATEMENTS_DIR.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((host, port), FinOneHandler)
    _log(f"FIN-ONE API running at http://{host}:{port}")
    _log(f"Open http://{host}:{port}/ in your browser")
    server.serve_forever()


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.getenv("PORT", "8000"))
    run(host=host, port=port)
