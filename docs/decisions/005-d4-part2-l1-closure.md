# ADR-005: D4-part2 L1 文本投稿收口（投稿全流程演练 + 第三篇试点）

> 日期：2026-11-13 ｜ 状态：已接受 ｜ 范围：`texts/chunxiao.txt` / `texts/entries.json` / `texts/sources.json` / `texts/entries/chunxiao.json` / `tools/test_texts_check.py` / `tools/test_texts_profile.py`

## 背景

D4-part1（ADR-004）落了 L1 闭环：投稿形态 + 门禁 + 静态 profile 生成 +
manifest 接入，两篇试点（静夜思 / 登鹳雀楼）按投稿流程入库。D4 验收是
“从零投一份公有领域文本，全程不写代码，CI 通过即发布”——part1 证明了
“流程存在”，part2 要证明“流程可重复”：再投一篇、走同一条链、CI 全过即发布。
同时把两处随试点数变化的测试断言从“两篇”改成“三篇”，钉死 rehearsal 的结果。

## 决定

### 1. 收口演练：第三篇试点按投稿人视角从零走完，全程不写代码

新增 `texts/chunxiao.txt`（孟浩然《春晓》，公有领域）：只写一个 `.txt` +
文件头（title / author / source / license / language / tags），其余全部由
既有链路生成——`texts` 门禁 → `hub.py build` 生成静态 profile →
`build --check` 比对 → `validate` / `fixtures`。演练前先做一次反向探针：
缺 `license` 且 id 含前导下划线的文件被 `texts` 门禁拒绝（exit=1，
两条错误逐条报出），探针文件随即删除，不入库。演练结论：正向投稿 3 篇全过，
反向坏稿被拒，D4 验收第一条覆盖。

### 2. 试点文本只增不改，构建产物由 `build` 生成、禁止手改

`entries.json` / `sources.json` / `entries/chunxiao.json` 均为 `build` 的
生成输出（`entry_count` 2 → 3，`char_count` 50 → 75，`revision_id` 由正文
sha256 派生）；`ott-repo.json` 本轮无变化——manifest 的 `sources` 未变，
`build` 按既有逻辑保留 `updated_at` 与 `trust`，不重签、不改签名状态。
试点测试断言同步更新：`test_shipped_pilot_texts_pass` 断言三篇 id 集合，
`test_shipped_profile_inline_shape` 断言条目顺序与 `entry_count == 3`。

### 3. 客户端展示不在 hub 仓做，由 typetype 侧收口

hub 的 `entries.json` 摘要自 part1 起已含 `author` / `license` / `source`，
丢弃发生在 typetype 侧 `normalize_summary`（见 typetype ADR-420 §4）。
本轮 hub 不改 `hub.py` 生产逻辑；摘要透传 + 快照指纹 + 列表行许可展示
全部在 typetype 侧 D4-part2（ADR-421）落地，hub 只提供演练数据与断言。

## 未决 / 后续

- manifest 签名：仍为无签名状态（part1 加源后旧签名已丢弃，见 ADR-004）；
  `verify` 仍报“无签名”，其余门禁全过；维护者发布时用 `tools/hub.py sign`
  统一重签，本轮不持有私钥、不代签。
- 注册表 `registry.json` 的 hub 描述尚未提及文本库：留待下次注册表重签时
  一并更新（ADR-004 未决项延续）。
- 合规词表与拒绝清单 D6 再扩；试点文本随投稿实践继续增加，测试断言按
  试点集合同步更新，不把“篇数”写死为常数以外的口径。

## 验证

- 反向探针：缺 license + 非法 id 的投稿被 `texts` 拒绝，exit=1。
- `python tools/hub.py texts`：3 篇通过（格式 / 许可 / 查重 / 合规扫描）。
- `validate` / `build` / `build --check` / `fixtures` 全过；
  `verify`：脚本 checksum 一致，manifest 无签名（预期，见上）。
- `tools/` 全量测试 38 passed（含更新后的两处三篇断言）。
- 静态 profile 过 open-typing-texts 权威 schema 的口径不变
  （entries.json / entries/*.json / ott.json 形态与 part1 一致，第三篇
  同 shape；typetype 侧 `test_texts_profile_passes_official_schemas`
  在 D4-part2 随新文本复核）。
