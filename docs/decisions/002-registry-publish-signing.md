# ADR-002: 注册表发布签名流程（D1-part2）

> 日期：2026-11-12 ｜ 状态：已接受 ｜ 范围：ott-source-hub `tools/registry_sign.py` + `tools/registry_check.py --verify` + `registry/README.md`

## 背景

ADR-001 留下了一个待办：索引的 `trust` 签名“随发布走，留待 D1-part2 落地”。
D1 的验收要求客户端能列出索引里的 hub，同时索引本身不能成为静默信任通道：
索引被投毒的最坏后果只是“推荐了一个坏 hub”，但如果索引根本不签名，
攻击者替换静态托管文件后连“推荐”这层都不可信。发布签名流程补上这一环。

## 决定

- **签名工具**：`tools/registry_sign.py --key-file <32 字节种子文件> [--require]`。
  复用 `tools/hub.py` 的纯 Python Ed25519 与 `canonical_bytes`（去掉 trust 后的
  canonical JSON），与 manifest 签名同一口径、同一密钥约定（raw 或 hex 种子文件）。
- **验签入口**：`tools/registry_check.py --verify`，形状校验通过后再验
  `trust.signature` 对 `trust.pubkey`；不通过整份索引拒绝，退出码 1。
  不加 `--verify` 时保持原有形状-only 行为（CI 的 PR 门禁不需要私钥）。
- **信任根防换**：签名脚本先跑形状校验；推导公钥与 `trust.pubkey` 已登记值
  不一致时拒绝签名，不静默改换信任根。每次改动索引内容后必须重签，
  否则 `--verify` 拒绝旧签名。
- **`--require` 语义**：翻为 true 后，客户端对无签名 / 签名无效的索引整份
  拒绝；为 false 时客户端照常展示并标注签名状态（见 typetype ADR-415）。

## 未做的事（诚实记录）

- **已发的示例索引仍未签名**（`trust.required: false`，无 `signature`）：
  注册表私钥种子不在本环境，也没有任何凭证可供本轮使用；签名只能由
  维护者在发布时执行，流程、工具与测试已就绪，见 `registry/README.md`
  “发布签名流程”一节。本轮不伪造签名、不生成替代密钥对去签示例索引——
  那会把一个测试密钥写进信任根。
- 密钥轮换流程不在 D1 范围：换钥即改 `trust.pubkey`，需走 GOVERNANCE 公示，
  旧签名随内容重签失效，留待 D3 背书机制落地时一并定。

## 校验

- `python -m pytest tools/test_registry_sign.py`：8 项通过（临时密钥签发往返、
  `--require` 翻转、篡改拒绝、错钥拒绝、与已登记公钥不一致拒绝签名、
  未签名拒绝 `--verify`、形状损坏拒绝签名、短种子拒绝）。
- `python tools/registry_check.py` 通过（形状）；`--verify` 对当前未签名
  示例索引正确拒绝（退出码 1）。
- 既有检查全过：`tools/hub.py validate && build --check && verify && fixtures`。

## 后果

- 正面：索引从“无签名清单”变成“可验签的发布物”；客户端的拒绝整份索引
  有了可执行的判定依据；发布流程与 manifest 签名同口径，维护者只记一套约定。
- 负面：每次改索引都要重签，多一步发布操作（缓解：写进 README 发布流程，
  后续可由 CI 在受保护 secret 下自动签）。
- 不做的事：D1 不做客户端订阅（D2）、不做背书验签（D3）。
