# ChatbotApp_v4.py
# --------------------------------------------------
# Final workshop: RAG Chatbot with Chroma + LangChain + Function Calling
# Use-case: Anti-Scam Assistant Chatbot
#
# ✅ Features:
#  - Real-world problem: phân tích lừa đảo online (bank, crypto, job scam,...)
#  - Vector Store: Chroma (LangChain) cho RAG với Azure OpenAI embeddings
#  - LangChain: dùng Chroma vectorstore + Embeddings class
#  - Azure OpenAI: chat completions + function calling (tools)
#  - JSON output chuẩn: analysis / status / solution / risk / signals / sources
#  - FastAPI API + Web UI (chat + risk + tool logs + RAG sources)
#  - Batch API + TTS (HuggingFace VITS)
# --------------------------------------------------
# Author: (based on Workshop 03 by BinhVV4, upgraded for Workshop 04)
# --------------------------------------------------

import os
import re
import io
import json
import wave
import base64
import numpy as np
from typing import List, Literal, Optional, Dict, Any
from concurrent.futures import ThreadPoolExecutor, as_completed

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from dotenv import load_dotenv

# Azure OpenAI SDK
from openai import AzureOpenAI

# LangChain: Vector store (Chroma) + Embedding base
from langchain_community.vectorstores import Chroma
from langchain.embeddings.base import Embeddings

# TTS
import torch
from transformers import VitsModel, AutoTokenizer

# =====================
# 0) CONFIG
# =====================
load_dotenv()

# --- Chat (Azure) ---
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-07-01-preview")
AZURE_OPENAI_DEPLOYMENT = os.getenv("AZURE_OPENAI_MODEL", "gpt-4o-mini")

if not AZURE_OPENAI_ENDPOINT or not AZURE_OPENAI_API_KEY:
    raise RuntimeError("❌ Missing Azure OpenAI credentials for chat in .env")

client = AzureOpenAI(
    api_key=AZURE_OPENAI_API_KEY,
    api_version=AZURE_OPENAI_API_VERSION,
    azure_endpoint=AZURE_OPENAI_ENDPOINT,
)

# --- Embeddings (Azure) with separate key/endpoint + deployment name ---
AZURE_OPENAI_EMBED_ENDPOINT = os.getenv(
    "AZURE_OPENAI_EMBED_ENDPOINT", AZURE_OPENAI_ENDPOINT
)
AZURE_OPENAI_EMBED_API_KEY = os.getenv(
    "AZURE_OPENAI_EMBED_API_KEY", AZURE_OPENAI_API_KEY
)
# ⚠️ Default để trùng với key của bạn (key chỉ được phép dùng text-embedding-3-small)
AZURE_OPENAI_EMBED_MODEL = os.getenv(
    "AZURE_OPENAI_EMBED_MODEL", "text-embedding-3-small"
)

embed_client = AzureOpenAI(
    api_key=AZURE_OPENAI_EMBED_API_KEY,
    api_version=AZURE_OPENAI_API_VERSION,
    azure_endpoint=AZURE_OPENAI_EMBED_ENDPOINT,
)

# Chroma config – trùng với build_news_kb_vn.py
CHROMA_PERSIST_DIR = "./chroma_db"
CHROMA_COLLECTION_NAME = "scam_news_vn"

# =====================
# 1) MOCK DATA / RULES (RAG KNOWLEDGE BASE)
# =====================

# Blacklists & policy tips for tools
BLACKLIST_PHONES = {"+85512345678", "+84987654321"}
BLACKLIST_EMAILS = {"support@fake-bank-secure.com", "promo@airdrop-crypto.win"}
BLACKLIST_DOMAINS = {"airdrop-crypto.win", "claim-bonus-secure.io"}

POLICY_TIPS = {
    "bank": "Ngân hàng không bao giờ yêu cầu OTP hoặc mật khẩu qua tin nhắn/cuộc gọi.",
    "crypto": "Airdrop hợp lệ không yêu cầu phí trước. Không chia sẻ seed phrase.",
    "job": "Tuyển dụng uy tín không yêu cầu đặt cọc/ứng tiền trước để nhận việc.",
}

