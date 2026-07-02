import streamlit as st
import sys
import os
import pandas as pd
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))

from src.data_processor import get_data_fingerprint, run_pipeline
from src.vector_store import (
    get_all_transaction_records,
    reset_vector_store,
    store_transactions,
)
from src.chatbot import ask_chatbot
from src.charts import (
    donut_chart, bar_chart_monthly, line_chart_balance,
    top_merchants_bar, income_vs_expense
)

st.set_page_config(
    page_title="Bank Statement Chatbot",
    page_icon="💳",
    layout="wide"
)


@st.cache_data(show_spinner=False)
def cached_run_pipeline(data_folder: str, fingerprint: str):
    return run_pipeline(data_folder)


def reset_app_data_state():
    reset_vector_store()
    cached_run_pipeline.clear()
    st.session_state["processed"] = False
    st.session_state["processed_df"] = pd.DataFrame()
    st.session_state["data_fingerprint"] = None


def reset_data_folder(data_folder: str = "data"):
    supported = {".pdf", ".csv", ".xlsx", ".xls"}
    Path(data_folder).mkdir(exist_ok=True)
    for path in Path(data_folder).iterdir():
        if path.is_file() and path.suffix.lower() in supported:
            path.unlink()

st.title("💳 Bank Statement Chatbot")
st.caption("Upload PDF, CSV, or Excel bank statements — ask anything about your finances.")

# ── Sidebar ───────────────────────────────────────────────────
with st.sidebar:
    st.header("📂 Upload Statements")
    st.markdown("**Supported formats:** PDF, CSV, XLSX, XLS")

    uploaded_files = st.file_uploader(
        "Upload your bank statements",
        type=["pdf", "csv", "xlsx", "xls"],
        accept_multiple_files=True
    )

    if uploaded_files:
        upload_signature = tuple(
            sorted((uploaded_file.name, uploaded_file.size) for uploaded_file in uploaded_files)
        )
        if st.session_state.get("upload_signature") != upload_signature:
            reset_data_folder("data")
            reset_app_data_state()
            st.session_state["upload_signature"] = upload_signature

        saved = []
        for uploaded_file in uploaded_files:
            save_path = os.path.join("data", uploaded_file.name)
            with open(save_path, "wb") as f:
                f.write(uploaded_file.read())
            saved.append(uploaded_file.name)

        for name in saved:
            ext = os.path.splitext(name)[1].upper()
            icon = {"PDF": "📄", "CSV": "📊", ".XLSX": "📗", ".XLS": "📗"}.get(ext, "📁")
            st.success(f"{icon} {name}")

    st.divider()

    if st.button("⚙️ Process Statements", type="primary", use_container_width=True):
        with st.spinner("Running ML processing pipeline..."):
            fingerprint = get_data_fingerprint("data")
            start = time.perf_counter()
            chunks, processed_df = cached_run_pipeline("data", fingerprint)
            preprocess_seconds = time.perf_counter() - start
            if chunks:
                start = time.perf_counter()
                vector_updated = store_transactions(
                    chunks,
                    processed_df=processed_df,
                    fingerprint=fingerprint,
                    force=True,
                )
                vector_seconds = time.perf_counter() - start
                st.session_state["processed"] = True
                st.session_state["processed_df"] = processed_df
                st.session_state["data_fingerprint"] = fingerprint
                vector_status = "updated" if vector_updated else "already current"
                st.success(
                    f"✅ {len(chunks)} transactions processed. "
                    f"Preprocessing: {preprocess_seconds:.1f}s · Vector store: {vector_status} in {vector_seconds:.1f}s"
                )

                # Show pipeline summary
                st.markdown("**Pipeline summary:**")
                st.markdown(f"- Rows loaded: `{len(processed_df)}`")
                if "category" in processed_df.columns:
                    st.markdown(f"- Categories found: `{processed_df['category'].nunique()}`")
                if "clean_date" in processed_df.columns:
                    valid_dates = processed_df["clean_date"].dropna()
                    if len(valid_dates):
                        st.markdown(f"- Date range: `{valid_dates.min().date()}` → `{valid_dates.max().date()}`")
                if "unified_amount" in processed_df.columns:
                    total_debit  = processed_df[processed_df["unified_amount"] < 0]["unified_amount"].sum()
                    total_credit = processed_df[processed_df["unified_amount"] > 0]["unified_amount"].sum()
                    st.markdown(f"- Total debits: `₹{abs(total_debit):,.0f}`")
                    st.markdown(f"- Total credits: `₹{total_credit:,.0f}`")
            else:
                st.error("No transactions found. Check your files.")

    st.divider()
    st.markdown("**Model:** Free LLM via OpenRouter")
    st.markdown("**Embeddings:** ChromaDB built-in")
    st.markdown("**ML:** scikit-learn pipeline")


