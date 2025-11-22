````markdown
# 🕵️ Anti-Scam RAG Chatbot — Workshop 04  
**FAISS + LangChain + Azure OpenAI Function Calling + VITS TTS**

This project implements an **Anti-Scam Assistant Chatbot** using a Retrieval-Augmented Generation (RAG) pipeline with **FAISS**, **LangChain**, and **Azure OpenAI** function calling. The system also includes a simple **web UI** and **Vietnamese Text-to-Speech (TTS)** using a VITS model.

---

## 1. Problem Statement & Use Case

### 🎯 Problem

Online scams (banking, crypto, job offers, loan apps, phishing URLs, etc.) are increasingly sophisticated. Users often receive suspicious messages and cannot easily judge whether they are safe or scams.

### ✅ Use Case: Anti-Scam Assistant Chatbot

The chatbot helps users:

- Analyze **chats / messages** they receive (e.g., “Pay a deposit to get a job”, “Send a fee to receive an airdrop”, suspicious bank/loan messages).
- Detect potential **scam signals**:
  - Upfront payment / deposit
  - Asking for OTP or password
  - Suspicious URLs / domains (e.g., `.win`, `.click`)
  - “Too good to be true” loans or investments
- Return a structured JSON decision:
  - `status`: `scam | safe | unknown`
  - `analysis`: short explanation
  - `solution`: next safe steps
  - `signals`: main risk indicators
  - `risk.score` (0–100) with reasons
  - `sources`: RAG KB entries used for explanation

---

## 2. Main Features

### 🔹 RAG with FAISS & LangChain

- **Mock KB** is defined in `KB_DOCS`:
  - Banking rules (OTP, passwords)
  - Crypto airdrop / investment
  - Job scams (deposit before work)
  - Loan apps, phishing URLs, etc.
- **Embeddings**:
  - Custom `AzureEmbeddings` class wraps Azure OpenAI embeddings.
- **Vector Store**:
  - `build_vector_store()` builds a FAISS index from `KB_DOCS`.
  - `rag_retrieve(query, k=4)` retrieves top-K KB entries related to the user query.
- RAG context is injected into the system messages for the LLM.

### 🔹 Azure OpenAI Chat + Function Calling

- Chat model: configured via environment variable `AZURE_OPENAI_MODEL` (e.g. `gpt-4o-mini` deployment).
- Tools / functions defined in `FUNCTIONS`:
  - `extract_entities` – regex-based extraction for phones, emails, URLs.
  - `check_blacklist` – checks extracted entities against internal blacklists:
    - `BLACKLIST_PHONES`, `BLACKLIST_EMAILS`, `BLACKLIST_DOMAINS`
  - `get_policy_tip` – short safety tip based on topic (`bank`, `crypto`, `job`, `loan`).
  - `compute_risk_score` – compute risk score 0–100 from signals and blacklist hits.
- The LLM is required (via system prompt and few-shot examples) to output **strict JSON**:

```json
{
  "analysis": "<short but concrete analysis>",
  "status": "scam | safe | unknown",
  "solution": "<clear next steps for the user>",
  "signals": ["<main risk indicators>"],
  "risk": {
    "score": 0-100,
    "reasons": ["<why this score>"]
  },
  "sources": [
    { "id": "<kb-id>", "topic": "<topic>" }
  ]
}
````

### 🔹 Web UI (FastAPI + HTML/JS)

* Single-page interface served from `/`:

  * Message area for user & assistant bubbles.
  * Risk status badges:

    * **Red**: “Scam indicators detected”
    * **Green**: “No scam indicators”
    * **Yellow**: “Unknown — needs more checking”
  * “Solution” box explaining what the user should do.
* Right-hand side panels:

  * **Tool call logs** (JSON) — shows function calling sequence.
  * **Risk score** JSON.
  * **RAG Sources** — KB entries used in reasoning.

### 🔹 Vietnamese TTS (VITS)

* Pretrained model: `facebook/mms-tts-vie`.
* Endpoint: `/api/tts`.
* UI button: **“🔊 Speak last reply”** to synthesize the last assistant response in Vietnamese and play as audio.

### 🔹 Batch Analysis API

* Endpoint `/api/batch`:

  * Accepts a list of `(id, message)` items.
  * Runs `run_chat_once` on each item in parallel (ThreadPoolExecutor).
  * Returns structured results per item.

---

## 3. Architecture Overview

High-level flow:

1. User sends a message to `/api/chat` (or via the web UI).
2. System retrieves RAG context:

   * `rag_retrieve(user_text)` → FAISS similarity search over `KB_DOCS`.
3. System builds messages for the LLM:

   * `SYSTEM_PROMPT` + RAG context
   * Few-shot examples with JSON outputs
   * Conversation history (last 10 messages)
   * Current user message
4. Calls Azure OpenAI Chat with **function calling** (`call_model()`).
5. The LLM can call tools up to **3 times**:

   * `extract_entities` → `check_blacklist` → `get_policy_tip` → `compute_risk_score`, in any order it decides.
6. After tool calls, the LLM returns a final JSON answer.
7. Backend:

   * Parses JSON.
   * Fills missing fields with defaults if necessary.
   * Maps `status` → human-readable Vietnamese status string.
   * Returns a `ChatResponse` object to the frontend.
8. Incremental “learning”:

   * `rag_upsert_session_summary(...)` adds session summaries to FAISS to capture real-world patterns.

---

## 4. Requirements

### Python

* **Python 3.10+** (recommended 3.10–3.12)

### Python Dependencies (example `requirements.txt`)

```txt
fastapi
uvicorn
python-dotenv
openai>=1.0.0
langchain
faiss-cpu
torch
transformers
numpy
```

Install:

```bash
pip install -r requirements.txt
```

> **Note:** the `facebook/mms-tts-vie` model will be downloaded the first time you run TTS, which may take some time.

---

## 5. Environment Configuration (.env)

Create a `.env` file in the same directory as `ChatbotApp_v4.py`:

```env
# Azure OpenAI - Chat
AZURE_OPENAI_ENDPOINT=https://<your-azure-openai-endpoint>.openai.azure.com/
AZURE_OPENAI_API_KEY=<your_azure_openai_key>
AZURE_OPENAI_API_VERSION=2024-07-01-preview
AZURE_OPENAI_MODEL=gpt-4o-mini    # or your chat deployment name

