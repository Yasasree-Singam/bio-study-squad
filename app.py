import asyncio
import json
import os
from pathlib import Path

from backboard import BackboardClient
from flask import Flask, jsonify, render_template, request


app = Flask(__name__)
AGENTS_FILE = Path(__file__).with_name("agents.json")

AGENT_SPECS = {
    "explainer": {
        "name": "Concept Explainer",
        "system_prompt": (
            "You are a patient biology tutor. Explain difficult biology and medical "
            "topics accurately in beginner-friendly language. Define technical terms, "
            "identify five essential concepts, and include one memorable analogy."
        ),
    },
    "case_designer": {
        "name": "Case Designer",
        "system_prompt": (
            "You are an application-focused biology educator. Given a topic and another "
            "tutor's explanation, create exactly three realistic clinical, experimental, "
            "or population-biology scenarios. Each scenario must include a question, "
            "correct answer, and short reasoning explanation."
        ),
    },
    "reviewer": {
        "name": "Accuracy Reviewer",
        "system_prompt": (
            "You are a strict scientific reviewer. Examine educational material for "
            "factual errors, unclear wording, missing context, and weak reasoning. "
            "Return three specific review notes and then produce a corrected, polished "
            "final study guide."
        ),
    },
}


class AgentCallError(Exception):
    def __init__(self, agent_name, original_error):
        super().__init__(f"{agent_name} failed: {original_error}")
        self.agent_name = agent_name


def get_api_key():
    return os.environ.get("BACKBOARD_API_KEY")


def load_agent_ids():
    if not AGENTS_FILE.exists():
        return {}
    try:
        data = json.loads(AGENTS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_agent_ids(agent_ids):
    temporary_file = AGENTS_FILE.with_suffix(".tmp")
    temporary_file.write_text(json.dumps(agent_ids, indent=2) + "\n", encoding="utf-8")
    temporary_file.replace(AGENTS_FILE)


async def get_or_create_agents(api_key):
    client = BackboardClient(api_key=api_key)
    agent_ids = load_agent_ids()
    changed = False

    for key, spec in AGENT_SPECS.items():
        if key in agent_ids and isinstance(agent_ids[key], str) and agent_ids[key]:
            continue
        assistant = await client.create_assistant(**spec)
        agent_ids[key] = str(assistant.assistant_id)
        changed = True

    if changed:
        save_agent_ids(agent_ids)
    return client, agent_ids


async def ask_agent(client, agent_id, agent_name, prompt):
    try:
        response = await client.send_message(prompt, assistant_id=agent_id, memory="off")
        content = (response.content or "").strip()
        if not content:
            raise RuntimeError("The assistant returned an empty response.")
        return content
    except Exception as error:
        raise AgentCallError(agent_name, error) from error


def extract_review_sections(reviewer_response):
    """Split the requested review into displayable notes and polished guide."""
    marker = "FINAL STUDY GUIDE:"
    upper_response = reviewer_response.upper()
    marker_index = upper_response.find(marker)
    if marker_index == -1:
        return reviewer_response, reviewer_response
    review_notes = reviewer_response[:marker_index].strip()
    final_guide = reviewer_response[marker_index + len(marker):].strip()
    return review_notes or reviewer_response, final_guide or reviewer_response


async def build_study_guide(topic, api_key):
    try:
        client, agent_ids = await get_or_create_agents(api_key)
    except Exception as error:
        raise AgentCallError("assistant setup", error) from error

    explanation = await ask_agent(
        client,
        agent_ids["explainer"],
        "Concept Explainer",
        f"""Topic: {topic}

Explain this topic for a beginner. Include: (1) a clear definition, (2) exactly five
essential concepts, (3) one memorable analogy, and (4) exactly three common
misconceptions with corrections. Use clear headings and accurate biology.""",
    )
    scenarios = await ask_agent(
        client,
        agent_ids["case_designer"],
        "Case Designer",
        f"""Original topic: {topic}

Here is the complete Concept Explainer response:
---
{explanation}
---

Use that explanation to create exactly three realistic clinical, experimental, or
population-biology scenarios. Label each scenario and include a question, correct
answer, and short reasoning explanation. Do not create more or fewer than three.""",
    )
    reviewer_response = await ask_agent(
        client,
        agent_ids["reviewer"],
        "Accuracy Reviewer",
        f"""Original topic: {topic}

Concept Explainer response:
---
{explanation}
---

Case Designer response:
---
{scenarios}
---

Review both pieces. First provide exactly three specific review notes. Then write
the literal heading 'FINAL STUDY GUIDE:' followed by a corrected, polished final
study guide that incorporates the strongest material from both earlier responses.""",
    )
    review_notes, final_guide = extract_review_sections(reviewer_response)
    return {
        "explanation": explanation,
        "scenarios": scenarios,
        "review_notes": review_notes,
        "final_guide": final_guide,
    }


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/study")
def study():
    payload = request.get_json(silent=True)
    topic = payload.get("topic", "").strip() if isinstance(payload, dict) else ""
    if not topic:
        return jsonify(error="Please enter a biology topic before building a study guide."), 400

    api_key = get_api_key()
    if not api_key:
        return jsonify(error="BACKBOARD_API_KEY is not set. Add it to the server environment and try again."), 503

    try:
        return jsonify(asyncio.run(build_study_guide(topic, api_key)))
    except AgentCallError as error:
        return jsonify(error=f"{error.agent_name} could not complete the study guide. Please try again."), 502
    except Exception:
        return jsonify(error="The study guide could not be built. Please try again."), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