# ── Tabs ──────────────────────────────────────────────────────
tab1, tab2, tab3 = st.tabs(["💬 Chat", "📊 Charts", "🔬 Data Explorer"])


# ── Tab 1: Chat ───────────────────────────────────────────────
with tab1:
    st.subheader("Ask about your transactions")

    st.markdown("**Try asking:**")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        if st.button("🍔 Food spending"):
            st.session_state["question"] = "How much did I spend on food and dining?"
    with col2:
        if st.button("📈 Top expenses"):
            st.session_state["question"] = "What are my top 5 biggest expenses?"
    with col3:
        if st.button("📅 Monthly summary"):
            st.session_state["question"] = "Give me a monthly summary of my spending"
    with col4:
        if st.button("💰 Savings analysis"):
            st.session_state["question"] = "How much did I save this month?"

    question = st.text_input(
        "Your question:",
        value=st.session_state.get("question", ""),
        placeholder="e.g. How much did I spend on Swiggy last month?"
    )

    if st.button("Ask ➤", type="primary") and question:
        with st.spinner("Searching transactions and generating answer..."):
            transaction_data = st.session_state.get("processed_df", pd.DataFrame())
            if transaction_data.empty:
                transaction_data = get_all_transaction_records()
            result = ask_chatbot(question, transaction_data=transaction_data)

        st.markdown("### 🤖 Answer")
        st.markdown(result["answer"])
        st.caption(f"Answered by: `{result.get('model_used', 'unknown')}`")

        with st.expander("📋 Transactions used to answer"):
            for txn in result["transactions"]:
                st.text(txn)

        chart_data = st.session_state.get("processed_df", pd.DataFrame())
        if chart_data.empty:
            chart_data = get_all_transaction_records()
        if len(chart_data):
            st.markdown("### 📊 Relevant chart")
            q_lower = question.lower()
            if any(w in q_lower for w in ["category", "breakdown", "type", "kind", "where"]):
                st.plotly_chart(donut_chart(chart_data), use_container_width=True, key="chat_donut")
            elif any(w in q_lower for w in ["month", "monthly", "trend", "over time"]):
                st.plotly_chart(bar_chart_monthly(chart_data), use_container_width=True, key="chat_bar")
            elif any(w in q_lower for w in ["balance", "savings", "running"]):
                st.plotly_chart(line_chart_balance(chart_data), use_container_width=True, key="chat_line")
            elif any(w in q_lower for w in ["merchant", "shop", "store", "top", "most"]):
                st.plotly_chart(top_merchants_bar(chart_data), use_container_width=True, key="chat_merchant")
            else:
                st.plotly_chart(donut_chart(chart_data), use_container_width=True, key="chat_donut_default")


# ── Tab 2: Charts ─────────────────────────────────────────────
with tab2:
    st.subheader("Visual overview of your finances")
    chart_data = st.session_state.get("processed_df", pd.DataFrame())
    if chart_data.empty:
        chart_data = get_all_transaction_records()

    if not len(chart_data):
        st.info("⬅️ Process your bank statements first using the sidebar.")
    else:
        col1, col2 = st.columns(2)
        with col1:
            st.plotly_chart(donut_chart(chart_data), use_container_width=True, key="dash_donut")
        with col2:
            st.plotly_chart(bar_chart_monthly(chart_data), use_container_width=True, key="dash_bar")

        st.plotly_chart(line_chart_balance(chart_data), use_container_width=True, key="dash_line")

        col3, col4 = st.columns(2)
        with col3:
            st.plotly_chart(top_merchants_bar(chart_data), use_container_width=True, key="dash_merchants")
        with col4:
            st.plotly_chart(income_vs_expense(chart_data), use_container_width=True, key="dash_income")


