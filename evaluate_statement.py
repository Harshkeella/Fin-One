from src.chatbot import ask_chatbot
from src.data_processor import run_pipeline


DATA_FOLDER = "tmp_statement_test"

EXPECTED = {
    "rows": 859,
    "withdrawal_total": 289714.01,
    "deposit_total": 287450.00,
    "withdrawal_count": 595,
    "deposit_count": 264,
}

QUESTIONS = [
    "total withdrawal column",
    "total deposit column",
    "How much was withdrawn and deposited?",
    "monthly summary of withdrawals and deposits",
    "what is my balance range?",
    "average withdrawal and deposit",
    "how many withdrawals and deposits?",
    "top 5 biggest withdrawals",
    "category breakdown",
    "UPI Nazibur total",
    "Juber Khan withdrawals",
    "what was my bank balance at the end of april 2025",
    "uber rides spending",
    "myjio recharge total",
    "jio transactions",
    "show all jio transactions with proof",
    "show payments to bajaj finance",
    "list ITVEDANT payments",
]


def approx_equal(actual, expected, tolerance=0.01):
    return abs(float(actual) - float(expected)) <= tolerance


def main():
    chunks, df = run_pipeline(DATA_FOLDER)

    withdrawal_total = df["clean_debit"].sum()
    deposit_total = df["clean_credit"].sum()
    withdrawal_count = int(df["clean_debit"].fillna(0).gt(0).sum())
    deposit_count = int(df["clean_credit"].fillna(0).gt(0).sum())

    checks = [
        ("rows", len(df) == EXPECTED["rows"]),
        ("chunks", len(chunks) == EXPECTED["rows"]),
        ("withdrawal_total", approx_equal(withdrawal_total, EXPECTED["withdrawal_total"])),
        ("deposit_total", approx_equal(deposit_total, EXPECTED["deposit_total"])),
        ("withdrawal_count", withdrawal_count == EXPECTED["withdrawal_count"]),
        ("deposit_count", deposit_count == EXPECTED["deposit_count"]),
    ]

    print("\nAnalytics regression checks")
    for name, passed in checks:
        print(f"{'PASS' if passed else 'FAIL'} {name}")

    print("\nQuestion samples")
    jio_result = ask_chatbot("jio transactions", transaction_data=df)
    jio_answer = jio_result["answer"]
    jio_checks = [
        ("jio_match_count", "Matched transactions: 21" in jio_answer),
        ("jio_total", "Withdrawal (Dr.) column total: ₹5,375.00" in jio_answer),
    ]
    for name, passed in jio_checks:
        checks.append((name, passed))
        print(f"{'PASS' if passed else 'FAIL'} {name}")

    for question in QUESTIONS:
        result = ask_chatbot(question, transaction_data=df)
        answer = result["answer"].replace("\n", " | ")
        print(f"\nQ: {question}")
        print(f"Model: {result['model_used']}")
        print(answer[:800])

    if not all(passed for _, passed in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