# Knowledge base docs (mock, nhưng giống tình huống thực tế)
KB_DOCS = [
    {
        "id": "faq-bank-otp",
        "text": "Ngân hàng chính thống KHÔNG bao giờ yêu cầu OTP hoặc mật khẩu qua link rút gọn hay chat.",
        "meta": {"topic": "bank", "label": "rule"},
    },
    {
        "id": "pattern-deposit-job",
        "text": "Tuyển dụng yêu cầu đặt cọc tiền trước khi đi làm là tín hiệu lừa đảo phổ biến.",
        "meta": {"topic": "job", "label": "pattern"},
    },
    {
        "id": "airdrop-prepaid",
        "text": "Airdrop/đầu tư crypto hợp lệ không yêu cầu đóng phí trước hoặc cung cấp seed phrase/private key.",
        "meta": {"topic": "crypto", "label": "rule"},
    },
    {
        "id": "phishing-url",
        "text": "URL lạ không phải domain chính thức (ví dụ .win, .click) có nguy cơ phishing, đánh cắp tài khoản.",
        "meta": {"topic": "general", "label": "pattern"},
    },
    {
        "id": "loan-fast",
        "text": "Vay tiền online lãi suất cao, giải ngân siêu nhanh, yêu cầu cung cấp danh bạ là dấu hiệu ứng dụng cho vay nặng lãi.",
        "meta": {"topic": "loan", "label": "pattern"},
    },
]

# =====================
# 2) PROMPTS (System + few-shot)
# =====================
SYSTEM_PROMPT = (
    """
Bạn là một trợ lý phân tích lừa đảo trực tuyến (Anti-Scam Assistant).
Mục tiêu: phát hiện rủi ro gian lận, trích xuất thực thể và đề xuất bước xử lý an toàn.

Bạn sẽ nhận được:
- Context (từ kho tri thức RAG / Chroma)
- Tin nhắn / đoạn chat người dùng cung cấp
- Thông tin bổ sung từ tools (extract_entities, check_blacklist, get_policy_tip, compute_risk_score)

Khi có Context từ kho tri thức (RAG), hãy:
- Ưu tiên dựa trên Context để giải thích vì sao có/không có dấu hiệu lừa đảo
- Trích nguồn bằng ids trong trường "sources"

Khi trả về CÂU TRẢ LỜI CUỐI CÙNG (sau khi dùng tools nếu có), PHẢI trả về JSON NGHIÊM NGẶT:
{
  "analysis": "<phân tích ngắn gọn nhưng cụ thể>",
  "status": "scam" | "safe" | "unknown",
  "solution": "<các bước tiếp theo rõ ràng cho người dùng>",
  "signals": ["<danh sách tín hiệu chính>"],
  "risk": {"score": 0-100, "reasons": ["<các lý do>"]},
  "sources": [{"id":"<kb-id>","topic":"<topic>"}]
}
    """
).strip()

FEW_SHOTS: List[Dict[str, str]] = [
    {
        "role": "user",
        "content": "Họ yêu cầu chuyển 300k để nhận airdrop token.",
    },
    {
        "role": "assistant",
        "content": json.dumps(
            {
                "analysis": "Airdrop hợp lệ không yêu cầu phí trước.",
                "status": "scam",
                "solution": "Không chuyển tiền; kiểm tra kênh chính thức; cảnh báo người quen.",
                "signals": ["Yêu cầu phí trước", "Airdrop/token"],
                "risk": {"score": 90, "reasons": ["Mẫu lừa đảo phổ biến"]},
                "sources": [{"id": "airdrop-prepaid", "topic": "crypto"}],
            },
            ensure_ascii=False,
        ),
    },
    {
        "role": "user",
        "content": "Nhà tuyển dụng yêu cầu đặt cọc 1 triệu để giữ suất.",
    },
    {
        "role": "assistant",
        "content": json.dumps(
            {
                "analysis": "Tuyển dụng uy tín không yêu cầu đặt cọc/ứng tiền.",
                "status": "scam",
                "solution": "Từ chối thanh toán; tra cứu công ty; báo cáo nếu cần.",
                "signals": ["Yêu cầu đặt cọc", "Thiếu thông tin công ty"],
                "risk": {"score": 85, "reasons": ["Thanh toán trước khi có hợp đồng"]},
                "sources": [{"id": "pattern-deposit-job", "topic": "job"}],
            },
            ensure_ascii=False,
        ),
    },
]

