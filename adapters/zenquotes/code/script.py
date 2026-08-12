"""zenquotes — 英文随机名言抓取脚本（L3，需签名仓库执行）。

来源：https://zenquotes.io/api/random（免费、无凭据、每次随机返回一句英文名言）。
入口：fetch_entries() -> list[dict]，返回标准化 OTT entry 列表。
"""

import httpx

API_URL = "https://zenquotes.io/api/random"
TIMEOUT = 15.0


def fetch_entries() -> list[dict]:
    """抓取一句随机英文名言并返回单条 entry。"""
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
        resp = client.get(API_URL)
        resp.raise_for_status()
        data = resp.json()

    if not isinstance(data, list) or not data:
        return []

    item = data[0]
    quote = str(item.get("q", "")).strip()
    author = str(item.get("a", "")).strip()
    if not quote:
        return []

    title = f"{author} — 英文名言" if author else "英文名言"
    return [
        {
            "title": title,
            "content": quote,
            "metadata": {
                "source_url": API_URL,
                "category": "quotes",
                "tags": ["quotes", "english"],
                "description": f"{author}：{quote[:80]}",
            },
        }
    ]
