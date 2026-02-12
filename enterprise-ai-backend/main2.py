from fastapi import FastAPI
from pydantic import BaseModel
import requests
import logging
import re
import time

# ==========================
# CONFIGURATION
# ==========================

# Use a small reliable free model
HF_MODEL_URL = "https://api-inference.huggingface.co/models/google/flan-t5-base"

# 🔑 Put your FREE Hugging Face token here
HF_TOKEN = "PASTE_YOUR_TOKEN_HERE"

headers = {
    "Authorization": f"Bearer {HF_TOKEN}",
    "Content-Type": "application/json",
}

# ==========================
# APP INIT
# ==========================

app = FastAPI()
sessions = {}

logging.basicConfig(level=logging.INFO)

# ==========================
# REQUEST MODEL
# ==========================

class ChatRequest(BaseModel):
    session_id: str
    message: str

# ==========================
# SESSION MANAGEMENT
# ==========================

def save_message(session_id, role, message):
    if session_id not in sessions:
        sessions[session_id] = []
    sessions[session_id].append({"role": role, "content": message})

def get_conversation(session_id):
    return sessions.get(session_id, [])

# ==========================
# PII MASKING
# ==========================

def mask_pii(text):
    text = re.sub(r'\d{10}', '[MASKED_PHONE]', text)
    text = re.sub(r'\S+@\S+', '[MASKED_EMAIL]', text)
    return text

# ==========================
# LLM CALL WITH RETRY
# ==========================

def call_llm(prompt):

    payload = {
        "inputs": prompt,
        "parameters": {
            "max_new_tokens": 150
        }
    }

    for attempt in range(2):
        try:
            response = requests.post(
                HF_MODEL_URL,
                headers=headers,
                json=payload,
                timeout=30
            )

            if response.status_code != 200:
                time.sleep(2)
                continue

            result = response.json()

            if isinstance(result, list):
                return result[0]["generated_text"]

            if "error" in result:
                time.sleep(2)
                continue

            return str(result)

        except Exception:
            time.sleep(2)

    return "Fallback: Unable to process your request."

# ==========================
# AGENT ORCHESTRATION
# ==========================

def planner(user_input):
    return f"You are a financial assistant. Answer clearly and safely:\n{user_input}"

def validator(response):
    if "error" in response.lower():
        return False
    return True

def run_agent(user_input):
    plan = planner(user_input)
    response = call_llm(plan)

    if not validator(response):
        return "Fallback: Please contact support."

    return response

# ==========================
# AUDIT LOGGING
# ==========================

def audit_log(session_id, message):
    logging.info(f"AUDIT | Session: {session_id} | {message}")

# ==========================
# CHAT ENDPOINT
# ==========================

@app.post("/chat")
def chat(request: ChatRequest):

    session_id = request.session_id
    user_message = mask_pii(request.message)

    save_message(session_id, "user", user_message)

    response = run_agent(user_message)

    save_message(session_id, "assistant", response)

    audit_log(session_id, "Processed message")

    return {"response": response}
