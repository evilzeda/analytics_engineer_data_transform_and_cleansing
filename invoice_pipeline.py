import requests
import json
import csv
import sqlite3
import re
from typing import List, Dict, Any, Optional

# --- Configuration ---
API_BASE_URL = "https://demandlane-analytics-engineer.recursive-tech.site"
AUTH_ENDPOINT = f"{API_BASE_URL}/auth/token"
INVOICE_ENDPOINT = f"{API_BASE_URL}/invoices/stored"
USERNAME = "candidate"
PASSWORD = "test123"
DB_NAME = "invoices.db"
CSV_OUTPUT = "invoices.csv"
SQL_OUTPUT = "sql_import.sql"

# --- Data Structures ---
# Define the target schema for clean data
TARGET_SCHEMA = {
    "invoice_id": str,
    "amount": float,
    "currency": str,
    "date": str,
    "vendor_name": str,
    "status": str,
    "due_date": Optional[str],
    "project_code": Optional[str],
    "tax_amount": Optional[float],
    "approver": Optional[str],
    "message_id": str,
    "received_at": str,
}

# --- Utility Functions ---

def get_access_token() -> Optional[str]:
    """Fetches the JWT access token from the API."""
    print("Attempting to fetch access token...")
    try:
        response = requests.post(
            AUTH_ENDPOINT,
            json={"username": USERNAME, "password": PASSWORD},
            timeout=10
        )
        response.raise_for_status()
        token_data = response.json()
        print("Access token fetched successfully.")
        return token_data.get("access_token")
    except requests.exceptions.RequestException as e:
        print(f"Error fetching token: {e}")
        return None

