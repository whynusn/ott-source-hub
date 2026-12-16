# Adapters 目录

> 每个子目录 = 一个独立的文本源适配器包

## 目录命名规范

- 使用**小写短横线**命名（如 `jisubei`、`hitokoto`、`wenlai`）
- 名称标识**源本身**，不带协议层级后缀（不出现 `l1`/`l3`/`rule`/`script` 等）
- 保持简短、可读、URL 友好

## 适配器包结构

```
<source-id>/
├── adapter.json       ← 包清单：元数据 + 权限 + rights（必选；签名在仓库 manifest 层统一进行，包本身不单独签）
├── code/
│   ├── rule.json      ← 规则本体（仅 rule 类型）
│   └── script.py      ← L3 脚本：fetch_entries() 入口（仅 script 需要）
├── fixtures/          ← mock 数据 + 期望输出（推荐；script 必选）
│   ├── responses/
│   └── expected.json  ← 必须是列表，与 fetch_entries() 返回值同形
└── README.md          ← 来源说明、抓取许可、权限声明（推荐）
```

## 适配器类型与必选字段

| 类型 | `adapter.json.type` | 必选文件 | 说明 |
|:---|:---|:---|:---|
| `rule` (L1/L1.5) | `"rule"` | `code/rule.json` | 声明式规则；L1.5 在 rule 内含 `steps` |
| `bridge` (L2) | `"bridge"` | —（字段内联 adapter.json） | 实时 API 桥接：`bridge_kind` + `endpoint` |
| `script` (L3) | `"script"` | `code/script.py` + fixtures | 执行门槛是**仓库 manifest 签名** verified，非包单独签名 |
| `instance` (L0) | `"instance"` | 端点内联在 adapter.json | 指向已有 OTT Core 部署 |

> `ott-repo.json` 由 `tools/hub.py build` 从本目录各包聚合生成，是构建产物，勿手改。
> 添加新源的完整流程见 [docs/adding-a-source.md](../docs/adding-a-source.md)。
