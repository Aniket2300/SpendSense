from flask import Flask, render_template, request, jsonify
import pandas as pd
import os
import json
import ollama

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'

# Global variable to hold the loaded transaction data for this session
transactions_df = None


@app.route('/')
def home():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_file():
    global transactions_df

    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
    file.save(filepath)

    try:
        df = pd.read_csv(filepath)
        df['date'] = pd.to_datetime(df['date'])
        transactions_df = df

        return jsonify({
            'message': 'File uploaded successfully',
            'columns': list(df.columns),
            'row_count': len(df)
        })
    except Exception as e:
        return jsonify({'error': f'Failed to read CSV: {str(e)}'}), 500


@app.route('/summary', methods=['GET'])
def summary():
    global transactions_df

    if transactions_df is None:
        return jsonify({'error': 'Please upload a CSV file first'}), 400

    category_totals = transactions_df.groupby('category')['amount'].sum().sort_values(ascending=False)

    return jsonify({
        'categories': category_totals.index.tolist(),
        'amounts': category_totals.values.tolist(),
        'total_spent': float(transactions_df['amount'].sum())
    })


@app.route('/chat', methods=['POST'])
def chat():
    global transactions_df

    if transactions_df is None:
        return jsonify({'error': 'Please upload a CSV file first'}), 400

    user_question = request.json.get('question', '')
    if not user_question:
        return jsonify({'error': 'No question provided'}), 400

    # Step 1: Ask Ollama to convert the question into a structured filter
    categories = transactions_df['category'].unique().tolist()

    extraction_prompt = f"""You are a data query assistant. Convert the user's question into a JSON filter.

Available categories (case-sensitive, exact match only): {categories}
Date range in data: {transactions_df['date'].min().date()} to {transactions_df['date'].max().date()}

STRICT RULES:
1. "category" must be null UNLESS the user's question explicitly names one of the exact categories listed above. Never guess or default to a category.
2. If the user mentions a merchant, service, or specific word that is NOT one of the exact categories (e.g. "Uber", "Zomato", "Netflix", "rent", "grocery"), put that word in "keyword" and leave "category" as null. The keyword will be matched against the transaction description.
3. "start_date"/"end_date" must be null unless a specific time period is mentioned in the question.
4. "aggregation" must be exactly one of: sum, average, count, max.
5. If the question has no category and no keyword (e.g. "average spending per transaction", "how much did I spend total"), both "category" and "keyword" must be null, meaning it applies to ALL transactions.
6. Words like "most", "highest", "biggest", "largest" are NOT keywords or categories — they describe the aggregation. For these, set "aggregation" to "max" and leave "category" and "keyword" both null (unless a specific category/merchant is also named).

Examples:
- "What did I spend the most on?" -> {{"category": null, "keyword": null, "start_date": null, "end_date": null, "aggregation": "max"}}
- "How much did I spend on food?" -> {{"category": "Food", "keyword": null, "start_date": null, "end_date": null, "aggregation": "sum"}}
- "How many times did I use Uber?" -> {{"category": null, "keyword": "Uber", "start_date": null, "end_date": null, "aggregation": "count"}}

Return ONLY valid JSON, no other text, no markdown formatting, in this exact format:
{{
    "category": "<exact category from the list above, or null>",
    "keyword": "<merchant/keyword to search in description, or null>",
    "start_date": "<YYYY-MM-DD or null>",
    "end_date": "<YYYY-MM-DD or null>",
    "aggregation": "<sum, average, count, or max>"
}}

User question: "{user_question}"
"""

    try:
        extraction_response = ollama.chat(
            model='llama3.2',
            messages=[{'role': 'user', 'content': extraction_prompt}]
        )
        raw_content = extraction_response['message']['content'].strip()

        # Extract just the {...} portion in case the model added extra text or explanation
        import re
        match = re.search(r'\{.*\}', raw_content, re.DOTALL)
        if not match:
            raise ValueError("No JSON object found in model response")
        json_str = match.group(0)

        # Remove trailing commas before } or ] which cause parse errors
        json_str = re.sub(r',\s*([}\]])', r'\1', json_str)

        filter_json = json.loads(json_str)
    except Exception as e:
        return jsonify({'error': f'Failed to parse question: {str(e)}'}), 500

    # Step 2: Apply the filter to the dataframe using pandas (accurate math)
    filtered_df = transactions_df.copy()

    if filter_json.get('category'):
        filtered_df = filtered_df[filtered_df['category'] == filter_json['category']]

    if filter_json.get('keyword'):
        keyword = filter_json['keyword']
        # Search keyword in description (case-insensitive), fallback if no matches
        mask = filtered_df['description'].str.contains(keyword, case=False, na=False)
        filtered_df = filtered_df[mask]

    if filter_json.get('start_date'):
        filtered_df = filtered_df[filtered_df['date'] >= filter_json['start_date']]

    if filter_json.get('end_date'):
        filtered_df = filtered_df[filtered_df['date'] <= filter_json['end_date']]

    if len(filtered_df) == 0:
        return jsonify({
            'answer': "I couldn't find any transactions matching that question.",
            'raw_value': 0,
            'matched_rows': 0
        })

    aggregation = filter_json.get('aggregation', 'sum')
    max_row_description = None
    if aggregation == 'sum':
        result = filtered_df['amount'].sum()
    elif aggregation == 'average':
        result = filtered_df['amount'].mean()
    elif aggregation == 'count':
        result = len(filtered_df)
    elif aggregation == 'max':
        result = filtered_df['amount'].max()
        max_row = filtered_df.loc[filtered_df['amount'].idxmax()]
        max_row_description = f"{max_row['description']} ({max_row['category']}) on {max_row['date'].date()}"
    else:
        result = filtered_df['amount'].sum()

    # Step 3: Ask Ollama to phrase the final answer naturally
    extra_context = f"\nThis was for: {max_row_description}" if max_row_description else ""
    answer_prompt = f"""The user asked: "{user_question}"
The computed answer is: {result}{extra_context}

Write a short, natural, one-sentence answer using this exact number (and the transaction detail if provided). Do not make up any other numbers.
"""

    answer_response = ollama.chat(
        model='llama3.2',
        messages=[{'role': 'user', 'content': answer_prompt}]
    )

    return jsonify({
        'answer': answer_response['message']['content'],
        'raw_value': float(result) if result is not None else 0,
        'matched_rows': len(filtered_df)
    })


if __name__ == '__main__':
    app.run(debug=True)