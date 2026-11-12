# ADR-001: 联邦注册表索引（D1-part1）

> 日期：2026-11-12 ｜ 状态：已接受 ｜ 范围：ott-source-hub `registry/` + `tools/registry_check.py`

## 背景

订阅机制（`ott_sdk.hub_client.subscribe` + TOFU + Ed25519）已实现且合理，但拓扑是单 hub 单维护者：
全网只有一个官方 hub，没有发现机制，社区 hub 出现后别人不知道；所有源的合并与签名都经过一个维护者。
用户 2026-11-12 决定主线改为 OTT 去中心化文本源，要求零云服务器资源、社区贡献与自治、规避法律风险。
设计全文见 `~/workspace/goals/typetype-ott/files/ott-decentralization-design.md`。

## 决定

引入**联邦注册表索引** `registry/registry.json`：一个静态 JSON 文件，列出社区 hub（repo_id、manifest_url、公钥指纹、标签、状态、背书）。

- **只做发现，不做信任**：索引被投毒的最坏后果只是推荐了一个坏 hub；订阅时客户端仍验该 hub 自己的 manifest 签名并请用户显式确认。
- **零服务器**：索引就是 git 仓里的文件，随本仓静态托管分发；治理（GOVERNANCE.md）与下架（TAKEDOWN.md）同样是仓内文件。
- **签名**：索引由注册表维护者在发布时签名（`trust` 字段，Ed25519，签去掉 trust 后的规范字节）；当前示例 `required: false`，签名流程随发布走，与 manifest 的“合并后 CI 签名”同一模式，留待 D1-part2 落地。
- **状态机**：`active` / `suspended`（除名，只改索引，不删对方仓库）/ `unmaintained`（降级展示）。

## 校验

- `registry.schema.json`：JSON Schema（draft 2020-12），字段、必填、格式（https URL、64 位 hex 公钥指纹、128 位 hex 签名、状态枚举）。
- `tools/registry_check.py`：零依赖校验脚本（字段齐全、格式、repo_id 去重、manifest_url 可达性不检查——离线可跑）。CI 与贡献流程调用它。

## 后果

- 正面：社区 hub 有了发现入口；注册表与 hub 信任解耦，单点故障从“全网断供”降级为“少一个推荐”。
- 负面：多了一个需要维护的清单与签名流程；索引本身成为新的攻击面（缓解：签名 + 只做发现）。
- 不做的事：D1 不做客户端订阅（D2）、不做背书验签（D3）、不做文本投稿（D4）。

## 验证

- `python tools/registry_check.py` 通过（含 1 个正面用例 + 3 个反面用例：坏指纹、重复 repo_id、坏 status）。
- 既有检查全过：`tools/hub.py validate && build --check && verify && fixtures`。
