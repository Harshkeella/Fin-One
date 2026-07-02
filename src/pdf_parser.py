import pdfplumber
import pandas as pd
import re
import os

def extract_transactions(pdf_path: str) -> pd.DataFrame:
    """
    Opens a bank statement PDF and extracts all transactions
    into a clean pandas DataFrame.
    """
    transactions = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            # Extract tables from each page
            tables = page.extract_tables()
            for table in tables:
                for row in table:
                    # Skip empty rows or header rows
                    if not row or all(cell is None for cell in row):
                        continue
                    # Convert row to string for processing
                    row_text = [str(cell).strip() if cell else "" for cell in row]
                    transactions.append(row_text)

            # Also extract raw text as fallback
            text = page.extract_text()
            if text:
                lines = text.split('\n')
                for line in lines:
                    line = line.strip()
                    if line:
                        transactions.append([line])

    # Convert to DataFrame
    if not transactions:
        print("No transactions found. Check your PDF format.")
        return pd.DataFrame()

    df = pd.DataFrame(transactions)
    df.columns = [f"col_{i}" for i in range(df.shape[1])]
    df = df.dropna(how='all')
    df = df[df.apply(lambda row: any(str(cell).strip() for cell in row), axis=1)]

    print(f"Extracted {len(df)} rows from {os.path.basename(pdf_path)}")
    return df


def parse_transactions_to_text(pdf_path: str) -> list[str]:
    """
    Returns a list of strings — one per transaction row.
    This is what gets turned into embeddings.
    """
    df = extract_transactions(pdf_path)
    if df.empty:
        return []

    text_chunks = []
    for _, row in df.iterrows():
        # Join all columns into one readable sentence
        row_text = " | ".join([str(val) for val in row.values if str(val).strip()])
        if row_text.strip():
            text_chunks.append(row_text)

    return text_chunks


def load_all_pdfs(data_folder: str = "data") -> list[str]:
    """
    Loads ALL PDF files from the data folder and returns
    all transactions as a single list of strings.
    """
    all_chunks = []
    pdf_files = [f for f in os.listdir(data_folder) if f.endswith('.pdf')]

    if not pdf_files:
        print(f"No PDF files found in '{data_folder}' folder.")
        return []

    for pdf_file in pdf_files:
        path = os.path.join(data_folder, pdf_file)
        print(f"Processing: {pdf_file}")
        chunks = parse_transactions_to_text(path)
        all_chunks.extend(chunks)

    print(f"\nTotal transaction chunks extracted: {len(all_chunks)}")
    return all_chunks


# Quick test — run this file directly to see output
if __name__ == "__main__":
    chunks = load_all_pdfs("data")
    for i, chunk in enumerate(chunks[:5]):
        print(f"[{i+1}] {chunk}")