def fetch_all_invoices(access_token: str) -> List[Dict[str, Any]]:
    """Fetches all invoice records from the paginated API endpoint."""
    print("Starting to fetch all invoices...")
    headers = {"Authorization": f"Bearer {access_token}"}
    all_invoices = []
    page = 1
    page_size = 500  # Use max page size to minimize requests
    
    while True:
        params = {"page": page, "page_size": page_size}
        try:
            response = requests.get(INVOICE_ENDPOINT, headers=headers, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            current_page_data = data.get("data", [])
            all_invoices.extend(current_page_data)
            
            total_pages = data.get("total_pages", 1)
            print(f"Fetched page {page}/{total_pages}. Total records so far: {len(all_invoices)}")
            
            if not data.get("has_next") or page >= total_pages:
                break
            
            page += 1
            # Implement a small delay to respect rate limits
            # time.sleep(1) # Uncomment if rate limiting becomes an issue
            
        except requests.exceptions.RequestException as e:
            print(f"Error fetching page {page}: {e}")
            break
            
    print(f"Finished fetching. Total unique records fetched: {len(all_invoices)}")
    return all_invoices

def clean_amount(value: Any) -> Optional[float]:
    """Cleans and converts a value to a float amount."""
    if value is None:
        return None
    
    # Handle float/int directly
    if isinstance(value, (int, float)):
        return float(value)
    
    # Handle string
    if isinstance(value, str):
        # Remove currency symbols, commas, and non-numeric characters (except dot)
        cleaned_str = re.sub(r'[^\d\.]', '', value.strip())
        try:
            return float(cleaned_str)
        except ValueError:
            return None
            
    return None

def process_record(raw_record: Dict[str, Any]) -> Dict[str, Any]:
    """
    Processes a single raw record, handling inconsistencies and applying a target schema.
    Returns a dictionary with cleaned data.
    """
    cleaned_record = {}
    invoice_data = raw_record.get("invoice_data", {})
    
    # 1. Map and Clean Core Fields
    cleaned_record["invoice_id"] = str(invoice_data.get("invoice_id", "")).strip() or None
    cleaned_record["vendor_name"] = str(invoice_data.get("vendor_name", "")).strip() or None
    cleaned_record["date"] = str(invoice_data.get("date", "")).strip() or None
    cleaned_record["currency"] = str(invoice_data.get("currency", "")).strip() or "USD" # Default to USD if missing
    cleaned_record["status"] = str(invoice_data.get("status", "")).strip() or "unknown"
    
    # 2. Clean Amount (Critical Inconsistency)
    raw_amount = invoice_data.get("amount")
    cleaned_record["amount"] = clean_amount(raw_amount)
    
    # 3. Handle Schema Drift (New Fields)
    cleaned_record["due_date"] = str(invoice_data.get("due_date", "")).strip() or None
    cleaned_record["project_code"] = str(invoice_data.get("project_code", "")).strip() or None
    
    # Clean tax_amount if present
    raw_tax_amount = invoice_data.get("tax_amount")
    cleaned_record["tax_amount"] = clean_amount(raw_tax_amount)
    
    cleaned_record["approver"] = str(invoice_data.get("approver", "")).strip() or None
    
    # 4. Extract Message Metadata
    cleaned_record["message_id"] = str(raw_record.get("message_id", "")).strip() or None
    cleaned_record["received_at"] = str(raw_record.get("received_at", "")).strip() or None
    
    # 5. Handle Nested Data (line_items) - For simplicity, we'll log its presence but not flatten it
    if "line_items" in invoice_data and isinstance(invoice_data["line_items"], list):
        cleaned_record["line_items_present"] = True
    else:
        cleaned_record["line_items_present"] = False
        
    return cleaned_record

def validate_record(record: Dict[str, Any]) -> bool:
    """Defines what constitutes a 'valid' record."""
    # Critical fields must be present and valid
    if not record.get("invoice_id"):
        return False
    if record.get("amount") is None or record.get("amount") <= 0:
        return False
    if not record.get("vendor_name"):
        return False
        
    return True

def deduplicate_and_process(raw_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Processes, cleans, and deduplicates the raw data."""
    print("Starting data processing and deduplication...")
    processed_data = []
    valid_invoice_ids = set()
    
    for record in raw_data:
        # Step 1: Process and Clean
        cleaned_record = process_record(record)
        
        # Step 2: Validate
        if not validate_record(cleaned_record):
            # Log invalid records (in a real scenario, this would go to a separate log/dead-letter queue)
            # print(f"Rejected invalid record: {cleaned_record.get('message_id')} - Missing critical data.")
            continue
            
        # Step 3: Deduplicate
        invoice_id = cleaned_record["invoice_id"]
        if invoice_id in valid_invoice_ids:
            # print(f"Rejected duplicate invoice_id: {invoice_id}")
            continue
            
        valid_invoice_ids.add(invoice_id)
        processed_data.append(cleaned_record)
        
    print(f"Processing complete. Total valid, unique invoices: {len(processed_data)}")
    return processed_data

# --- Output Functions ---

def write_to_csv(data: List[Dict[str, Any]], filename: str):
    """Writes the processed data to a CSV file."""
    print(f"Writing data to {filename}...")
    if not data:
        print("No data to write to CSV.")
        return
        
    # Use the keys from the first record to determine the header
    fieldnames = list(data[0].keys())
    
    try:
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)
        print(f"Successfully wrote {len(data)} records to {filename}.")
    except IOError as e:
        print(f"Error writing to CSV file: {e}")

def generate_sql_inserts(data: List[Dict[str, Any]], filename: str, table_name: str = "invoices"):
    """Generates SQL INSERT statements and writes them to a file."""
    print(f"Generating SQL INSERT statements to {filename}...")
    if not data:
        print("No data to generate SQL for.")
        return
        
    fieldnames = list(data[0].keys())
    
    def format_value(value):
        if value is None:
            return "NULL"
        if isinstance(value, (int, float)):
            return str(value)
        # Escape single quotes for SQL and wrap in single quotes
        return "'" + str(value).replace("'", "''") + "'"

    sql_statements = []
    for record in data:
        columns = ", ".join(fieldnames)
        values = ", ".join(format_value(record.get(col)) for col in fieldnames)
        sql = f"INSERT INTO {table_name} ({columns}) VALUES ({values});"
        sql_statements.append(sql)
        
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            f.write("\n".join(sql_statements))
        print(f"Successfully generated {len(sql_statements)} SQL statements to {filename}.")
    except IOError as e:
        print(f"Error writing to SQL file: {e}")

def store_in_sqlite(data: List[Dict[str, Any]], db_name: str, table_name: str = "invoices"):
    """Stores the processed data in a local SQLite database."""
    print(f"Storing data in SQLite database: {db_name}...")
    if not data:
        print("No data to store in SQLite.")
        return
        
    conn = None
    try:
        conn = sqlite3.connect(db_name)
        cursor = conn.cursor()
        
        fieldnames = list(data[0].keys())
        
        # Determine SQL types (simplified)
        type_map = {
            str: "TEXT",
            float: "REAL",
            int: "INTEGER",
            bool: "INTEGER"
        }
        
        # Create table statement
        columns_with_types = []
        for col in fieldnames:
            # Infer type from the first non-None value, default to TEXT
            inferred_type = "TEXT"
            for record in data:
                val = record.get(col)
                if val is not None:
                    inferred_type = type_map.get(type(val), "TEXT")
                    break
            columns_with_types.append(f"{col} {inferred_type}")
            
        create_table_sql = f"CREATE TABLE IF NOT EXISTS {table_name} (" + ", ".join(columns_with_types) + ")"
        cursor.execute(create_table_sql)
        
        # Insert data
        placeholders = ", ".join(["?"] * len(fieldnames))
        insert_sql = f"INSERT INTO {table_name} (" + ", ".join(fieldnames) + f") VALUES ({placeholders})"
        
        rows_to_insert = []
        for record in data:
            # Ensure the order of values matches the order of fieldnames
            row_values = [record.get(col) for col in fieldnames]
            rows_to_insert.append(row_values)
            
        cursor.executemany(insert_sql, rows_to_insert)
        conn.commit()
        print(f"Successfully stored {len(rows_to_insert)} records in table '{table_name}'.")
        
    except sqlite3.Error as e:
        print(f"SQLite error: {e}")
    finally:
        if conn:
            conn.close()

# --- Main Execution ---

def main():
    """Main function to run the invoice data pipeline."""
    print("--- Starting Analytics Engineer Invoice Pipeline ---")
    
    # Step 1: Data Fetching
    token = get_access_token()
    if not token:
        print("Failed to get access token. Exiting.")
        return
        
    raw_data = fetch_all_invoices(token)
    if not raw_data:
        print("No raw data fetched. Exiting.")
        return
        
    # Step 2: Data Processing & Validation
    processed_data = deduplicate_and_process(raw_data)
    
    if not processed_data:
        print("No valid records after processing. Exiting.")
        return
        
    # Step 3: Data Output
    write_to_csv(processed_data, CSV_OUTPUT)
    generate_sql_inserts(processed_data, SQL_OUTPUT)
    store_in_sqlite(processed_data, DB_NAME)
    
    print("--- Pipeline Execution Complete ---")

if __name__ == "__main__":
    main()
