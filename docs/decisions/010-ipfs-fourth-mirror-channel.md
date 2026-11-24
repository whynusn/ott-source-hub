# ADR-010: IPFS 作为第四镜像通道（注册表侧：可选 ipfs_cid）

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`registry/registry.schema.json` / `registry/README.md` / `tools/registry_check.py` / `tools/test_registry_check.py`；客户端读取侧见 typetype ADR-463，协议层见 open-typing-texts spec（`ipfs_cid` 字段）

## 背景

去中心化设计文档定下的镜像通道是三条（Pages / jsDelivr / raw），并写明
“后续可加 IPFS CID 作为第四通道”。三条通道全系于 GitHub（raw 与 jsDelivr
都是 GitHub 内容的两种取法，Pages 也是 GitHub 托管）：GitHub 不可用时三条
同时失效。IPFS 内容寻址（CID = 内容哈希）不依赖任何一家托管方，公开网关
只读、无账号、不花钱，与“零服务器铁律”兼容。

本轮是 09:00 方向提问的“IPFS 作为第四镜像通道”选项。typetype 客户端
读取侧（CID 校验、网关派生、failover 顺序）见 ADR-463；本仓只做注册表侧：
schema 接受可选 `ipfs_cid`、`registry_check.py` 校验 CID 合法性、README
写清 pin 与更新流程。

## 决定

### 1. 注册表 hub 条目加可选 `ipfs_cid`

- `registry/registry.schema.json`：hub properties 加 `ipfs_cid`
  （string，pattern `^(Qm[1-9A-HJ-NP-Za-km-z]{44}|baf[a-z2-7]{55,90})$`）。
  pattern 只是形状守门，严格校验在 `registry_check.py`。
- `tools/registry_check.py`：新增 `_is_valid_ipfs_cid`（与 typetype
  `ott_sdk.normalize.is_valid_ipfs_cid` 同口径：CIDv0 为 46 字符 base58btc、
  解码后 34 字节 sha2-256 multihash；CIDv1 为 multibase base32、首字节
  `0x01`、codec 仅 dag-pb / raw、multihash 仅 sha2-256 / sha2-512 且长度
  一致、全长恰好耗尽）。hub 声明了非法 CID 即整份索引拒绝，与 mirrors
  口径一致。
- 工具零依赖：校验函数是本仓内的小份复制（不引 typetype 代码），与
  `_is_https_url` 的既有做法一致。

### 2. 不写假 CID：示例索引暂不声明

- 本环境没有 kubo、没有可 pin 的节点，无法生成真实目录 CID；没人 pin
  的 CID 网关找不到内容，写进注册表只会让客户端多几次注定失败的网关
  尝试。因此 `registry.json` 本轮不加 `ipfs_cid`，`registry/README.md`
  写明“CID 由维护者在发布时生成并写入”。
- 发布流程（维护者）：`ipfs add -r --cid-version=1 <仓库树目录>` 得目录
  CID → 长期 pin 住（pinning 服务或自有节点）→ 同时写进注册表 hub 条目
  与该 hub 自身 manifest 顶层 `ipfs_cid` → 每次树内容变化重 pin、更新
  CID（CID 是内容哈希，树一变 CID 即变，旧 CID 只指向旧快照）。

### 3. 客户端怎么用（读取侧，见 typetype ADR-463）

- 候选顺序：主地址 → jsDelivr → 前缀镜像 → 显式镜像 → **IPFS 网关**。
  网关放最后——最慢、最不可靠，只当其余全灭时的兜底。
- 仓内路径只从 GitHub raw / jsDelivr 形 URL 派生；Pages 等派生不出的
  URL 不走 IPFS（不猜映射）。
- 首次拉取 manifest 时 CID 尚未知，无 IPFS 候选；后续刷新与条目拉取
  用已缓存 manifest 声明的 CID。

## 影响

- 旧客户端忽略未知字段（JSON Schema `additionalProperties: false` 只
  约束本仓校验器，不约束客户端解析），注册表加字段不破坏旧客户端。
- 网关列表（ipfs.io / dweb.link / cf-ipfs.com）只存在于客户端代码，不
  进注册表：网关是协议寻址的一部分，与 jsDelivr 映射同款派生口径。

## 验证

- 新 `tools/test_registry_check.py` 4 则通过（合法 v0/v1 接受、未声明
  通过、非法拒绝、已发 registry.json 仍合法、带真实 CID 的副本同样合法）。
- `python tools/hub.py validate` / `build --check` / `fixtures` 全过；
  `verify` 与基线一致（manifest 无签名，exit 1，维护者发布时重签）。

## 遗留

- 真实 CID 的生成与 pin、以及注册表 / manifest 两处写入：维护者发布
  动作，不由本轮代办（签名流程同款处理）。
- 订阅时把注册表 hub 的 `ipfs_cid` 随订阅带进客户端（首次 manifest 拉
  取即可用 IPFS）：后续轮次评估，需改订阅存储与发现页适配器。
