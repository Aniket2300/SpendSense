# SpendSense

A local, privacy-first AI finance assistant. Upload a transaction CSV and ask natural language questions about your spending — no data ever leaves your machine.

## How it works

SpendSense uses a hybrid approach instead of letting an LLM do math directly (which can hallucinate numbers):

1. **Question → Filter**: Your natural language question (e.g. *"How much did I spend on food in June?"*) is sent to a local LLM (Llama 3.2 via Ollama), which extracts a structured filter — category, keyword, date range, and aggregation type — as JSON.
2. **Filter → Computation**: The filter is applied to your transaction data using pandas, so every number is exact and verifiable, never guessed by the model.
3. **Computation → Answer**: The computed result is sent back to the LLM one more time, this time just to phrase a natural, readable sentence around the real number.

This means the app gets the flexibility of natural language questions while keeping the actual math 100% accurate.

## Features

- Upload any transaction CSV (date, category, description, amount columns)
- Ask free-form questions about your spending
- Automatic spending-by-category bar chart
- Runs entirely locally — no API keys, no cloud costs, no data leaves your device

## Tech stack

- **Backend**: Flask
- **Data processing**: pandas
- **LLM**: Llama 3.2 via [Ollama](https://ollama.com) (runs locally)
- **Frontend**: HTML/CSS/JS, Chart.js for visualization

## Setup

1. Install [Ollama](https://ollama.com) and pull the model:
   ```bash
   ollama pull llama3.2
   ```

2. Clone this repo and install dependencies:
   ```bash
   git clone https://github.com/Aniket2300/SpendSense.git
   cd SpendSense
   python -m venv venv
   venv\Scripts\activate   # Windows
   pip install -r requirements.txt
   ```

3. Make sure Ollama is running:
   ```bash
   ollama serve
   ```

4. Start the app:
   ```bash
   python app.py
   ```

5. Open `http://127.0.0.1:5000` and upload a CSV to get started.

## CSV format

Your CSV should have these columns:

| date       | category | description      | amount |
|------------|----------|-------------------|--------|
| 2026-06-01 | Food     | Swiggy order      | 450    |
| 2026-06-02 | Rent     | Monthly rent      | 12000  |

A sample file (`sample_transactions.csv`) is included for testing.

## Example questions

- "How much did I spend on food in June?"
- "What did I spend the most on?"
- "How many times did I use Uber?"
- "What's my average spending per transaction?"

## Author

Built by [Aniket Jaiswal](https://github.com/Aniket2300) as part of an ongoing AI/ML portfolio project series.