# ── Tab 3: Data Explorer ──────────────────────────────────────
with tab3:
    st.subheader("🔬 Processed data explorer")

    processed_df = st.session_state.get("processed_df", pd.DataFrame())

    if processed_df.empty:
        st.info("⬅️ Process your bank statements first to explore the cleaned data.")
    else:
        # Stats row
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total Rows", len(processed_df))
        with col2:
            if "unified_amount" in processed_df.columns:
                total = processed_df[processed_df["unified_amount"] < 0]["unified_amount"].sum()
                st.metric("Total Spent", f"₹{abs(total):,.0f}")
        with col3:
            if "unified_amount" in processed_df.columns:
                total = processed_df[processed_df["unified_amount"] > 0]["unified_amount"].sum()
                st.metric("Total Income", f"₹{total:,.0f}")
        with col4:
            if "category" in processed_df.columns:
                st.metric("Categories", processed_df["category"].nunique())

        st.divider()

        # Column filter
        st.markdown("**Filter columns to display:**")
        priority_cols = [c for c in [
            "Date", "Description", "Chq/Ref. No.", "Withdrawal (Dr.)",
            "Deposit (Cr.)", "Balance",
            "clean_date", "clean_description", "clean_debit", "clean_credit",
            "unified_amount", "clean_balance", "category", "txn_type",
            "is_weekend", "is_high_value", "month",
            "amount_standardized", "balance_normalized",
            "category_encoded", "rolling_7d_spend"
        ] if c in processed_df.columns]
        all_display_cols = priority_cols + [c for c in processed_df.columns if c not in priority_cols]

        selected_cols = st.multiselect(
            "Select columns",
            options=all_display_cols,
            default=all_display_cols
        )

        if selected_cols:
            display_df = processed_df[selected_cols].copy()

            # Format date
            if "clean_date" in display_df.columns:
                display_df["clean_date"] = pd.to_datetime(
                    display_df["clean_date"], errors="coerce"
                ).dt.strftime("%d %b %Y")

            # Round floats
            float_cols = display_df.select_dtypes(include="float").columns
            display_df[float_cols] = display_df[float_cols].round(2)

            # Category filter
            if "category" in display_df.columns:
                cats = ["All"] + sorted(display_df["category"].dropna().unique().tolist())
                selected_cat = st.selectbox("Filter by category", cats)
                if selected_cat != "All":
                    display_df = display_df[display_df["category"] == selected_cat]

            # Txn type filter
            if "txn_type" in display_df.columns:
                types = ["All", "Debit", "Credit"]
                selected_type = st.selectbox("Filter by type", types)
                if selected_type != "All":
                    display_df = display_df[display_df["txn_type"] == selected_type]

            st.dataframe(display_df, use_container_width=True, height=450)
            st.caption(f"Showing {len(display_df)} rows")

            # Download button
            csv = display_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="⬇️ Download processed data as CSV",
                data=csv,
                file_name="processed_transactions.csv",
                mime="text/csv"
            )

        # ML features summary
        st.divider()
        st.markdown("**🤖 ML features applied:**")
        ml_features = {
            "SimpleImputer (median)":  "Fills missing amounts with median value",
            "StandardScaler":          "amount_standardized — zero mean, unit variance",
            "MinMaxScaler":            "balance_normalized — scaled to [0, 1]",
            "LabelEncoder":            "category_encoded, txn_type_encoded — numeric labels",
            "OneHotEncoder":           "cat_* columns — binary flags per category",
            "Date Engineering":        "day_of_week, month, quarter, is_weekend, week_number",
            "Enrichment":              "rolling_7d_spend, cumulative_amount, is_high_value",
        }
        for feature, desc in ml_features.items():
            applied = any(
                kw in processed_df.columns
                for kw in [
                    "amount_standardized", "balance_normalized",
                    "category_encoded", "cat_", "day_of_week",
                    "rolling_7d_spend"
                ]
            )
            icon = "✅" if applied else "⏳"
            st.markdown(f"{icon} **{feature}** — {desc}")

