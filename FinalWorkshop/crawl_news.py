import os
import json
import time
import requests
from typing import List, Dict, Any

from dotenv import load_dotenv
from bs4 import BeautifulSoup

from openai import AzureOpenAI

from langchain_community.vectorstores import Chroma
from langchain.embeddings.base import Embeddings
from langchain.docstore.document import Document

# =====================
# 0) CONFIG CHUNG
# =====================
load_dotenv()

# Embedding (Azure) – KHỚP với ChatbotApp_v4
AZURE_OPENAI_EMBED_ENDPOINT = os.getenv("AZURE_OPENAI_EMBED_ENDPOINT")
AZURE_OPENAI_EMBED_API_KEY = os.getenv("AZURE_OPENAI_EMBED_API_KEY")
AZURE_OPENAI_EMBED_MODEL = os.getenv("AZURE_OPENAI_EMBED_MODEL", "text-embedding-3-small")

if not AZURE_OPENAI_EMBED_ENDPOINT or not AZURE_OPENAI_EMBED_API_KEY:
    raise RuntimeError("❌ Thiếu AZURE_OPENAI_EMBED_ENDPOINT hoặc AZURE_OPENAI_EMBED_API_KEY trong .env")

embed_client = AzureOpenAI(
    api_key=AZURE_OPENAI_EMBED_API_KEY,
    api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-07-01-preview"),
    azure_endpoint=AZURE_OPENAI_EMBED_ENDPOINT,
)

# Thư mục Chroma – nên để GIỐNG trong ChatbotApp_v4
PERSIST_DIR = "./chroma_db"
COLLECTION_NAME = "scam_news_vn"

MAX_DOCS = 10
MAX_CHARS_PER_DOC = 1500 


