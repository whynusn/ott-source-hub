# OTT Source Hub

> 通用 OTT 多源仓库 — 适配 L0/L1/L1.5/L2/L3 全层级协议

## 这是什么

一个遵循 [OTT Repo v1](https://github.com/whynusn/open-typing-texts) 协议的**通用去中心化文本源仓库**，供 [typetype](https://github.com/whynusn/typetype) 客户端订阅。

按协议层级分类管理多种文本源，支持无限扩展。每个源独立目录，职责清晰。

## 协议层级速查

| 层级 | 类型 | 能力 | 签名门槛 | 文件形式 |
|:---|:---|:---|:---|:---|
| **L0** | `ott-instance` | 指向 OTT Core 部署（Static/Service Profile） | ❌ 仅徽章 | 内联 |
| **L1** | `ott-rule` | 声明式提取（JSON 路径/正则/CSS 选择器 + 固定管道） | ❌ 仅徽章 | 内联 |
| **L1.5** | `ott-rule` (schema v2) | 受限 DSL 引擎（45 原语，无循环/无任意代码） | ❌ 仅徽章 | 内联 |
| **L2** | `ott-bridge` | 实时 API 桥接（需用户本地凭据） | ❌ 仅徽章 | 内联 |
| **L3** | `ott-script` | 受限 Python 沙箱（AST 白名单 + 子进程隔离） | ✅ 必须签名 | 外部 `.py` |

## 仓库结构

```
ott-source-hub/
├── ott-repo.json              ← 主 manifest（所有内联源 + 脚本引用）
├── adapters/                  ← 适配器包目录（按源分包）
│   ├── README.md              ← 如何添加新适配器
│   └── <source-id>/           ← 每个源独立目录（小写短横线命名）
│       ├── adapter.json       ← 适配器清单（元数据 + 权限 + rights + 签名）
│       ├── code/
│       │   └── script.py      ← L3 脚本（fetch_entries() 入口）
│       ├── fixtures/          ← mock 响应 + 期望输出（validate/debug 用）
│       │   ├── responses/
│       │   └── expected.json
│       └── README.md          ← 来源说明、抓取许可、权限声明
├── docs/
│   └── adding-a-source.md     ← 贡献指南：如何添加新源
└── README.md                  ← 本文件
```

## 设计原则

1. **一个源 = 一个目录** — 每个 `<source-id>/` 自包含，增删不影响其他源
2. **协议无关的命名** — 目录名用源的标识（如 `jisubei`、`hitokoto`），不带协议层级后缀
3. **L1.5 内联，L3 分包** — ott-rule 直接写在 manifest `sources[]` 里；ott-script 走适配器包（需要签名校验 + 文件校验和）
4. **manifest 是单一事实来源** — `ott-repo.json` 聚合所有源，typetype 只读这一个文件
5. **fixtures 随源** — mock 数据和期望输出放在源目录下，验证与源一起版本化

## 订阅方式

typetype → 设置 → 开源文库 → 添加源：

```
https://raw.githubusercontent.com/whynusn/ott-source-hub/main/ott-repo.json
```

## 相关仓库

- [typetype](https://github.com/whynusn/typetype) — 客户端
- [open-typing-texts](https://github.com/whynusn/open-typing-texts) — OTT 协议规范与 schema
