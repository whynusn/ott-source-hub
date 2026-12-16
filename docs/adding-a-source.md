# 如何添加新源

> 本指南教你如何向 `ott-source-hub` 添加一个新的文本源。
>
> **不会写 JSON？用脚手架页。** `docs/scaffold/`（GitHub Pages 纯静态页）：
> 填表单 → 浏览器本地生成合规的 adapter 包 → 一键开 PR，全程零服务器、
> 零本地环境。只支持 GET、无凭据、返回 JSON 的公开 API（L1 rule 型）；
> 需要 POST / 加密 / 登录的接口仍走下面的手工流程。
> 已验证：`jokeapi`（英文笑话）即由脚手架页生成、零手工改动入库
> （D5-part2 演练，见 `docs/decisions/007-d5-part2-scaffold-rehearsal.md`）。
>
> **核心规则：你只写一个 adapter 包，永远不要手改 `ott-repo.json`，也永远不需要签名。**
> `ott-repo.json` 是构建产物，由 `tools/hub.py` 从各 adapter 包聚合生成；
> 签名由维护者在发布时统一完成。贡献者全程不接触任何私钥。

## 选择类型

根据目标 API 的复杂度选择（从简到繁，优先低层级）：

| 类型 | `adapter.json.type` | 适用场景 | 示例 |
|:---|:---|:---|:---|
| L1 文本 | —（`texts/*.txt`） | 交一份纯文本（文章/诗/名言），不用写代码 | `texts/jingyesi.txt`（静夜思） |
| L1 规则 | `rule` | 简单 JSON API，固定提取路径 | 一言（hitokoto） |
| L1.5 规则 | `rule`（含 `steps`） | 需要加密/编码/动态构造请求体 | 极速杯（AES-CBC 加密请求） |
| L0 实例 | `instance` | 指向已有 OTT Core 部署 | 自建文本服务 |
| L2 桥接 | `bridge` | 实时 API 桥接（可需用户本地凭据） | 今日诗词（jinrishici） |
| L3 脚本 | `script` | 声明式无法表达的复杂抓取逻辑 | zenquotes |

低层级更安全、更易维护。能用 `rule` 就不要用 `script`。

## 流程总览

```bash
# 1. 生成脚手架
python tools/hub.py new-source <source-id> --type rule|script|bridge

# 2. 填写包内容（见下文各类型说明）

# 3. 把新源 id 登记到 hub.config.json 的 source_order（决定 manifest 中的顺序）

# 4. 本地自检（零依赖，仅需 Python 3 标准库）
python tools/hub.py validate     # 包结构完整性
python tools/hub.py fixtures     # script 类：离线回放 mock 响应并比对期望输出
python tools/hub.py build        # 重新生成 ott-repo.json
python tools/hub.py build --check  # 确认产物与包一致

# 5. 提交 PR：包含 adapters/<source-id>/ 全部文件 + 重新生成的 ott-repo.json
```

PR 的 CI 会自动复跑上述全部检查，外加 manifest 签名自洽校验
（`tools/hub.py verify`）与协议 schema 校验。**注意**：源内容变化后旧签名会失效，
这是预期行为——维护者合并后会在发布时用 `tools/hub.py sign` 统一重签，
不需要贡献者做任何事。

## rule（L1 / L1.5）

包结构：

```
adapters/<source-id>/
├── adapter.json     ← 元数据（id/type/label/tags/default_enabled + rule 文件指针）
├── code/rule.json   ← 规则本体（request / extract / transform / steps / permissions / rights）
└── README.md        ← 来源说明、抓取许可
```

`code/rule.json` 的字段与 OTT 协议的 `ott-rule` 一致。L1.5 在 rule 中加 `steps`
（受限 DSL，45 原语：字符串/编码/加密/正则/时间/算术/集合/条件；引擎约束：
无循环、无变量赋值、单值 ≤1MB、步间 ≤2MB、深度 ≤32、调用 ≤1000、steps ≤8）。

手边的真实模板：`adapters/hitokoto/`（L1）、`adapters/jisubei/`（L1.5）。

## bridge（L2）

字段直接内联在 `adapter.json`：`bridge_kind`、`endpoint`、`requires_credentials`。
模板：`adapters/jinrishici/`。

## script（L3）

包结构：

```
adapters/<source-id>/
├── adapter.json          ← 元数据 + script_url + permissions + rights
├── code/script.py        ← 必须定义 fetch_entries() -> list[dict]
├── fixtures/
│   ├── responses/        ← 一个 mock 响应 JSON（回放时注入，替代真实网络）
│   └── expected.json     ← fetch_entries() 对该响应应返回的条目列表
└── README.md
```

