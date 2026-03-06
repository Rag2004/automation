# AI Content Intelligence Engine

A production-grade Python engine that:

- Reads **pending** content rows from a Google Sheet.
- Downloads the referenced media (image/video) from Google Drive.
- Analyzes the visual content with **Gemini Vision**.
- Generates a premium **Instagram posting strategy**.
- Writes the strategy back into the sheet and marks rows as **Done**.

This is designed as an internal agency tool with a modular, extensible architecture.

## Project structure

```text
ai_engine/
  __init__.py
  main.py
  config.py
  utils.py
  sheet_reader.py
  sheet_writer.py
  drive_downloader.py
  vision_analyzer.py
  prompt_builder.py
requirements.txt
README.md
```

## Prerequisites

- Python 3.10+ installed and available on your PATH.
- A Google Cloud project with:
  - **Google Sheets API** enabled.
  - **Google Drive API** enabled.
- A **service account** with a JSON key file.
- A **Gemini API key** (Google AI Studio / Generative Language API).

### Google Sheet

Your sheet must have the following columns:

1. `Sr No`
2. `Content Title`
3. `Format`
4. `Reference`
5. `Final Link` (Google Drive link to video/image)
6. `Cover Photo`
7. `Description`
8. `AI Generated Posting Strategy`
9. `Status`

Only rows where `Status` equals `Pending` (case-insensitive) are processed.

## Setup

1. **Clone or copy the project**

   Place the files in a folder, for example:

   ```text
   C:\Users\Raghav gla\Desktop\Automation
   ```

2. **Create and activate a virtual environment (recommended)**

   ```bash
   cd "C:\Users\Raghav gla\Desktop\Automation"
   python -m venv .venv
   .venv\Scripts\activate
   ```

3. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

4. **Create a service account and JSON key**

   - In Google Cloud Console, enable the **Sheets API** and **Drive API**.
   - Create a **service account**, generate a JSON key, and download it, for example to:

     ```text
     C:\Users\Raghav gla\Desktop\Automation\service-account.json
     ```

   - Share your Google Sheet with the service account email as **Editor**.
   - Ensure the Google Drive files referenced in your sheet are accessible to this service account.

5. **Configure environment variables**

   You can either set environment variables in your shell, or create a `.env` file in the project root.

   Recommended variables:

   ```text
   GEMINI_API_KEY=your_gemini_api_key_here
   GOOGLE_SERVICE_ACCOUNT_FILE=C:\Users\Raghav gla\Desktop\Automation\service-account.json
   SHEET_ID=your_google_sheet_id_here
   SHEET_RANGE=demo!A2:I
   TEMP_DIR=./temp
   DEFAULT_BRAND=luxury_interiors
   ```

   - `SHEET_ID` is the long ID in your Google Sheet URL between `/d/` and `/edit`.
   - `SHEET_RANGE` uses the tab name (e.g. `demo`) followed by the column range `A2:I`.

6. **Verify configuration**

   The engine reads these values in `ai_engine/config.py`. You can also hard-code defaults there if needed.

## Running the engine

Once everything is configured:

```bash
cd "C:\Users\Raghav gla\Desktop\Automation"
python -m ai_engine.main
```

or:

```bash
python ai_engine/main.py
```

The script will:

- Fetch all rows with `Status = "Pending"`.
- For each row:
  - Download the media from the `Final Link` (or `Cover Photo` as fallback).
  - Analyze the visual content with Gemini Vision.
  - Generate a structured posting strategy (hook, caption, CTA, hashtags, etc.).
  - Write the result into `AI Generated Posting Strategy` and set `Status = "Done"`.

Logs are printed to the console for transparency.

## Scheduling (optional)

Because the engine is idempotent and only processes `Pending` rows, you can schedule it with:

- Windows Task Scheduler.
- A cron job (on Linux/macOS).
- CI/CD pipelines (e.g. GitHub Actions) that periodically run the script.

## Extensibility

The architecture is intentionally modular:

- Swap Gemini for another model provider by implementing the `StrategyModel` interface in `vision_analyzer.py`.
- Add multi-brand support by extending `BrandProfile` and configuring additional brands in `config.py`.
- Customize prompts by modifying or externalizing the templates in `prompt_builder.py`.

