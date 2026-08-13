# Bio Study Squad

## Demo

![Bio Study Squad generating a Hardy-Weinberg study guide](assets/bio-study-squad-demo.png)

A Flask web app where three Backboard assistants collaborate to create a biology study guide:

1. **Concept Explainer** teaches the topic.
2. **Case Designer** receives that explanation and makes three applied scenarios.
3. **Accuracy Reviewer** receives both earlier outputs, writes three review notes, and produces the final guide.

## Run locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export BACKBOARD_API_KEY="your-key"
.venv/bin/python app.py
```

Open http://127.0.0.1:5000.

The application reads its credential only from `BACKBOARD_API_KEY`. On its first successful study request, it creates the three assistants and writes their reusable IDs to `agents.json`.
