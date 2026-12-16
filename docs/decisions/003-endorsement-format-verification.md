# ADR-003: D3-part1 背书文件格式与验签（聚合后端）

> 日期：2026-11-12 ｜ 状态：已接受 ｜ 范围：`tools/registry_endorse.py` / `tools/registry_check.py --verify-endorsements` / `registry/endorsements/` / `registry/README.md` / `registry/GOVERNANCE.md`

## 背景

D1 在 `registry.schema.json` 里给每个 hub 预留了 `endorsements` 数组（`endorser_repo_id` +
`signature` + `signed_at`），但当时只记了形状、没有验签：任何人都能往索引里塞一条
128 位 hex 就冒充“被 3 个 hub 背书”。D3 的验收是“一份伪造背书被验签拒绝；背书数正确
展示”。本轮落后端：背书文件格式、签发、聚合、验签；客户端展示是 D3-part2。

## 决定

### 1. 签名消息：canonical JSON 的 (repo_id, 指纹) 二元组

背书人对以下两个字段的 canonical JSON 签名（与 manifest / 注册表签名同一口径：
`sort_keys` + 紧凑分隔符 + UTF-8）：

```json
{"target_pubkey_fingerprint": "<64 位 hex>", "target_repo_id": "<目标 repo_id>"}
```

不签时间戳、不签背书人自己的 repo_id——时间戳可变、背书人由验签用的公钥反推，签
名消息里只留“背书对象”本身。两端（hub 仓 `registry_endorse.endorsement_message` 与
typetype `ott_sdk.endorsements.endorsement_message_bytes`）在测试里钉死同一串字节，
一端改口径另一端测试即红。

### 2. 提交单元：每份背书一个文件，PR 进仓

文件 `registry/endorsements/<endorser_repo_id>--<target_repo_id>.json`，5 个字段
（`endorser_repo_id` / `target_repo_id` / `target_pubkey_fingerprint` / `signature` /
`signed_at`）。选文件而非直接改 `registry.json` 的理由：

- 背书是背书人自己的判断，评审只看格式对不对——文件级 PR 不碰索引本体，评审员
  不用在一条大 JSON 里挑行；
- 撤销 = 删文件，语义清晰，不用在数组里找下标；
- 聚合是全量替换（文件是唯一事实来源），索引里永远不会残留“文件已删、数组还在”
  的幽灵背书。

### 3. 验签规则（签发端与客户端同一套，见 `verify_endorsement`）

1. 背书人必须是注册表已列的 hub——公钥取自注册表登记的 `pubkey_fingerprint`，
   不另行带外取 key。注册表之外的 key 背书无效：否则任何人生成一把 key 就能
   “背书”，背书数失去意义。
2. 不许自背书。
3. 同一目标每个背书人只计一份（重复的第二份无效）。
4. 目标指纹必须与注册表登记一致——目标换了 key，旧背书自动失效，不继承。
   （换 key 而背书自动跟过去，等于背书绑定的是名字不是 key，投毒者换 key 后
   仍顶着旧背书。）
5. 签名必须验过背书消息。
6. 目标未知或已被 `suspended` 的背书不聚合（除名 hub 不再接受推荐信号）。

### 4. 聚合：`registry_endorse.py aggregate` 全量替换

- 读 `registry/endorsements/*.json`，逐个验签；无效的打印 warning 跳过，不阻断
  整批（一个坏文件不该拖垮整份索引的发布）。
- 每个 hub 的 `endorsements` 数组被替换为验签通过的文件集合，按 `endorser_repo_id`
  排序；发布形态里每条只剩 `{endorser_repo_id, signature, signed_at}`（目标就是
  外层 hub 本身）。
- 聚合**不重签**注册表：内容已变旧签名即失效，维护者聚合后必须跑 `registry_sign.py`
  重签；聚合结束时明确打印提醒。`--dry-run` 只汇报不写盘。
- 注册表形状先过 `registry_check.validate_registry` 才聚合，形状不过拒绝写盘。

### 5. 发布形态复核：`registry_check.py --verify-endorsements`

对 `registry.json` 里的内联背书数组做同一套验签（含重复背书人检查），可与
`--verify`（注册表自身签名）联用。CI 门禁：形状 + 背书验签 + 注册表签名三道。

## 不做的事

- **客户端展示**（发现页背书数、无效背书提示）：D3-part2，typetype 侧。
- **背书排序权重**：背书只计数、不加权；被 3 个 hub 背书与被 30 个背书的排序差
  异留待有真实数据后再定，不提前发明权重公式。
- **背书人信誉分 / 吊销列表**：背书人本身作恶时，治理靠除名该背书人所在的 hub
  （其背书随之失效——背书人不在注册表之列即无效），不另建信誉系统。

## 验证

- `tools/test_registry_endorse.py` 9 项：签发往返、自背书/指纹不符/未知背书人
  拒绝、聚合折叠有效 + 丢弃伪造/未知背书人/过期指纹/重复/未知目标/不可读文件、
  dry-run 不写盘、删文件即撤销、suspended 目标跳过、内联验签拒绝伪造与重复、
  已发 registry.json 零背书通过。
- `python tools/registry_check.py --verify-endorsements`：已发索引 1 hub、0 背书通过。
- `hub.py validate && build --check && verify && fixtures` 全过；`tools/` 测试 17 项全过。
