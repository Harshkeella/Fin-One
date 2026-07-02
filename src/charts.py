import re

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def _empty_chart(title: str):
    fig = go.Figure()
    fig.update_layout(
        title=title,
        height=420,
        xaxis={"visible": False},
        yaxis={"visible": False},
        annotations=[
            {
                "text": "No chartable transaction data found",
                "xref": "paper",
                "yref": "paper",
                "x": 0.5,
                "y": 0.5,
                "showarrow": False,
            }
        ],
    )
    return fig


def _amount_from_chunk(text: str) -> float:
    match = re.search(r"Amount:\s*[^\d\-+]*([\d,]+(?:\.\d+)?)\s*\((Debit|Credit)\)", text)
    if match:
        amount = float(match.group(1).replace(",", ""))
        return -amount if match.group(2) == "Debit" else amount

    match = re.search(r"[-+]?\d[\d,]*(?:\.\d+)?", text)
    return float(match.group(0).replace(",", "")) if match else 0.0


def _field_from_chunk(text: str, field: str) -> str:
    match = re.search(rf"{re.escape(field)}:\s*([^|]+)", text)
    return match.group(1).strip() if match else ""


def normalize_transactions(data) -> pd.DataFrame:
    """Return a chart-ready transaction DataFrame from a DataFrame or records."""
    if data is None:
        return pd.DataFrame()

    if isinstance(data, pd.DataFrame):
        df = data.copy()
    else:
        rows = []
        for item in data:
            if isinstance(item, dict):
                row = dict(item)
                raw = row.get("raw", "")
            else:
                raw = str(item)
                row = {"raw": raw}

            row.setdefault("clean_date", _field_from_chunk(raw, "Date"))
            row.setdefault("clean_description", _field_from_chunk(raw, "Description"))
            row.setdefault("category", _field_from_chunk(raw, "Category") or "Other")
            row.setdefault("unified_amount", _amount_from_chunk(raw))
            balance = _field_from_chunk(raw, "Balance")
            if balance and "clean_balance" not in row:
                row["clean_balance"] = re.sub(r"[^\d.\-+]", "", balance)
            rows.append(row)
        df = pd.DataFrame(rows)

    if df.empty:
        return df

    if "clean_description" not in df.columns and "description" in df.columns:
        df["clean_description"] = df["description"]
    if "clean_description" not in df.columns:
        df["clean_description"] = "Unknown"
    if "category" not in df.columns:
        df["category"] = "Other"
    if "clean_balance" not in df.columns:
        df["clean_balance"] = pd.NA
    if "clean_date" not in df.columns:
        df["clean_date"] = pd.NA
    if "unified_amount" not in df.columns:
        debit_source = df["clean_debit"] if "clean_debit" in df.columns else pd.Series(0, index=df.index)
        credit_source = df["clean_credit"] if "clean_credit" in df.columns else pd.Series(0, index=df.index)
        debit = pd.to_numeric(debit_source, errors="coerce").fillna(0.0)
        credit = pd.to_numeric(credit_source, errors="coerce").fillna(0.0)
        df["unified_amount"] = credit - debit

    df["clean_date"] = pd.to_datetime(df.get("clean_date"), errors="coerce")
    df["unified_amount"] = pd.to_numeric(df.get("unified_amount"), errors="coerce").fillna(0.0)
    df["clean_balance"] = pd.to_numeric(df.get("clean_balance"), errors="coerce")
    df["clean_description"] = df["clean_description"].fillna("Unknown").astype(str)
    df["category"] = df["category"].fillna("Other").astype(str)
    df["txn_type"] = df["unified_amount"].apply(
        lambda value: "Credit" if value > 0 else ("Debit" if value < 0 else "Zero")
    )
    df["abs_amount"] = df["unified_amount"].abs()
    df["month_period"] = df["clean_date"].dt.to_period("M").astype(str)
    df.loc[df["month_period"] == "NaT", "month_period"] = "Unknown"
    return df


