# OTT Registry — 社区 Hub 注册表索引

> 发现，不是信任。列入这里只表示“有人推荐这个 hub”，绝不表示“这个 hub 可信”。
> 订阅任何 hub 时，客户端仍然要验该 hub 自己的 manifest 签名，并请用户显式确认。

## 这是什么

一个静态 JSON 文件（`registry.json`），列出社区里已知的 OTT 文本源仓库（hub）。
它是 typetype 客户端“发现页”的数据源：用户打开发现页，看到有哪些 hub、各有什么源、被多少同行背书，再决定订阅哪一个。

零服务器：注册表就是 git 仓里的一个文件，随本仓一起用静态托管分发。

## 文件

| 文件 | 说明 |
|---|---|
| `registry.json` | 索引本体（构建产物之外的手写清单，由维护者签名发布） |
| `registry.schema.json` | 索引的 JSON Schema（字段、必填、格式） |
| `GOVERNANCE.md` | 治理：角色、决策、背书、除名 |
| `TAKEDOWN.md` | 下架流程 |
| `../tools/registry_check.py` | 零依赖校验脚本（字段、格式、去重） |

## 字段速览

每个 hub 一条：`repo_id`（与该 hub manifest 里的 `repo_id` 一致）、`name`、`manifest_url`（必须是 https）、`pubkey_fingerprint`（该 hub 自己的 Ed25519 公钥，64 位 hex，客户端带外钉扎）、`mirrors`、`tags`、`status`（`active` / `suspended` / `unmaintained`）、`endorsements`（其他 hub 维护者的背书，D3 落验签）。

`trust` 是注册表自身的签名：维护者在发布时用注册表私钥对“去掉 trust 字段后的规范字节”签名。`required: false` 表示当前索引未签名（发布流程见 D1 收口 ADR）；签名后客户端校验，不通过则拒绝整份索引。

## 如何申请列入

1. 你的 hub 必须已经是一个能被 `subscribe()` 订阅的 OTT 仓库（manifest 可验签、源可拉取）。
2. 提 PR：往 `registry.json` 的 `hubs` 里加一条，附上你的 hub 地址与公钥指纹。
3. CI 跑 `python tools/registry_check.py`：字段、格式、去重不过就打回。
4. 维护者合并；发布时重签索引。

## 客户端怎么用（D1 只读展示，订阅在 D2）

- 发现页只读 `registry.json`，列出 hub 与背书数，**不自动订阅任何东西**。
- 用户点“订阅”后才走正常流程：拉 manifest → 验该 hub 自己的签名 → TOFU → 用户显式确认。
- 索引被投毒的最坏后果只是“推荐了一个坏 hub”，订阅关口仍在，不会静默执行坏代码。
- `status: suspended` 的 hub 在发现页隐藏，并提示已订阅用户复核。