- `fetch_entries()` 返回标准化 entry 列表，每项至少含 `title`、`content`，
  可选 `metadata`（`source_url` / `category` / `tags` / `description`）。
- 脚本 checksum 由 `build` 自动计算写入 manifest，**不要手算**。
- fixtures 的 `expected.json` 必须是**列表**（与 `fetch_entries()` 返回值同形）。
- 模板：`adapters/zenquotes/`。

## L1 文本投稿（texts/，不用写代码）

只会打字就能贡献：交一个 `.txt` + 文件头声明，PR 到 `texts/` 目录。
完整规范（front-matter 字段、许可白名单、拒绝清单、查重、合规扫描、
发布形态）见 `texts/README.md`，这里只记流程：

```bash
# 1. 新建 texts/<id>.txt（id 用小写英文 / 数字 / 下划线），按规范写文件头 + 正文
#    GitHub 网页端点“Add file”就能做，不用装任何工具、不用懂 git

# 2. 本地自检（零依赖，仅需 Python 3 标准库）
python tools/hub.py texts      # 格式 / 许可白名单 / 查重 / 合规扫描
python tools/hub.py build      # 通过后生成 ott-repo.json + texts/ 静态 profile
python tools/hub.py build --check   # 确认产物与源文件一致

# 3. 提交 PR：包含 texts/<id>.txt + 重新生成的 texts/ 静态 profile 文件
#    （entries.json / entries/<id>.json；长文另有 segments/ 分段）
```

- 许可白名单：`CC0` / `public-domain` / `CC-BY` / `CC-BY-SA` / `original`
  （作者原创声明），`front-matter` 缺 `license` / `source` 拒绝入库。
- 不收：歌词/歌谱、连载小说/网络小说、教材/教辅、考试真题/模拟题、
  未授权转载的现代作品（`texts/deny-list.txt`，D6 扩展版共 20 条）。
- 合规扫描命中（`texts/compliance-words.txt`）即 CI 失败，进人工复核；
  误拦请在 PR 中说明，由维护者调整词表。
- 投稿文本随 `texts-library`（`ott-instance`，static profile）进 manifest，
  三通道分发（Pages / jsDelivr / raw）；manifest 签名失效是预期的，
  维护者发布时统一重签（见上文“流程总览”）。

## rights：声明来源与许可（D6，所有类型）

每个源在 `adapter.json` 里声明源级 `rights`，`build` 时原样（归一化后）
写进 manifest 的对应 source。字段：

| 字段 | 规则 |
|:---|:---|
| `license` | 内容许可：`CC0` / `public-domain` / `CC-BY` / `CC-BY-SA` / `original` / `mixed` / `unknown`。规则/桥接源的内容许可由上游控制、无法确立时诚实填 `unknown`；社区文本库这类多许可聚合填 `mixed`。 |
| `provenance` | 内容来源说明，≤ 200 字，如 `JokeAPI（v2.jokeapi.dev）；笑话版权归原作者`。 |
| `status` | 治理状态：`active`（默认）/ `disputed`（权利争议中，客户端继续服务但显示警告）/ `taken-down`（客户端停用该源，源保留在 manifest 内备审计）。 |

不声明时取默认值（`license: unknown`、`status: active`，`provenance`
按源类型从上游地址派生）；脚手架页生成的包默认带
`provenance: <API 主机>（公开 JSON API；内容版权归原作者）`。
`status` 只能由维护者在下架流程中改（见根目录 `TAKEDOWN.md`），
投稿人不要自行把新源标 `taken-down`。

`rights` 是只读治理元数据：只做展示与停用门控，不参与信任判定，
不替代 manifest 签名。协议定义见 open-typing-texts
`spec/repo-manifest-spec.md` 的 Source-level rights 一节。

## instance（L0）

指向已有 OTT Core 部署（Static/Service Profile）。在 `adapter.json` 中以
`type: "instance"` 内联端点信息；如需新增此类型，先在 Issue 中与维护者确认字段形态。

## 提交前清单

- [ ] `python tools/hub.py validate` 通过
- [ ] script 类：`python tools/hub.py fixtures` 回放通过
- [ ] 已登记 `source_order` 并重新 `build`，`build --check` 通过
- [ ] README.md 写明来源与内容许可
- [ ] PR 中包含重新生成的 `ott-repo.json`（签名失效是预期的，维护者发布时重签）