def donut_chart(data):
    """Spending breakdown by category."""
    df = normalize_transactions(data)
    debits = df[df["unified_amount"] < 0].copy() if not df.empty else df
    if debits.empty:
        return _empty_chart("Spending by category")

    cat_totals = (
        debits.groupby("category", as_index=False)["abs_amount"]
        .sum()
        .sort_values("abs_amount", ascending=False)
    )

    fig = px.pie(
        cat_totals,
        values="abs_amount",
        names="category",
        hole=0.48,
        title="Spending by category",
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(height=440, legend_title_text="Category")
    return fig


def bar_chart_monthly(data):
    """Monthly spending bar chart."""
    df = normalize_transactions(data)
    debits = df[(df["unified_amount"] < 0) & (df["month_period"] != "Unknown")] if not df.empty else df
    if debits.empty:
        return _empty_chart("Monthly spending")

    monthly = (
        debits.groupby("month_period", as_index=False)["abs_amount"]
        .sum()
        .sort_values("month_period")
        .rename(columns={"month_period": "Month", "abs_amount": "Total Spent"})
    )

    fig = px.bar(
        monthly,
        x="Month",
        y="Total Spent",
        title="Monthly spending",
        text="Total Spent",
        color_discrete_sequence=["#2F6F73"],
    )
    fig.update_traces(texttemplate="₹%{text:,.0f}", textposition="outside")
    fig.update_layout(height=420, showlegend=False, yaxis_title="Spent")
    return fig


def line_chart_balance(data):
    """Actual balance when available, otherwise cumulative transaction value."""
    df = normalize_transactions(data)
    df = df[df["clean_date"].notna()].sort_values("clean_date") if not df.empty else df
    if df.empty:
        return _empty_chart("Balance over time")

    y_col = "clean_balance"
    title = "Balance over time"
    if df["clean_balance"].notna().sum() < 2:
        y_col = "running_total"
        title = "Cumulative transaction flow"
        df[y_col] = df["unified_amount"].cumsum()

    fig = px.line(df, x="clean_date", y=y_col, title=title, markers=True)
    fig.update_traces(line_color="#2F6F73", marker_color="#2F6F73")
    fig.update_layout(height=420, xaxis_title="Date", yaxis_title="Amount")
    return fig


def top_merchants_bar(data, top_n: int = 10):
    """Top merchants by spend."""
    df = normalize_transactions(data)
    debits = df[df["unified_amount"] < 0].copy() if not df.empty else df
    if debits.empty:
        return _empty_chart("Top merchants by spend")

    merchant_totals = (
        debits.groupby("clean_description", as_index=False)["abs_amount"]
        .sum()
        .nlargest(top_n, "abs_amount")
        .sort_values("abs_amount")
        .rename(columns={"clean_description": "Merchant", "abs_amount": "Amount"})
    )

    fig = px.bar(
        merchant_totals,
        x="Amount",
        y="Merchant",
        orientation="h",
        title=f"Top {top_n} merchants by spend",
        text="Amount",
        color_discrete_sequence=["#8A5A44"],
    )
    fig.update_traces(texttemplate="₹%{text:,.0f}", textposition="outside")
    fig.update_layout(height=460, yaxis_title="")
    return fig


def income_vs_expense(data):
    """Income vs expenses grouped by month."""
    df = normalize_transactions(data)
    df = df[(df["unified_amount"] != 0) & (df["month_period"] != "Unknown")] if not df.empty else df
    if df.empty:
        return _empty_chart("Income vs expenses")

    df["Type"] = df["unified_amount"].apply(lambda value: "Income" if value > 0 else "Expense")
    summary = (
        df.groupby(["month_period", "Type"], as_index=False)["abs_amount"]
        .sum()
        .rename(columns={"month_period": "Month", "abs_amount": "Amount"})
        .sort_values("Month")
    )

    fig = px.bar(
        summary,
        x="Month",
        y="Amount",
        color="Type",
        barmode="group",
        title="Income vs expenses by month",
        color_discrete_map={"Income": "#237A57", "Expense": "#B85450"},
    )
    fig.update_layout(height=420, yaxis_title="Amount")
    return fig
