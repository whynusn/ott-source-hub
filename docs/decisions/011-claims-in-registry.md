# ADR-011: 认领中间态进注册表（claims 发布 + unmaintained 共存）

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`tools/hub.py`（build_source / validate_claims / 注册表 claims 同步）/ `tools/registry_check.py` / `registry/registry.schema.json` / `registry/registry.json` / `registry/README.md` / `registry/GOVERNANCE.md` / `docs/claiming-a-source.md`；协议层（manifest 源 `source_id`）见 open-typing-texts spec，客户端读取与展示见 typetype ADR-465

## 背景

ADR-009 落地认领制时留了一个滞后：认领登记只活在 hub 仓内的
`claims.json`，客户端读不到。源被认领、但 manifest 的
`rights.status` 还没从 `unmaintained` 改回 `active` 时，客户端只能
继续显示“无人维护”——明明有人接手了，用户看到的还是“没人管”。
更糟的是 ADR-009 的一条校验规则（`unmaintained` 的源不得有认领）让
这个中间态根本记不下来：认领要进登记，就得先把状态改回 active，
而改状态本身就是认领之后才轮到的动作。

本轮收口 ADR-462/463/464 三轮遗留的“认领中间态滞后”。本轮是 09:00
方向提问的“L0 Issue 模板 + 文本源认领”选项的延续；用户截至本轮未
回复，未重问。

## 决定

### 1. 认领与 `unmaintained` 共存是中间态（废止 ADR-009 旧规则）

`validate_claims` 不再拒绝“已标记 `unmaintained` 的源仍有认领”。
共存的语义写死：有人接手、状态待改回。维护者仍负责把状态改回
`active`（认领人修好上游问题后提 PR，或维护者确认后改）；认领 12
个月无动静的移除规则不变。`docs/claiming-a-source.md` 与
`registry/GOVERNANCE.md` §源认领同步改写。

### 2. 注册表索引再发布 claims（发布通道，不做新事实源）

注册表索引（`registry/registry.json`）顶层加可选 `claims` 数组，每条
`{repo_id, source_id, claimed_by, since}`。`note` 是内部备注，不进
注册表。单一事实源仍是 `claims.json`：

- `hub.py build` 从 `claims.json` 导出并写进注册表（`sync_registry_claims`）；
- `hub.py validate` 与 `build --check` 比对两者（`check_registry_claims_sync`），漂移即报错；
- `registry_check.py` 校验 claims 形状：四字段齐全、无多余键、
  `claimed_by` 为合法 GitHub handle、`since` 为合法 `YYYY-MM-DD`、
  `repo_id` 必须是已列 hub、同一 `(repo_id, source_id)` 只许一条。
  口径与 `validate_claims` 一致（不含已废止的旧规则）；
- `registry.schema.json` 加 `claims` 属性（`additionalProperties: false`
  的顶层 schema 必须显式声明，否则带 claims 的索引过不了 schema）。

注册表文件保持现有紧凑排序格式（`sort_keys` + 无空格分隔 + 无尾换行），
不用 `hub.dump_json`（indent=2 会整文件重排）。

### 3. manifest 每条源盖 `source_id` 认领键

`build_source` 给四类源都盖 `"source_id": <adapter 包 id>`。rule 源与
`rule_id` 同值；bridge / script 源此前没有任何 id；instance 源的
`authority` 不是包 id（如 `texts-library` 的 authority 是
`texts.ott-source-hub`），认领登记用的正是包 id。协议层
（open-typing-texts `ott-repo.schema.json`）已接受可选 `source_id`；
本轮 `build` 后 `ott-repo.json` 六条源全部带上，`build --check` 通过。

### 4. 不做的事（边界，写死）

- **不改认领的权限语义**：认领仍只回答“这个源有人管吗”，不改合并 /
  签名 / 发布权；不做认领审批流（PR 合并即生效，ADR-009 同款）。
- **客户端不强制认领过期**：12 个月无动静的移除是维护者治理动作，
  注册表是权威——只要认领还在注册表里，客户端就显示“已认领”。
- **不把 `note` 发布出去**：备注可能含私人联系方式，只留仓内。
- **不自动改 `rights.status`**：认领登记不触碰 manifest 状态；状态改回
  仍是维护者的显式动作（改 adapter 包 rights + rebuild）。

## 验证

- 新 `test_claims.py`：`unmaintained` 源的认领通过（旧拒绝测试改为
  中间态接受测试）；其余 11 则不变。
- 新 `test_registry_check.py` claims 测试 7 则（合法 / 缺失兼容 /
  坏 handle / 坏 since / 未知 repo_id / 重复 / 缺字段与多余字段）；
  shipped 注册表测试扩为断言 6 条认领且 `repo_id` 与 hub 一致。
- `python tools/hub.py validate` / `build --check` / `fixtures` /
  `texts` 全过；`registry_check.py` 输出 `registry OK: 1 hub(s), 6 claim(s)`；
  `verify` 与基线一致（manifest 无签名，exit 1，维护者发布时重签）。
- `hub.py build` 本轮输出：`ott-repo.json` 六条源加 `source_id`（仅此
  一处内容变化，`updated_at` 随之刷新，旧签名丢弃警告与既有基线一致，
  trust 本就无 signature）；`registry.json` 只加 `claims` 一键。

## 遗留

- 方向提问 09:00 已发，用户截至本轮未回复，未重问。
- 认领中间态的客户端展示见 typetype ADR-465（本轮同批）。