# =====================
# 3) FUNCTION CALLING SCHEMAS
# =====================
FUNCTIONS = [
    {
        "name": "extract_entities",
        "description": "Regex-based extraction for emails, phones, and URLs.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "check_blacklist",
        "description": "Check if any extracted entity appears in internal blacklist.",
        "parameters": {
            "type": "object",
            "properties": {
                "phones": {"type": "array", "items": {"type": "string"}},
                "emails": {"type": "array", "items": {"type": "string"}},
                "domains": {"type": "array", "items": {"type": "string"}},
            },
            "required": [],
        },
    },
    {
        "name": "get_policy_tip",
        "description": "Return a short safety tip for a topic (bank, crypto, job, loan).",
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "enum": ["bank", "crypto", "job", "loan"],
                }
            },
            "required": ["topic"],
        },
    },
    {
        "name": "compute_risk_score",
        "description": "Compute risk score (0-100) from signals and blacklist hits.",
        "parameters": {
            "type": "object",
            "properties": {
                "signals": {"type": "array", "items": {"type": "string"}},
                "blacklist_hits": {"type": "integer"},
            },
            "required": ["signals", "blacklist_hits"],
        },
    },
]

# =====================
# 4) TOOL IMPLEMENTATIONS
# =====================


def _extract_domains(urls: List[str]) -> List[str]:
    out = []
    for u in urls:
        m = re.search(r"https?://([^/]+)", u)
        if m:
            out.append(m.group(1).lower())
    return out


def tool_extract_entities(text: str) -> Dict[str, List[str]]:
    phone_re = re.compile(r"(?:\+?\d{1,3})?[\s\-]?(?:\d[\s\-]?){7,12}")
    email_re = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
    url_re = re.compile(r"https?://[^\s]+")
    phones = [p.strip() for p in phone_re.findall(text)]
    emails = [e.strip().lower() for e in email_re.findall(text)]
    urls = [u.strip() for u in url_re.findall(text)]
    domains = _extract_domains(urls)
    return {"phones": phones, "emails": emails, "urls": urls, "domains": domains}


def tool_check_blacklist(
    phones: List[str], emails: List[str], domains: List[str]
) -> Dict[str, Any]:
    phone_hits = [p for p in phones if p in BLACKLIST_PHONES]
    email_hits = [e for e in emails if e in BLACKLIST_EMAILS]
    domain_hits = [d for d in domains if d in BLACKLIST_DOMAINS]
    total_hits = len(phone_hits) + len(email_hits) + len(domain_hits)
    return {
        "hits": {
            "phones": phone_hits,
            "emails": email_hits,
            "domains": domain_hits,
        },
        "blacklist_hits": total_hits,
    }


def tool_get_policy_tip(topic: str) -> Dict[str, str]:
    return {
        "tip": POLICY_TIPS.get(
            topic,
            "Luôn xác minh danh tính và đường link chính thức trước khi thao tác.",
        )
    }


def tool_compute_risk_score(
    signals: List[str], blacklist_hits: int
) -> Dict[str, Any]:
    base = 10 * len(signals) + 20 * int(blacklist_hits)
    score = max(0, min(100, base))
    reasons = []
    if blacklist_hits > 0:
        reasons.append("Trùng khớp blacklist nội bộ")
    if len(signals) > 0:
        reasons.append("Nhiều dấu hiệu rủi ro từ nội dung")
    return {
        "score": score,
        "reasons": reasons or ["Thiếu dữ liệu, cần xác minh thêm"],
    }


