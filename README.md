# Analytics Engineer Take-Home Assignment: Inconsistent Invoice Pipeline

This repository contains the solution for the Analytics Engineer Take-Home Assignment, which involves building a robust data pipeline to process inconsistent invoice data from a mock API source.

## 1. Project Overview

The goal of this project is to simulate a real-world scenario of extracting data from a semi-structured source (mock "email" API) and handling common data quality issues such as schema drift, missing fields, data type inconsistencies, and duplicates.

The pipeline performs the following steps:
1.  **Authentication:** Obtains a JWT access token.
2.  **Data Fetching:** Fetches all paginated invoice records from the API.
3.  **Processing & Validation:** Cleans, validates, and deduplicates the raw data.
4.  **Output:** Writes the final, clean data to three destinations: a CSV file, a file of SQL `INSERT` statements, and a local SQLite database.

## 2. Prerequisites

*   Python 3.8+
*   `requests` library

### Installation

```bash
pip install requests
```

## 3. How to Run the Script

1.  **Clone the repository** (or ensure `invoice_pipeline.py` is in your working directory).
2.  **Execute the script** from your terminal:

```bash
python3 invoice_pipeline.py
```

### Expected Output Files

Upon successful execution, the following files will be generated in the same directory:

*   `invoices.csv`: The final, cleaned, and deduplicated invoice data.
*   `sql_import.sql`: SQL `INSERT` statements for the processed data.
*   `invoices.db`: A SQLite database file containing the processed data in the `invoices` table.

## 4. Design Choices and Assumptions

### A. Assumptions about the Data

| Assumption | Rationale |
| :--- | :--- |
| **Critical Fields** | `invoice_id`, `amount`, and `vendor_name` are the minimum required fields for a record to be considered valid. | Records missing any of these are rejected, as they cannot be uniquely identified or processed for financial purposes. |
| **Currency Default** | If the `currency` field is missing, it is defaulted to `"USD"`. | Provides a reasonable default for financial processing, but this should be logged for review in a production environment. |
| **Deduplication Key** | `invoice_id` is the unique identifier for deduplication. | This ensures that the same invoice is not processed multiple times, even if it appears in different "email" messages. |

### B. Strategy for Handling Inconsistency

| Inconsistency | Strategy |
| :--- | :--- |
| **Schema Drift** | **Schema-on-Read:** The pipeline is designed to accept any field present in the raw data but only enforces a clean, consistent schema on the output. New fields are extracted if present, but the core logic remains stable. |
| **Data Type Inconsistencies** | **Robust Coercion:** A dedicated `clean_amount()` function uses regular expressions to strip non-numeric characters (e.g., currency symbols, commas) from the `amount` field before converting it to a `float`. If coercion fails, the value is set to `None`. |
| **Invalid Data** | **Rejection and Logging (Conceptual):** Records that fail the validation criteria (missing critical fields or invalid amount) are rejected from the final output. In a production system, these would be sent to a Dead Letter Queue (DLQ) for inspection. |
| **Duplicate Data** | **Set-Based Deduplication:** A `set` of processed `invoice_id`s is maintained in memory. Only the first occurrence of a valid `invoice_id` is kept. |

## 5. What I Would Add/Change with More Time

1.  **Full Data Quality Logging:** Implement a dedicated logging mechanism to track *why* records were rejected (e.g., "Missing invoice_id", "Invalid amount format") and write this log to a separate file or logging service.
2.  **Unit Tests:** Develop a comprehensive suite of unit tests for the core data cleaning and validation functions to ensure robustness against all known edge cases.
3.  **Configuration Management:** Externalize all configuration (API credentials, URLs, file paths) into a `.env` file or a configuration library for better security and environment management.
4.  **Date Validation:** Implement stricter date validation and parsing to ensure date fields are in a consistent, standardized format (e.g., ISO 8601).
5.  **Nested Data Handling:** Implement logic to flatten the `line_items` nested array into a separate, related table to fully capture all data.
