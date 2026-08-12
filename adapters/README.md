# Adapters 目录

> 每个子目录 = 一个独立的文本源适配器包

## 目录命名规范

- 使用**小写短横线**命名（如 `jisubei`、`hitokoto`、`wenlai`）
- 名称标识**源本身**，不带协议层级后缀（不出现 `l1`/`l3`/`rule`/`script` 等）
- 保持简短、可读、URL 友好

## 适配器包结构

```
<source-id>/
├── adapter.json       ← 清单：元数据 + 权限 + rights + 签名（必选）
├── code/
│   └── script.py      ← L3 脚本：fetch_entries() 入口（仅 ott-script 需要）
├── fixtures/          ← mock 数据 + 期望输出（推荐）
│   ├── responses/
│   └── expected.json
└── README.md          ← 来源说明、抓取许可、权限声明（推荐）
```

## 适配器类型与必选字段

| 类型 | `adapter.json.type` | 必选文件 | 需要签名 |
|:---|:---|:---|:---|
| `rule` (L1/L1.5) | `"rule"` | `code/rule.json` | ❌ |
| `script` (L3) | `"script"` | `code/script.py` | ✅ |
| `instance` (L0) | `"instance"` | 端点内联在 adapter.json | ❌ |

## 如何添加新适配器

详见 [docs/adding-a-source.md](../docs/adding-a-source.md)。
