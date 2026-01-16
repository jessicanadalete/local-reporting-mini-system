## Local Reporting Mini-System (Python)

## Overview
This project implements a local reporting and automation system that processes a CSV file of transactions and produces standardized outputs.

## The system
- Reads and normalizes a CSV file of transactions
- Performs data quality checks on raw input data
- Generates XML reports for each month and a consolidated all_months run
- Builds a technical summary email (saved as a local preview and optionally sent via SMTP with the XML attached)
- Can be executed via CLI or triggered via a local REST API (Flask)
- Runs locally, with no external services required to generate outputs

The main focus is clarity, automation, and organization, reusing a single processing pipeline.

---

## Architecture
A single processing pipeline is reused by both execution modes:

- CLI mode  
  Used for manual or scheduled execution

- REST mode (Flask)  
  Local API to trigger the same pipeline asynchronously and query job status

- Both modes execute the same core logic, ensuring no duplicated processing code

---

## Data

### Sample data

This repository includes a data/transactions.sample.csv file containing *fictional data*, provided for demonstration and testing purposes only.

To run the project locally:

1. Create a working copy of the sample file:

   - *macOS / Linux*
     
     cp data/transactions.sample.csv data/transactions.csv
     

   - *Windows (PowerShell)*
     
     Copy-Item data/transactions.sample.csv data/transactions.csv
     

  2. Run the pipeline as described in the sections above.

The data/transactions.csv file is intentionally *not committed* to the repository to avoid publishing sensitive or real data.


## How to Run

## Setup environment
- Create and activate a virtual environment
- Install dependencies using the requirements.txt file

---

## CLI execution

- Run for a specific month (YYYY-MM):

python app.py --mode cli --input ./data/transactions.csv --month 2023-08 --output ./outputs

- Run with automatic month inference (most frequent valid month):

python app.py --mode cli --input ./data/transactions.csv --output ./outputs

- Run for all months plus a consolidated all_months report:

python app.py --mode cli --input ./data/transactions.csv --month all --output ./outputs

---

## Outputs generated per month
- outputs/YYYYMM/report.xml
- outputs/YYYYMM/summary.json
- outputs/YYYYMM/email_preview.txt

## Outputs generated for all months
- outputs/all_months/report.xml  
  (contains all rows with valid normalized timestamps)
- outputs/all_months/summary.json
- outputs/all_months/email_preview.txt  
  (includes a per-month breakdown)

---

## REST execution (local)

- Start the API:

python app.py --mode rest --port 5000

- Server address:

http://127.0.0.1:5000

- Trigger execution by sending a POST request to /run with the input CSV path in JSON format
- Check job status using /status/<job_id>

---

## Data Quality Checks (RAW input)
All data quality checks are performed on raw input values, before normalization.

## Implemented checks
- Missing values per column (count and percentage)
- Invalid timestamp formats (count and percentage)
- Invalid amount formats (count and percentage)
- Invalid MerchantId (CNPJ) format (count and percentage)
- Duplicate transaction codes (monthly scope)
- Rows with inconsistencies, based on detected issues and normalization changes

## Normalization transparency
- Reports explicitly show how many timestamps and amount values were normalized or changed from raw to normalized format

---

## Decisions Taken
- A single processing pipeline is reused by both CLI and REST modes
- Raw input is preserved for data quality analysis
- Normalized data is used exclusively for XML reporting
- MerchantId (CNPJ) is included in XML only when it matches the expected mask
- Execution evidence is stored locally using summary.json and email_preview.txt

---

## AI Usage Note (mandatory)
AI tools were used during development to:

- Assist with code organization and refactoring
- Improve clarity and readability
- Validate architectural decisions
- Support debugging and edge-case analysis

All final decisions and implementations were reviewed and applied manually.

---

## Notes
- Generated files under outputs/ are not committed, as they are reproducible artifacts
- If the input CSV contains sensitive data, it should not be committed to a public repository
- A sample file should be used instead

---

## Public Repository Guidance

## Outputs folder
- The outputs/ directory is intentionally ignored via .gitignore and should not be published

## Input data
- If the CSV is a dummy dataset provided for the case, it can be committed
- If there is any chance the data is real or sensitive:
  - Do not commit the file
  - Provide a transactions.sample.csv
  - Instruct users to create transactions.csv locally

  ---

## Future Improvements (Next Iteration)

This project was implemented as an MVP focused on correctness, transparency, and automation.
For a next development cycle, the following improvements could be considered:

- **More metrics & deeper analysis**
  - Add distribution stats per month (min/mean/median/p95) for `amount_brl`
  - Add volume trends (transactions per day / per month)
  - Add breakdowns by `status` and `category` (top categories, % share)
  - Add anomaly flags (e.g., unusually high amounts, sudden spikes by category)
  - Add a “top issues” table (most common invalid patterns for timestamp/amount/merchant_id)
  - Export an additional `metrics.json` (or extend `summary.json`) with these analytics

- **Data Quality & Observability**
  - Add row-level error tagging and export rejected rows to a separate file
  - Introduce severity levels for data quality issues (warning vs blocking)
  - Generate structured logs (JSON logs) for easier monitoring

- **Scalability & Performance**
  - Replace pandas with chunked processing for large files
  - Add support for streaming or incremental processing
  - Parallelize per-month processing where applicable

- **API & Automation**
  - Add authentication and rate limiting to the REST API
  - Expose execution metadata and metrics via API endpoints
  - Add retry and idempotency controls for executions

- **Testing & Reliability**
  - Add unit tests for normalization and quality rules
  - Add integration tests for CLI and REST execution paths
  - Include schema validation tests for XML outputs

- **Deployment & Distribution**
  - Provide a Dockerfile for containerized execution
  - Add CI checks (linting, formatting, tests) using GitHub Actions
  - Prepare a lightweight deployment guide

These improvements were intentionally out of scope for the MVP to keep the solution focused, readable, and easy to review within the time constraints of the case.