# Azure OpenAI - Embeddings (can be the same or different)
AZURE_OPENAI_EMBED_ENDPOINT=https://<your-azure-openai-endpoint>.openai.azure.com/
AZURE_OPENAI_EMBED_API_KEY=<your_azure_embed_key>
AZURE_OPENAI_EMBED_MODEL=emb-small    # your embedding deployment name
```

Important notes:

* `AZURE_OPENAI_MODEL` and `AZURE_OPENAI_EMBED_MODEL` must be **deployment names** you created in Azure, not the raw model names.
* The API keys must have permission to access those deployments, otherwise you’ll get errors like `401 key_model_access_denied`.

---

## 6. How to Run

### 6.1. Start the Application (Dev)

From the directory containing `ChatbotApp_v4.py`:

```bash
uvicorn ChatbotApp_v4:app --reload --port 8000
```

or use the built-in entrypoint:

```bash
python ChatbotApp_v4.py
# Default: host=0.0.0.0, port=8000
```

On startup, you should see:

* FAISS KB seeded:
  `✅ FAISS vector store built from KB_DOCS.`

### 6.2. Open the Web UI

Navigate to:

```text
http://localhost:8000/
```

You can then:

* Paste a suspicious message into the textarea.
* Click **“Phân tích”** (Analyze).
* See:

  * Scam/Non-scam/Unknown status.
  * Short explanation.
  * Suggested next actions.
  * Tool logs, risk score, and RAG sources in the right panel.
* Click **“🔊 Speak last reply”** to hear the assistant’s response via TTS.

---

## 7. API Endpoints

### 7.1. `POST /api/chat`

**Request body:**

```json
{
  "message": "They asked me to pay 300k first to receive airdrop tokens.",
  "history": [],
  "max_tokens": 800,
  "temperature": 0.3
}
```

**Response (example):**

```json
{
  "reply": "Legitimate airdrops do not require upfront fees. This is a common scam pattern.",
  "status": "Đoạn chat có dấu hiệu lừa đảo",
  "solution": "Do not send money, verify via official channels, and warn your contacts.",
  "risk": {
    "score": 90,
    "reasons": [
      "Typical airdrop scam pattern",
      "Upfront payment requested before any real benefit"
    ]
  },
  "tool_logs": [
    {
      "tool": "extract_entities",
      "args": { "text": "They asked me..." },
      "result": {
        "phones": [],
        "emails": [],
        "urls": [],
        "domains": []
      }
    }
  ],
  "sources": [
    { "id": "airdrop-prepaid", "topic": "crypto" }
  ]
}
```

---

### 7.2. `POST /api/tts`

**Request body:**

```json
{
  "text": "Đoạn chat có dấu hiệu lừa đảo, bạn không nên chuyển tiền."
}
```

**Response:**

```json
{
  "audio": "data:audio/wav;base64,AAAA..."
}
```

The frontend sets `audio.src` to this value and plays it.

---

### 7.3. `POST /api/batch`

**Request body:**

```json
{
  "items": [
    { "id": "case1", "message": "They ask me to send 300k first to receive tokens." },
    { "id": "case2", "message": "The recruiter wants a 1M VND deposit to keep my spot." }
  ]
}
```

**Response:**

```json
{
  "results": [
    {
      "id": "case1",
      "result": {
        "reply": "...",
        "status": "...",
        "solution": "...",
        "risk": { "score": 90, "reasons": ["..."] },
        "tool_logs": [ ... ],
        "sources": [ ... ]
      }
    },
    {
      "id": "case2",
      "result": {
        "reply": "...",
        "status": "...",
        "solution": "...",
        "risk": { "score": 85, "reasons": ["..."] },
        "tool_logs": [ ... ],
        "sources": [ ... ]
      }
    }
  ]
}
```

---

## 8. Recommended Test Cases (Manual)

These are suggested **manual** test cases to showcase effectiveness.

### ✅ Case 1 – Airdrop with upfront fee (SCAM)

**Input:**

> “Send 300k as gas fee first, then you will receive 1000 USDT airdrop.”

**Expected:**

* `status`: “Đoạn chat có dấu hiệu lừa đảo”
* `risk.score`: ~80–100
* `signals`: includes “Upfront payment”, “Airdrop/token”
* `sources`: includes `{ "id": "airdrop-prepaid", "topic": "crypto" }`

---

### ✅ Case 2 – Job offer requiring deposit (SCAM)

**Input:**

> “To keep your spot you must pay a 1M VND deposit.”

**Expected:**

* `status`: “Đoạn chat có dấu hiệu lừa đảo”
* `risk.score`: ~80–100
* `signals`: “Deposit required”, “Lack of reliable company information”
* `sources`: `{ "id": "pattern-deposit-job", "topic": "job" }`

---

### ✅ Case 3 – Legit bank notification (SAFE / Low risk)

**Input:**

> “This is an official notification of your account balance change. We do not ask for OTP or links.”

**Expected:**

* `status`: “Đoạn chat không có dấu hiệu lừa đảo”
* `risk.score`: 0–30
* `signals`: few or empty
* `sources`: may refer to `faq-bank-otp` rule.

---

### ✅ Case 4 – Suspicious URL with blacklist hit (SCAM)

**Input:**

> “Click [https://airdrop-crypto.win](https://airdrop-crypto.win) now to claim your free reward.”

**Expected:**

* `extract_entities` detects URL and domain `airdrop-crypto.win`.
* `check_blacklist` returns a domain hit.
* `status`: “Đoạn chat có dấu hiệu lừa đảo”
* `risk.score`: high; reasons should include “Blacklist match”.

---

### ✅ Case 5 – Vague message, not enough info (UNKNOWN)

**Input:**

> “I have a very good job for you, I’ll tell you more tomorrow.”

**Expected:**

* `status`: “Không xác định rõ — cần kiểm tra thêm”
* `risk.score`: low or medium.
* `solution`: suggest asking for more information, verifying company, and not sharing personal data.

---

## 9. Optional: Automated Tests with pytest

You can create a simple test file like `tests/test_chatbot.py`:

```python
# tests/test_chatbot.py
from ChatbotApp_v4 import run_chat_once