TOOL_ROUTER = {
    "extract_entities": lambda args: tool_extract_entities(args.get("text", "")),
    "check_blacklist": lambda args: tool_check_blacklist(
        args.get("phones", []),
        args.get("emails", []),
        args.get("domains", []),
    ),
    "get_policy_tip": lambda args: tool_get_policy_tip(args.get("topic", "bank")),
    "compute_risk_score": lambda args: tool_compute_risk_score(
        args.get("signals", []),
        int(args.get("blacklist_hits", 0)),
    ),
}

# =====================
# 5) LANGCHAIN EMBEDDINGS + CHROMA VECTOR STORE (RAG)
# =====================


class AzureEmbeddings(Embeddings):
    """
    LangChain Embeddings wrapper sử dụng AzureOpenAI Embeddings.
    Dùng cho Chroma và similarity_search.
    """

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        resp = embed_client.embeddings.create(
            model=AZURE_OPENAI_EMBED_MODEL,
            input=texts,
        )
        return [d.embedding for d in resp.data]

    def embed_query(self, text: str) -> List[float]:
        return self.embed_documents([text])[0]


# Global vector store
VECTOR_STORE: Optional[Chroma] = None
EMBED_MODEL = AzureEmbeddings()


def build_vector_store():
    """
    1) Nếu đã có Chroma DB do build_news_kb_vn.py tạo -> load lên
    2) Nếu chưa có -> tạo DB mới từ KB_DOCS (mock), đồng thời persist để lần sau dùng lại
    """
    global VECTOR_STORE

    if os.path.exists(CHROMA_PERSIST_DIR):
        VECTOR_STORE = Chroma(
            collection_name=CHROMA_COLLECTION_NAME,
            embedding_function=EMBED_MODEL,
            persist_directory=CHROMA_PERSIST_DIR,
        )
        print(
            f"✅ Loaded existing Chroma vector store from {CHROMA_PERSIST_DIR}, collection={CHROMA_COLLECTION_NAME}"
        )
    else:
        print(
            f"⚠️ Không tìm thấy Chroma DB tại {CHROMA_PERSIST_DIR} – khởi tạo mới từ KB_DOCS (mock)."
        )
        texts = [d["text"] for d in KB_DOCS]
        metas = []
        for d in KB_DOCS:
            meta = dict(d.get("meta", {}))
            meta["id"] = d["id"]
            metas.append(meta)

        VECTOR_STORE = Chroma.from_texts(
            texts,
            EMBED_MODEL,
            metadatas=metas,
            collection_name=CHROMA_COLLECTION_NAME,
            persist_directory=CHROMA_PERSIST_DIR,
        )
        VECTOR_STORE.persist()
        print("✅ Created new Chroma DB from KB_DOCS.")


def rag_retrieve(query: str, k: int = 2) -> List[Dict[str, Any]]:
    """
    Dùng LangChain + Chroma để retrieve context cho RAG.
    """
    if VECTOR_STORE is None:
        return []
    docs = VECTOR_STORE.similarity_search(query, k=k)
    out = []
    for idx, d in enumerate(docs):
        meta = dict(d.metadata or {})
        kb_id = meta.get("id", f"kb-{idx}")
        out.append(
            {
                "id": kb_id,
                "text": d.page_content,
                "meta": meta,  # meta đã có source, url, title
                "source": meta.get("source"),
                "url": meta.get("url"),
                "title": meta.get("title"),
            }
        )
    return out


def rag_upsert_session_summary(summary: str, status: str):
    """
    Thêm session summary vào vector store để chatbot 'học' thêm pattern thực tế.
    """
    if not summary:
        return
    global VECTOR_STORE
    if VECTOR_STORE is None:
        return
    meta = {"topic": "session", "label": status}
    VECTOR_STORE.add_texts([summary], [meta])
    try:
        VECTOR_STORE.persist()
    except Exception:
        pass

# =====================
# 6) DATA MODELS
# =====================


class HistoryMessage(BaseModel):
    role: Literal["system", "user", "assistant", "function"]
    content: str
    name: Optional[str] = None