# =====================
# 1) Wrapper Embeddings Azure cho LangChain
# =====================
class AzureEmbeddings(Embeddings):
    """
    Wrapper Embeddings cho Azure OpenAI – dùng trong Chroma.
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


# =====================
# 2) DANH SÁCH URL BÁO UY TÍN VIỆT NAM
#    (từ khóa: "lừa đảo qua mạng")
# =====================
# Bạn có thể thay / thêm các link khác nếu muốn.
VN_NEWS_URLS: List[Dict[str, str]] = [
    # VNEXPRESS
    {
        "source": "vnexpress",
        "url": "https://vnexpress.net/truy-quet-hon-50-nguoi-trung-quoc-sang-viet-nam-lua-dao-qua-mang-4958201.html",
    },
    {
        "source": "vnexpress",
        "url": "https://vnexpress.net/canh-bao-tinh-trang-lua-dao-qua-mang-xa-hoi-4929065.html",
    },

    # TUỔI TRẺ
    {
        "source": "tuoitre",
        "url": "https://tuoitre.vn/ngay-cang-nhieu-nguoi-bi-lua-dao-quan-he-tinh-duc-tren-mang-20250103125144984.htm",
    },
    {
        "source": "tuoitre",
        "url": "https://tuoitre.vn/canh-bao-nhieu-chieu-tro-lua-dao-qua-mang-mang-ten-cong-an-vien-kiem-sat-20241210112236524.htm",
    },

    # THANH NIÊN
    {
        "source": "thanhnien",
        "url": "https://thanhnien.vn/canh-giac-thu-doan-lua-dao-qua-mang-tran-lan-185240423151810418.htm",
    },

    # LAO ĐỘNG
    {
        "source": "laodong",
        "url": "https://laodong.vn/phap-luat/canh-giac-cac-chieu-tro-lua-dao-qua-mang-xa-hoi-1414674.ldo",
    },

    # VTV
    {
        "source": "vtv",
        "url": "https://vtv.vn/phap-luat/canh-giac-thu-doan-lua-dao-chiem-doat-tai-san-qua-mang-20250408211109238.htm",
    },

    # CAND
    {
        "source": "cand",
        "url": "https://cand.com.vn/cong-nghe/canh-giac-voi-chieu-tro-lua-dao-qua-mang-xa-hoi-i738268/",
    },

    # BÁO CHÍNH PHỦ
    {
        "source": "baochinhphu",
        "url": "https://baochinhphu.vn/hon-400000-website-tai-khoan-mang-xa-hoi-nghi-lua-dao-bi-vo-hieu-hoa-102240907173336779.htm",
    },
]


# =====================
# 3) HÀM HỖ TRỢ CRAWL & LÀM SẠCH NỘI DUNG
# =====================

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36"
}


def fetch_html(url: str) -> str:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        print(f"⚠️  Lỗi khi tải {url}: {e}")
        return ""


def extract_article_text(html: str) -> Dict[str, str]:
    """
    Trích xuất title + nội dung chính từ HTML.
    Dùng chung cho nhiều trang VN (cách đơn giản: gom tất cả <p>).
    Bạn có thể custom theo từng domain nếu muốn chuẩn hơn.
    """
    soup = BeautifulSoup(html, "html.parser")

    # title
    title_tag = soup.find("h1")
    if not title_tag:
        title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""

    # ưu tiên thẻ <article>, nếu không có thì lấy toàn bộ <p>
    article = soup.find("article")
    if article:
        ps = article.find_all("p")
    else:
        ps = soup.find_all("p")

    paragraphs = []
    for p in ps:
        text = p.get_text(" ", strip=True)
        # lọc các đoạn quá ngắn hoặc vô nghĩa
        if len(text) > 40 and "javascript" not in text.lower():
            paragraphs.append(text)

    content = "\n".join(paragraphs).strip()
    return {"title": title, "content": content}


def short_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rsplit(" ", 1)[0] + "..."


# =====================
# 4) BUILD VECTOR DB TỪ NEWS
# =====================

def build_news_kb():
    print("🚀 Bắt đầu crawl bài báo 'lừa đảo qua mạng' từ các báo VN uy tín...")

    docs: List[Document] = []
    count = 0

    for item in VN_NEWS_URLS:
        if count >= MAX_DOCS:
            break

        src = item["source"]
        url = item["url"]
        print(f"\n➡️  Đang tải: [{src}] {url}")

        html = fetch_html(url)
        if not html:
            continue

        parsed = extract_article_text(html)
        title = parsed["title"]
        content = parsed["content"]

        if not content or len(content) < 300:
            print("⚠️  Bỏ qua vì nội dung quá ngắn / không lấy được.")
            continue

        content_short = short_text(content, MAX_CHARS_PER_DOC)

        meta = {
            "source": src,
            "url": url,
            "title": title,
            "topic": "online_scam",
            "label": "news",
        }

        doc = Document(page_content=content_short, metadata=meta)
        docs.append(doc)
        count += 1
        print(f"✅ Đã lấy bài: {title[:80]}... (len={len(content_short)})")

        # nghỉ 1s để tránh spam server báo
        time.sleep(1)

    if not docs:
        print("❌ Không có bài báo hợp lệ nào được thêm.")
        return

    print(f"\n📦 Tổng số bài hợp lệ: {len(docs)}")
    print(f"🧠 Đang nhúng embeddings và lưu vào Chroma ở thư mục: {PERSIST_DIR}")

    embeddings = AzureEmbeddings()

    # Nếu đã tồn tại DB -> nạp lên rồi add thêm
    if os.path.exists(PERSIST_DIR):
        vectordb = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=embeddings,
            persist_directory=PERSIST_DIR,
        )
        vectordb.add_documents(docs)
    else:
        vectordb = Chroma.from_documents(
            documents=docs,
            embedding=embeddings,
            collection_name=COLLECTION_NAME,
            persist_directory=PERSIST_DIR,
        )

    vectordb.persist()
    print("✅ Hoàn tất: Đã lưu KB báo chí lừa đảo vào ChromaDB.")


if __name__ == "__main__":
    build_news_kb()