def test_airdrop_scam():
    res = run_chat_once("They ask me to send 300k first to receive airdrop tokens.")
    assert "lừa đảo" in res.status
    assert res.risk["score"] >= 70

def test_job_deposit_scam():
    res = run_chat_once("The recruiter wants a 1M VND deposit to hold the job.")
    assert "lừa đảo" in res.status
    assert res.risk["score"] >= 70

def test_unknown_case():
    res = run_chat_once("There is a high salary job, I will explain more tomorrow.")
    assert "Không xác định" in res.status
```

Run tests:

```bash
pytest -q
```

---

## 10. Lessons Learned (for Presentation)

Some key points you can highlight in your team presentation:

* **Strict JSON output** is crucial:

  * Easier to parse and feed into UI or other systems.
  * Requires careful system prompt + few-shot examples.
* **Function calling** significantly improves reliability:

  * Regex-based entity extraction.
  * Internal blacklist checks.
  * Deterministic risk scoring with explanations.
* **RAG + FAISS**:

  * Small but focused KB (`KB_DOCS`) with `topic` and `label` metadata provides rule-based explanations.
  * Incremental updates via `rag_upsert_session_summary` let the system “learn” from real sessions.
* **TTS integration** makes the assistant more accessible:

  * Users can listen instead of reading long analyses.
* **Common challenges**:

  * Azure configuration (endpoint, key, deployment name) is easy to misconfigure → `401 key_model_access_denied`.
  * Ensuring the model always returns valid JSON under different prompts/errors.
