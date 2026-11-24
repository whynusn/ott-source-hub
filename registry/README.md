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
| `registry/endorsements/` | 背书文件目录：每份背书一个 JSON 文件，以 PR 提交；聚合后折进 `registry.json`（见 `registry/endorsements/README.md`） |
| `GOVERNANCE.md` | 治理：角色、决策、背书、除名 |
| `TAKEDOWN.md` | 下架流程 |
| `../tools/registry_check.py` | 零依赖校验脚本（字段、格式、去重；`--verify` 验签名；`--verify-endorsements` 验背书） |
| `../tools/registry_sign.py` | 发布签名脚本（维护者私钥签发，见下） |
| `../tools/registry_endorse.py` | 背书签发（`sign`）与聚合（`aggregate`）脚本（D3-part1） |
| `../tools/test_registry_sign.py` | 签名流程测试（临时密钥往返 + 篡改 / 错钥拒绝） |
| `../tools/test_registry_endorse.py` | 背书流程测试（签发 / 聚合 / 验签，含伪造背书拒绝） |

## 字段速览

每个 hub 一条：`repo_id`（与该 hub manifest 里的 `repo_id` 一致）、`name`、`manifest_url`（必须是 https）、`pubkey_fingerprint`（该 hub 自己的 Ed25519 公钥，64 位 hex，客户端带外钉扎）、`mirrors`、`tags`、`status`（`active` / `suspended` / `unmaintained`）、`endorsements`（其他 hub 维护者的背书，D3-part1 已落验签：只计验签通过的，伪造背书不计入展示数）、`ipfs_cid`（可选，见下）。

`trust` 是注册表自身的签名：维护者在发布时用注册表私钥对“去掉 trust 字段后的规范字节”签名。`required: false` 表示当前索引未签名；签名后客户端校验，不通过则拒绝整份索引。

## IPFS 第四镜像通道（ADR-010 落地：读取侧）

`ipfs_cid` 是该 hub 仓库树的**目录 CID**（可选字段）：声明后，客户端在主地址、jsDelivr、前缀镜像、显式镜像全部失败时，经公开只读网关（ipfs.io / dweb.link / cf-ipfs.com）取 `https://<网关>/ipfs/<cid>/<仓内相对路径>`——manifest 刷新与条目拉取都走同一条降级链。网关不需要账号、不花钱；客户端只读、不 mint CID、不验证 pin 状态。

发布侧（维护者操作，不在本仓自动做）：

1. 本地装 kubo（`ipfs` 命令行），`ipfs init` 后 `ipfs add -r --cid-version=1 <仓库树目录>` 得到目录 CID（或对已发布的 tag 树 pin 一份快照）。
2. 把 CID 固定下来：用 pinning 服务或自己的节点长期 pin 住——**没人 pin 的 CID 网关找不到内容**，写进注册表也没有意义，只会让客户端多几次注定失败的网关尝试。
3. 把 CID 写进两处：本文件所属 hub 条目的 `ipfs_cid`，以及该 hub 自身 manifest（`ott-repo.json`）顶层的 `ipfs_cid`（客户端条目拉取读 manifest 的声明；注册表条目只用于发现与校验）。
4. 每次仓库树内容变化（新 tag / 新内容）都要重新 pin 并更新 CID：CID 是内容哈希，树一变 CID 就变，旧 CID 只指向旧快照。
5. 校验：`python tools/registry_check.py`（形状 + CID 合法性）；客户端侧 `registry_check` 与 typetype 的 `ott_sdk.normalize.is_valid_ipfs_cid` 同口径（CIDv0 / CIDv1 dag-pb 或 raw + sha2-256/512）。

当前状态：示例索引尚未声明 `ipfs_cid`——本环境没有 kubo、没有可 pin 的节点，CID 由维护者在发布时按上列流程生成并写入（见 ADR-010）；客户端读取侧已就绪，字段缺失时行为与之前完全一致。

## 源认领发布（ADR-011 落地：认领中间态）

顶层 `claims` 是仓根 `claims.json` 在注册表里的再发布，每条
`{repo_id, source_id, claimed_by, since}`（`note` 是内部备注，不进
注册表）。`source_id` 是 manifest 每条源带的 hub 内稳定 id（hub
`build` 从 adapter 包 id 盖章；rule 源与 `rule_id` 同值）。客户端拿
到 claims 才能显示认领中间态：源被认领、但 manifest 的
`rights.status` 还没从 `unmaintained` 改回 `active` 时，客户端显示
“已认领”而不是“无人维护”。

单一事实源仍是 `claims.json`：`python tools/hub.py build` 从它导出
`claims` 写进本文件；`validate` 与 `build --check` 比对两者，漂移即
报错。认领的增删改只改 `claims.json`，不要手改本文件的 `claims`。
`registry_check.py` 另校验 claims 形状（handle / 日期合法、
`repo_id` 必须是已列 hub、同一 `(repo_id, source_id)` 只许一条）。

## 发布签名流程（D1-part2 落地）

1. 维护者本地（或 CI 受保护环境）持有注册表私钥种子文件（32 字节 raw 或 hex，与 `tools/hub.py sign` 同一约定）；种子文件**绝不进仓**。
2. 签名：`python tools/registry_sign.py --key-file <种子文件> [--require]`。`--require` 把 `trust.required` 翻为 true，此后客户端对无签名 / 签名无效的索引整份拒绝。
3. 校验：`python tools/registry_check.py --verify`（形状 + 签名双过才发布）。
4. 每次改动 `registry.json` 内容后都必须重签：签名覆盖的是内容规范字节，改一个字旧签名即失效，`--verify` 会拒绝。

安全网：签名脚本先跑形状校验，形状不过拒绝签名；推导出的公钥与 `trust.pubkey` 已登记的不一致时拒绝签名（不静默改换信任根）；客户端侧的验签口径与本仓 `tools/hub.py` 的 manifest 验签口径一致（去掉 trust 后的 canonical JSON）。

当前状态：示例索引仍是 `required: false` 未签名状态——维护者私钥不在本环境，签名由维护者在发布时执行（见 ADR-002）；客户端已按 `trust.required` 声明行事，未签名时照常展示并标注签名状态。

## 背书流程（D3-part1 落地）

背书文件以 PR 形式提交到 `registry/endorsements/`（每份背书一个文件，格式与规则见
该目录 `README.md`）；维护者合并后跑 `registry_endorse.py aggregate` 把验签通过
的背书折进 `registry.json`，再用 `registry_check.py --verify-endorsements` 复核，
最后重签发布（内容已变，旧签名失效）。客户端只计验签通过的背书数，伪造、错 key、
自背书、重复、目标换 key 后的旧背书一律不计入。背书不是准入，只是排序与展示信号
（见 ADR-003）。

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