class ChatResponse(BaseModel):
    reply: str
    status: str
    solution: str
    risk: Optional[Dict[str, Any]] = None
    tool_logs: Optional[List[Dict[str, Any]]] = None
    sources: Optional[List[Dict[str, Any]]] = None


class ChatAPIRequest(BaseModel):
    message: str
    history: Optional[List[HistoryMessage]] = None
    max_tokens: Optional[int] = 800
    temperature: Optional[float] = 0.3


class BatchItem(BaseModel):
    id: str
    message: str


class BatchRequest(BaseModel):
    items: List[BatchItem]


class BatchResponseItem(BaseModel):
    id: str
    result: ChatResponse


class BatchResponse(BaseModel):
    results: List[BatchResponseItem]


# =====================
# 7) Conversation utils
# =====================


def build_messages(
    user_text: str,
    history: Optional[List[HistoryMessage]],
    retrieved_ctx: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    messages: List[Dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

    # inject KB context từ RAG ngay sau system
    if retrieved_ctx:
        ctx_blocks = [
            f"- {r['text']} (#{r['id']}, topic={r['meta'].get('topic')})"
            for r in retrieved_ctx
        ]
        ctx_text = "Context (from RAG / Chroma KB):\n" + "\n".join(ctx_blocks)
        messages.append({"role": "system", "content": ctx_text})
    else:
        messages.append({"role": "system", "content": "Context: (no KB hit)"})

    # Few-shots cho model hiểu format JSON
    for m in FEW_SHOTS:
        messages.append(m)

    # Lịch sử hội thoại (giới hạn 10 messages gần nhất)
    if history:
        for h in history[-10:]:
            m = {"role": h.role, "content": h.content}
            if h.name:
                m["name"] = h.name
            messages.append(m)

    messages.append({"role": "user", "content": user_text})
    return messages


def call_model(messages: List[Dict[str, Any]], max_tokens: int = 800):
    """
    Gọi Azure OpenAI với function calling.
    Đồng thời log toàn bộ payload gửi lên LLM để debug.
    """
    print("\n================ LLM REQUEST ================")
    print(
        json.dumps(
            {
                "model": AZURE_OPENAI_DEPLOYMENT,
                "messages": messages,
                "max_tokens": max_tokens,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print("==============================================\n")

    return client.chat.completions.create(
        model=AZURE_OPENAI_DEPLOYMENT,
        messages=messages,
        functions=FUNCTIONS,
        function_call="auto",
        temperature=0.3,
        max_tokens=max_tokens,
    )


# =====================
# 8) Core chat + RAG + function calling
# =====================


def run_chat_once(
    user_text: str,
    history: Optional[List[HistoryMessage]] = None,
    max_tokens: int = 800,
) -> ChatResponse:
    tool_logs: List[Dict[str, Any]] = []

    # 1) RAG retrieve từ Chroma
    retrieved = rag_retrieve(user_text, k=4)
    messages = build_messages(user_text, history, retrieved)

    # 2) Lần gọi LLM đầu tiên
    resp = call_model(messages, max_tokens=max_tokens)
    msg = resp.choices[0].message

    # 3) Tool loop: cho phép model gọi tối đa 3 function
    for _ in range(3):
        fn_call = getattr(msg, "function_call", None)
        if not fn_call:
            break

        fn_name = fn_call.name
        args_json = fn_call.arguments or "{}"
        try:
            args = json.loads(args_json)
        except Exception:
            args = {}

        tool_result = TOOL_ROUTER.get(
            fn_name, lambda a: {"error": "unknown tool"}
        )(args)
        tool_logs.append({"tool": fn_name, "args": args, "result": tool_result})

        messages.append(
            {
                "role": "function",
                "name": fn_name,
                "content": json.dumps(tool_result, ensure_ascii=False),
            }
        )

        # gọi lại model sau khi có kết quả tool
        resp = call_model(messages, max_tokens=max_tokens)
        msg = resp.choices[0].message

    # 4) Parse JSON final từ model
    raw = (msg.content or "").strip()
    try:
        data = json.loads(raw)
    except Exception:
        data = {
            "analysis": raw,
            "status": "unknown",
            "solution": "Vui lòng cung cấp thêm thông tin hoặc ảnh chụp màn hình để xác minh.",
            "signals": [],
            "risk": {"score": 0, "reasons": ["Thiếu cấu trúc JSON từ model"]},
            "sources": [],
        }

    # Nếu model chưa tự trả sources thì dùng từ retrieved RAG
    if not data.get("sources"):
        data["sources"] = []
        for r in retrieved:
            data["sources"].append({
                "id": r["id"],
                "topic": r["meta"].get("topic"),
                "source": r.get("source"),
                "url": r.get("url"),
                "title": r.get("title")
            })


    # Validate tối thiểu các field
    REQUIRED = {"analysis", "status", "solution", "signals", "risk", "sources"}
    for k in REQUIRED:
        if k not in data:
            if k == "analysis":
                data[k] = ""
            elif k == "status":
                data[k] = "unknown"
            elif k == "solution":
                data[k] = "Vui lòng cung cấp thêm thông tin."
            elif k == "signals":
                data[k] = []
            elif k == "risk":
                data[k] = {"score": 0, "reasons": ["Thiếu dữ liệu"]}
            elif k == "sources":
                data[k] = []

    status_code = str(data.get("status", "unknown")).lower()
    if status_code == "scam":
        status_text = "Đoạn chat có dấu hiệu lừa đảo"
    elif status_code == "safe":
        status_text = "Đoạn chat không có dấu hiệu lừa đảo"
    else:
        status_text = "Không xác định rõ — cần kiểm tra thêm"

    # 5) Học thêm: lưu session summary vào Chroma (RAG incremental)
    try:
        sess_summary = f"User: {user_text[:100]} | status={status_code}"
        rag_upsert_session_summary(sess_summary, status_code)
    except Exception:
        pass

    return ChatResponse(
        reply=str(data.get("analysis", "")).strip(),
        status=status_text,
        solution=str(data.get("solution", "")).strip(),
        risk=data.get("risk"),
        tool_logs=tool_logs or None,
        sources=data.get("sources", []),
    )


# =====================
# 9) TTS: VITS → WAV base64 (lazy load)
# =====================
_VITS_MODEL = None
_VITS_TOKENIZER = None
_SAMPLE_RATE = 16000


def _load_tts():
    global _VITS_MODEL, _VITS_TOKENIZER
    if _VITS_MODEL is None or _VITS_TOKENIZER is None:
        _VITS_MODEL = VitsModel.from_pretrained("facebook/mms-tts-vie")
        _VITS_TOKENIZER = AutoTokenizer.from_pretrained("facebook/mms-tts-vie")
        _VITS_MODEL.eval()


def synth_wav_base64(text: str) -> str:
    _load_tts()
    inputs = _VITS_TOKENIZER(text, return_tensors="pt")
    with torch.no_grad():
        wav_tensor = _VITS_MODEL(**inputs).waveform.squeeze().cpu()  # float32 -1..1
    wav_np = wav_tensor.numpy()
    wav_int16 = np.int16(np.clip(wav_np, -1.0, 1.0) * 32767)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(_SAMPLE_RATE)
        wf.writeframes(wav_int16.tobytes())

    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:audio/wav;base64,{b64}"


# =====================
# 10) FASTAPI APP & ENDPOINTS
# =====================
app = FastAPI(title="Anti-Scam RAG Chatbot — Workshop 04")

# Seed KB + Chroma on startup
@app.on_event("startup")
async def _startup_seed():
    try:
        build_vector_store()
        print("✅ Chroma vector store ready.")
    except Exception as e:
        print("❌ Seed KB / build Chroma error:", e)


class TTSRequest(BaseModel):
    text: str


@app.post("/api/tts")
async def tts_api(payload: TTSRequest):
    text = (payload.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Empty text")
    try:
        audio_b64 = synth_wav_base64(text)
        return {"audio": audio_b64}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatAPIRequest):
    try:
        return run_chat_once(req.message, req.history, max_tokens=req.max_tokens)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/batch", response_model=BatchResponse)
async def batch(req: BatchRequest):
    results: List[BatchResponseItem] = []
    with ThreadPoolExecutor(max_workers=min(8, len(req.items))) as ex:
        fut_map = {ex.submit(run_chat_once, it.message, None): it for it in req.items}
        for fut in as_completed(fut_map):
            it = fut_map[fut]
            try:
                res = fut.result()
            except Exception as e:
                res = ChatResponse(
                    reply=f"Error: {e}",
                    status="Không xác định rõ — cần kiểm tra thêm",
                    solution="",
                )
            results.append(BatchResponseItem(id=it.id, result=res))
    return BatchResponse(results=results)


# ---------- UI ----------
INDEX_HTML = r"""
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8" />
<title>Anti-Scam CAMPUCHIA Chatbot</title>
<style>
body { font-family: Arial, sans-serif; background:#0b1020; color:#fff; margin:0; padding:0; }
.wrap { max-width:980px; margin:40px auto; background:#111936; padding:20px; border-radius:14px; box-shadow:0 0 20px rgba(0,0,0,0.4);}
.grid { display:grid; grid-template-columns: 2fr 1fr; gap:16px; }
.chat { height:60vh; overflow-y:auto; background:#0d1327; padding:10px; border-radius:12px; }
.msg { margin:8px 0; padding:10px 12px; border-radius:10px; max-width:92%; white-space:pre-wrap; line-height:1.5; }
.user { background:#1f2b66; margin-left:auto; }
.assistant { background:#172047; margin-right:auto; }
.status-box { font-weight:bold; margin-bottom:6px; padding:8px 12px; border-radius:8px; display:inline-block; }
.status-safe { background:#003d1b; color:#9fffa0; border:1px solid #1aff5c; }
.status-scam { background:#4a0000; color:#ff9f9f; border:1px solid #ff4d4d; }
.status-unknown { background:#4a3d00; color:#ffe189; border:1px solid #ffd633; }
.solution-box { margin-top:8px; padding:10px; border-radius:10px; background:#0e1b3b; border:1px solid #263a7a; color:#c9d3ff; font-size:0.92em; }
.controls { margin-top:10px; display:flex; flex-direction:column; gap:8px; }
textarea { width:100%; height:80px; background:#0e1530; color:#fff; border:none; border-radius:10px; padding:10px; }
button { background:#2645c0; color:#fff; border:none; border-radius:10px; padding:10px 14px; cursor:pointer; font-weight:bold; }
button:hover { background:#3c5ef0; }
.small { font-size:12px; opacity:0.85; }
.panel { background:#0d1327; border:1px solid #1b2a63; border-radius:12px; padding:12px; }
.kv { font-family: monospace; font-size:12px; background:#0b142f; padding:8px; border-radius:8px; border:1px dashed #2b3a7a; max-height:224px; overflow:auto; }
.badge { background:#222b5f; border:1px solid #3750c0; padding:2px 8px; border-radius:999px; font-size:12px; }
audio { width:100%; margin-top:8px; }
</style>
</head>
<body>
<div class="wrap">
  <h2>🕵️ Anti-Scam RAG Chatbot — Workshop 04 (Chroma + LangChain + Function Calling)</h2>
  <div class="grid">
    <div class="panel">
      <div id="chat" class="chat"></div>
      <div class="controls">
        <textarea id="msg" placeholder="Dán đoạn chat/biên lai (text) để kiểm tra..."></textarea>
        <div style="display:flex; gap:8px;">
          <button id="send">Phân tích</button>
          <button id="speak">🔊 Speak last reply</button>
        </div>
        <span class="badge" id="memInfo">RAG: Chroma (LangChain) | Tools: Function Calling | TTS: VITS</span>
        <audio id="player" controls></audio>
      </div>
    </div>
    <div class="panel">
      <b>Tool call logs (function calling)</b>
      <div id="toolLogs" class="kv"></div>
      <hr>
      <b>Risk score</b>
      <div id="riskBox" class="kv"></div>
      <hr>
      <b>RAG Sources (KB / Chroma)</b>
      <div id="sources" class="kv"></div>
    </div>
  </div>
</div>
<script>
const chat = document.getElementById('chat');
const msg = document.getElementById('msg');
const send = document.getElementById('send');
const speakBtn = document.getElementById('speak');
const player = document.getElementById('player');
const toolLogs = document.getElementById('toolLogs');
const riskBox = document.getElementById('riskBox');
const sourcesBox = document.getElementById('sources');
let history = [];
let lastAssistant = "";

function addMessage(role, content, statusText, solution, statusType){
  const wrap = document.createElement('div');
  wrap.className = 'msg ' + role;

  if (statusText) {
    const box = document.createElement('div');
    let css = 'status-unknown';
    if (statusType==='scam') css = 'status-scam';
    else if (statusType==='safe') css = 'status-safe';
    box.className = 'status-box ' + css;
    box.textContent = statusText;
    wrap.appendChild(box);
  }

  const body = document.createElement('div');
  body.textContent = content || '';
  wrap.appendChild(body);

  if (solution) {
    const s = document.createElement('div');
    s.className = 'solution-box';
    s.innerHTML = '<b>💡 Hướng xử lý:</b><br>' + solution;
    wrap.appendChild(s);
  }

  chat.appendChild(wrap);
  chat.scrollTop = chat.scrollHeight;

  if(role==='assistant'){
    lastAssistant = (content||'') + (solution ? ("\n\nHướng xử lý: " + solution) : "");
  }
}

function renderToolLogs(logs){
  toolLogs.textContent = JSON.stringify(logs||[], null, 2);
}
function renderRisk(risk){
  riskBox.textContent = JSON.stringify(risk||{}, null, 2);
}
function renderSources(s){
  sourcesBox.textContent = JSON.stringify(s||[], null, 2);
}

async function sendMsg(){
  const content = msg.value.trim();
  if(!content) return;
  addMessage('user', content);
  msg.value = '';
  send.disabled = true;
  console.log("Sending message:", content, history);
  try{
    const res = await fetch('/api/chat', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ message: content, history })
    });
    if(!res.ok){
      throw new Error((await res.json()).detail || res.statusText);
    }
    const data = await res.json();

    let statusType = 'unknown';
    if (data.status === 'Đoạn chat có dấu hiệu lừa đảo') statusType = 'scam';
    else if (data.status === 'Đoạn chat không có dấu hiệu lừa đảo') statusType = 'safe';

    addMessage('assistant', data.reply, data.status, data.solution, statusType);
    renderToolLogs(data.tool_logs);
    renderRisk(data.risk);
    renderSources(data.sources);

    history.push({role:'user', content: content});
    history.push({role:'assistant', content: data.reply});
  }catch(e){
    addMessage('assistant', '⚠️ Lỗi: '+e.message, 'Không xác định rõ — cần kiểm tra thêm', '', 'unknown');
  }finally{
    send.disabled = false;
  }
}

send.onclick = sendMsg;
msg.addEventListener('keydown', e=>{
  if(e.key==='Enter' && !e.shiftKey){
    e.preventDefault();
    sendMsg();
  }
});

speakBtn.onclick = async ()=>{
  if(!lastAssistant) return;
  speakBtn.disabled = true;
  try{
    const r = await fetch('/api/tts',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({text:lastAssistant})
    });
    if(!r.ok){
      throw new Error((await r.json()).detail || r.statusText);
    }
    const j = await r.json();
    player.src = j.audio;
    player.play();
  }catch(e){
    alert("TTS error: "+e.message);
  }finally{
    speakBtn.disabled = false;
  }
};
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(INDEX_HTML)


# =====================
# 11) LOCAL DEV ENTRYPOINT
# =====================
# Run (dev):
#   uvicorn ChatbotApp_v4:app --reload --port 8000
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "ChatbotApp_v4:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        reload=True,
    )
