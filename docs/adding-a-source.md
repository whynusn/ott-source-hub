# 如何添加新源

> 本指南教你如何向 `ott-source-hub` 添加一个新的文本源。

## 选择协议层级

根据目标 API 的复杂度选择合适的层级（从简到繁）：

| 层级 | 适用场景 | 示例 |
|:---|:---|:---|
| **L1** `ott-rule` | 简单 JSON API，固定提取路径 | 一言（hitokoto）、微博热搜 |
| **L1.5** `ott-rule` (schema v2) | 需要加密/编码/动态构造请求体 | 极速杯（AES-CBC 加密请求） |
| **L0** `ott-instance` | 已有 OTT Core 部署 | 自建文本服务 |
| **L2** `ott-bridge` | 需要用户本地凭据的实时 API | 晴发文（需 token） |
| **L3** `ott-script` | 复杂抓取逻辑，声明式无法表达 | 需要无头浏览器、多步认证 |

**优先选择低层级**：能用 L1 不用 L1.5，能用 L1.5 不用 L3。低层级更安全、更易维护、无需签名。

---

## 添加 L1/L1.5 源（ott-rule）

### 步骤

1. **创建目录**

   ```bash
   mkdir -p adapters/<source-id>
   ```

2. **编写 README.md**（来源说明 + 抓取许可）

3. **在 `ott-repo.json` 的 `sources[]` 添加条目**

### L1 示例（简单 JSON API）

```json
{
  "type": "ott-rule",
  "rule_id": "hitokoto",
  "label": "一言",
  "rule": {
    "kind": "json-api",
    "request": {
      "url": "https://v1.hitokoto.cn/?c=i",
      "method": "GET",
      "headers": { "Accept": "application/json" }
    },
    "extract": { "title": "$.from", "content": "$.hitokoto" },
    "transform": ["trim"],
    "permissions": { "network": ["v1.hitokoto.cn"] },
    "rights": { "min_api_level": 2 }
  },
  "tags": ["quote", "chinese"]
}
```

### L1.5 示例（需要加密/编码）

```json
{
  "type": "ott-rule",
  "rule_id": "jisubei",
  "label": "极速杯（赛文 API）",
  "rule": {
    "kind": "json-api",
    "request": {
      "url": "https://www.jsxiaoshi.com/index.php/Api/Text/getContent",
      "method": "POST",
      "headers": { "Content-Type": "application/json" },
      "body": null
    },
    "steps": [
      {
        "fn": "concat",
        "args": [
          "{\"0\": \"",
          {
            "fn": "regex_replace",
            "args": [
              {
                "fn": "base64_encode",
                "args": [
                  {
                    "fn": "aes_cbc_encrypt",
                    "args": [
                      { "fn": "utf8_encode", "args": ["<KEY>"] },
                      { "fn": "utf8_encode", "args": ["<IV>"] },
                      {
                        "fn": "utf8_encode",
                        "args": [
                          {
                            "fn": "concat",
                            "args": [
                              "{\"competitionType\": 0, ... , \"timestamp\": ",
                              { "fn": "str", "args": [{ "fn": "now_unix", "args": [] }] },
                              ", \"version\": \"v2.1.5\"}"
                            ]
                          }
                        ]
                      }
                    ]
                  }
                ]
              },
              "^.",
              ""
            ]
          },
          "\"}"
        ]
      }
    ],
    "permissions": { "network": ["www.jsxiaoshi.com"] },
    "rights": { "min_api_level": 2 },
    "extract": { "title": "$.msg.a_name", "content": "$.msg.0" }
  },
  "tags": ["typing", "jisubei", "chinese"]
}
```

### DSL 原语速查（L1.5）

| 类别 | 原语 |
|:---|:---|
| 字符串 | `concat`, `str`, `utf8_encode`, `utf8_decode` |
| 编码 | `base64_encode`, `base64_decode`, `url_encode`, `url_decode`, `hex_encode`, `hex_decode` |
| 加密 | `md5`, `sha1`, `sha256`, `hmac_sha256`, `aes_cbc_encrypt`, `aes_cbc_decrypt`, `xor` |
| 正则 | `regex_extract`, `regex_replace` |
| 时间 | `now_unix`, `now_iso` |
| 算术 | `add`, `sub`, `mul`, `div`, `mod`, `bit_and`, `bit_or`, `bit_xor`, `bit_shift` |
| 集合 | `list_get`, `list_len`, `list_join`, `dict_get` |
| 条件 | `if`, `eq`, `not` |

引擎约束：无循环、无变量赋值、单值 ≤1MB、步间 ≤2MB、深度 ≤32、调用 ≤1000、steps ≤8。

---

## 添加 L3 源（ott-script）

### 步骤

1. **创建目录结构**

   ```bash
   mkdir -p adapters/<source-id>/code adapters/<source-id>/fixtures/responses
   ```

2. **编写 `code/script.py`**

   必须定义 `fetch_entries() -> list[dict]`，返回标准化 entry 列表。

   ```python
   """<source-id> 抓取脚本"""

   import httpx

   def fetch_entries() -> list[dict]:
       """抓取并返回 entry 列表。"""
       with httpx.Client(timeout=15.0, follow_redirects=False) as client:
           resp = client.get("https://example.com/api")
           resp.raise_for_status()
           data = resp.json()

       return [
           {
               "title": item.get("title", ""),
               "content": item.get("content", ""),
               "metadata": {"source_url": "https://example.com"},
           }
           for item in data.get("items", [])
       ]
   ```

3. **编写 `adapter.json`**

   ```json
   {
     "protocol": "ott-adapter",
     "version": 1,
     "adapter_id": "<source-id>",
     "name": "展示名称",
     "repo_id": "io.github.whynusn.ott-source-hub",
     "type": "script",
     "description": "来源说明",
     "tags": ["tag1"],
     "rights": { "min_api_level": 2 },
     "permissions": { "network": ["example.com"] },
     "content": { "path": "code/script.py" },
     "checksum": "sha256:<64-hex>",
     "fixtures": "fixtures"
   }
   ```

4. **编写 fixtures**（mock 响应 + 期望输出）

5. **计算 checksum**

   ```bash
   python -c "import hashlib; print('sha256:' + hashlib.sha256(open('adapters/<source-id>/code/script.py','rb').read()).hexdigest())"
   ```

6. **签名**

   ```bash
   python scripts/adapter.py sign adapters/<source-id> --pubkey <pubkey> --secret-key <secret-key>
   ```

7. **在 `ott-repo.json` 的 `sources[]` 添加条目**

   ```json
   {
     "type": "ott-script",
     "url": "https://raw.githubusercontent.com/whynusn/ott-source-hub/main/adapters/<source-id>/code/script.py",
     "label": "展示名称",
     "checksum": "sha256:<64-hex>",
     "permissions": { "network": ["example.com"] },
     "rights": { "min_api_level": 2 },
     "tags": ["tag1"]
   }
   ```

---

## 验证

```bash
# 校验 manifest 结构
python -c "import json; d=json.load(open('ott-repo.json')); print('sources:', len(d['sources']))"

# 校验适配器包（需要 open-typing-texts 仓的 scripts/adapter.py）
python scripts/adapter.py validate adapters/<source-id>
```

## 提交

```bash
git add .
git commit -m "feat: add <source-id> source (L1.5 ott-rule)"
git push
```

更新 `ott-repo.json` 的 `updated_at` 字段为当前时间。
