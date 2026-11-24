# OTT Source Hub

> 通用 OTT 多源仓库 — 适配 L0/L1/L1.5/L2/L3 全层级协议

## 这是什么

一个遵循 [OTT Repo v1](https://github.com/whynusn/open-typing-texts) 协议的**通用去中心化文本源仓库**，供 [typetype](https://github.com/whynusn/typetype) 客户端订阅。

按协议层级分类管理多种文本源，支持无限扩展。每个源独立目录，职责清晰。

## 当前可用源（2026-08-12）

| 层级 | 类型 | 源 | 说明 | 动态 |
|:---|:---|:---|:---|:---|
| **L1** | `ott-rule` | 一言（中文句子） | `v1.hitokoto.cn/?c=i` 随机一言 | ✅ 每次拉取变化 |
| **L1** | `ott-rule` | 英文笑话（jokeapi） | `v2.jokeapi.dev` 随机英文笑话（Programming/Misc/Pun，safe-mode） | ✅ 每次拉取变化 |
| **L1.5** | `ott-rule` (DSL) | 极速杯（赛文 API） | AES-CBC 加密请求构造当日文本 | ✅ 每日文本变化 |
| **L2** | `ott-bridge` | 今日诗词（古诗） | `v1.jinrishici.com/all.json` 随机古诗 | ✅ 每次拉取变化 |
| **L3** | `ott-script` | 英文名言（zenquotes） | `zenquotes.io` 随机英文名言，签名执行 | ✅ 每次拉取变化 |
| **L1** | `ott-instance`（static） | 社区文本库 | 本仓 `texts/` 投稿文本（公有领域 / 开源许可），静态分发 | ❌ 内容随投稿更新 |

> L0（`ott-instance`）为指向现有 OTT Core 部署的静态端点，本仓库当前无托管实例，故暂未列出；L0 源的接入路径见 `docs/adding-a-source.md`。社区文本库同样是 `ott-instance`（static profile），但文本由本仓 `texts/` 直接托管——投稿指南见 `texts/README.md`。

## 协议层级速查

| 层级 | 类型 | 能力 | 签名门槛 | 文件形式 |
|:---|:---|:---|:---|:---|
| **L0** | `ott-instance` | 指向 OTT Core 部署（Static/Service Profile） | ❌ 仅徽章 | 内联 |
| **L1** | `ott-rule` | 声明式提取（JSON 路径/正则/CSS 选择器 + 固定管道） | ❌ 仅徽章 | 内联 |
| **L1.5** | `ott-rule` (schema v2) | 受限 DSL 引擎（45 原语，无循环/无任意代码） | ❌ 仅徽章 | 内联 |
| **L2** | `ott-bridge` | 实时 API 桥接（需用户本地凭据） | ❌ 仅徽章 | 内联 |
| **L3** | `ott-script` | 受限 Python 沙箱（AST 白名单 + 子进程隔离） | ✅ **必须签名** | 外部 `.py` |

## 仓库结构

```
ott-source-hub/
├── hub.config.json            ← 仓库级元数据（名称/维护者/镜像/签名公钥/源顺序）
├── ott-repo.json              ← 主 manifest（构建产物：由 tools/hub.py 生成，勿手改）
├── claims.json                ← 源认领登记（机器可读，validate 强制校验，见 docs/claiming-a-source.md）
├── .github/
│   ├── workflows/ci.yml       ← CI（validate / texts / build --check / verify / fixtures + schema）
│   └── ISSUE_TEMPLATE/        ← L0 建议模板（文本想要 / 做源想要）与举报模板
├── NOTICE                     ← 权利归属说明（各源 license/provenance、规则不等于内容）
├── TAKEDOWN.md                ← 下架流程（源/文本下架、申诉、公示）
├── tools/
│   └── hub.py                 ← 仓库工具（build/validate/verify/fixtures/sign/new-source，零依赖）
├── adapters/                  ← 适配器包目录（唯一事实来源，按源分包）
│   ├── README.md              ← 包结构规范
│   └── <source-id>/           ← 每个源独立目录（小写短横线命名）
│       ├── adapter.json       ← 包清单（元数据 + 权限 + rights）
│       ├── README.md          ← 来源说明、抓取许可、权限声明
│       ├── code/              ← rule.json（规则源）或 script.py（脚本源）
│       └── fixtures/          ← mock 响应 + 期望输出
├── docs/
│   ├── adding-a-source.md     ← 贡献指南：如何添加新源
│   ├── claiming-a-source.md   ← 认领指南：如何认领一个源、认领何时失效
│   ├── scaffold/              ← L2 脚手架页（GitHub Pages 纯静态页，表单 → adapter 包 → 一键开 PR）
│   │   ├── index.html         ← 页面（无外部资源）
│   │   ├── scaffold.js        ← 纯逻辑（浏览器 + node 共用，tools/test_scaffold.py 门禁）
│   │   └── README.md          ← 托管 / 机制 / 作用域说明
├── texts/                     ← L1 社区文本库（投稿见 texts/README.md）
│   ├── README.md              ← 投稿指南 + front-matter 规范
│   ├── *.txt                  ← 投稿正文（front-matter + 正文，唯一事实来源）
│   ├── deny-list.txt          ← 拒绝清单（不收的来源/关键词）
│   ├── compliance-words.txt   ← 合规扫描词表
│   ├── entries.json           ← 构建产物：条目摘要（勿手改）
│   ├── entries/<id>.json      ← 构建产物：条目详情（勿手改）
│   ├── segments/<rev>/<n>.txt ← 构建产物：长文分段（勿手改）
│   ├── sources.json           ← 构建产物：源描述（勿手改）
│   └── ott.json               ← 构建产物：profile 能力声明（勿手改）
└── README.md                  ← 本文件
```

## 设计原则

1. **一个源 = 一个目录** — 每个 `<source-id>/` 自包含，增删不影响其他源
2. **协议无关的命名** — 目录名用源的标识（如 `jisubei`、`hitokoto`），不带协议层级后缀
3. **adapter 包是唯一事实来源** — 源的定义只写在 `adapters/<source-id>/` 里；任何层级的源都以包形式存在，不再内联进 manifest
4. **manifest 是构建产物** — `ott-repo.json` 由 `tools/hub.py build` 从各包聚合生成（checksum、`updated_at`、统一装配自动完成），CI 校验产物与包一致；客户端仍然只读这一个文件
5. **fixtures 随源** — mock 数据和期望输出放在源目录下，验证与源一起版本化

## 订阅方式

typetype → 设置 → 开源文库 → 添加源：

```
https://raw.githubusercontent.com/whynusn/ott-source-hub/main/ott-repo.json
```

typetype 全新安装会默认预置本仓库订阅（开箱即用）。

## 签名与信任

本仓库 manifest 携带 Ed25519 签名（`trust.signature` + `trust.pubkey`）：

- **L0/L1/L1.5/L2**：签名为信任徽章（`verified` / `unverified` / `failed`），不影响加载。
- **L3（ott-script）**：签名是准入门槛——客户端只执行 `trust_state=verified` 仓库的脚本。首次订阅为 `pending`，用户在 UI 显式确认后升级为 `verified`。

公钥指纹（前 24 hex）：`8b8392d551ddb45173db18ceb076`。

## CI 与验证

`.github/workflows/ci.yml` 在 PR/推送时自动运行两个 job：

**hub-checks**（零依赖、离线）：

1. `tools/hub.py validate` — 每个 adapter 包结构完整
2. `tools/hub.py texts` — L1 文本投稿检查（`texts/*.txt` 的格式 / 许可白名单 / 查重 / 合规扫描）
3. `tools/hub.py build --check` — `ott-repo.json` 与各包严格一致（防手改产物/包漂移），`texts/` 静态 profile 与 `.txt` 一致（防手改产物/源漂移）
4. `tools/hub.py verify` — manifest Ed25519 签名自洽 + 脚本 checksum 核对
5. `tools/hub.py fixtures` — 脚本源 mock 回放与期望输出一致

**schema**：

1. 拉取 open-typing-texts 权威 schema（`ott-repo.schema.json` + `ott-rule-v2.schema.json`，钉扎 tag）
2. 校验 `ott-repo.json` 整体通过 Repo schema、每个 `ott-rule` 通过 v2 schema
3. 断言 `sources[]` 非空（防空壳退化）

本地复跑全部检查只需要 Python 3 标准库：`python tools/hub.py validate && python tools/hub.py texts && python tools/hub.py build --check && python tools/hub.py verify && python tools/hub.py fixtures`。

> 注意：源内容变化后旧签名会失效，`verify` 会报“manifest 无签名”——这是预期的
> （见 `docs/adding-a-source.md`），维护者合并后在发布时用 `tools/hub.py sign` 统一重签。
> 本地门禁的其余四项必须全过；`verify` 的脚本 checksum 核对仍须通过。

## 相关仓库

- [typetype](https://github.com/whynusn/typetype) — 客户端
- [open-typing-texts](https://github.com/whynusn/open-typing-texts) — OTT 协议规范与 schema

## 社区联邦：注册表索引

本仓之外还有哪些 hub？见 [`registry/`](registry/README.md)：一份静态的社区 hub 索引
（`registry.json` + schema + 治理与下架流程），供客户端发现页只读展示。
索引只做发现、不做信任——订阅任何 hub 仍要验该 hub 自己的签名并请用户确认。
申请列入、背书与除名规则见 `registry/GOVERNANCE.md` 与 `registry/TAKEDOWN.md`。
