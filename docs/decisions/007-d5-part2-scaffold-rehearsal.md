# ADR-007: D5-part2 L2 脚手架页收口（真实投稿演练 + 首个脚手架源入库）

> 日期：2026-11-13 ｜ 状态：已接受 ｜ 范围：`adapters/jokeapi/` / `hub.config.json` / `ott-repo.json` / `tools/test_scaffold.py` / `docs/scaffold/README.md` / `docs/adding-a-source.md` / `README.md`

## 背景

D5-part1（ADR-006）落了 L2 脚手架页：表单 → 生成 rule 型 adapter 包 →
一键开 PR 链接，34 项门禁证明“页面的代码是对的”。D5 验收是“不懂 git
的用户按页操作能交出合规 PR（演练）”——part1 证明了“页面能生成”，part2
要证明“真人按页操作能交出、且交出的包能入库”：选一个真实公开 API，从
填表开始走完投稿人视角全程，生成包未经手工改动入库，全门禁通过。

## 决定

### 1. 收口演练：以投稿人视角给真实上游填表，全程不写代码

目标上游 JokeAPI（`v2.jokeapi.dev`）：公开 JSON API，官方文档说明无需
API token、注册或付费；只取 `Programming / Misc / Pun` 三类 +
`safe-mode`，避开 Dark / Spooky 等重口分类与全部六项敏感 flag。表单：
`id=jokeapi`，`label=英文笑话`，`title ← $.category`，
`content ← $.joke`，`truncate` 开，标签 `joke, english`，ToS 状态“允许”。

演练步骤与结果（均用页面同一份 `scaffold.js` 逻辑执行，与浏览器内行为一致）：

- 表单校验：零错误、零警告。
- 实测预览：对 2026-11-12T19:48Z 的真实响应抓取，标题取到 `Pun`、
  正文取到完整笑话（样本钉在 `tools/test_scaffold.py`
  `JOKEAPI_LIVE_SAMPLE`）。
- 生成包：`adapters/jokeapi/{adapter.json, code/rule.json, README.md}`
  三个文件与 `buildAdapterPackage` 输出逐字节一致，未经手工改动。
- 一键开 PR：三个 `.../new` 链接长度 449 / 977 / 2115 字符，均在 7000
  限制内，可逆解码回原文。
- 维护者步骤（按 PR 描述模板）：`jokeapi` 登记进 `hub.config.json`
  的 `source_order`；`validate / build / build --check / fixtures`
  全过；`ott-repo.json` 新增 `ott-rule` 源 `jokeapi`（6 个源），
  `updated_at` 刷新，其余条目无变化。

### 2. 反向探针：投稿人常犯的两个错误在提交前就被页面拦下

- `contentPath` 写 `$.items[0]`（引擎不支持的写法）：`validateForm`
  拒绝，提示改用 `items[*]` 或外层 `$[n]`。
- 错取 twopart 专属字段 `$.setup`（single 类型响应里没有）：实测预览
  正文为空，投稿人当场可见、不会带着空提取去开 PR。

两项探针均已写成演练断言（`test_rehearsal_probes_catch_mistakes`），
不是一次性手工检查。

### 3. 本轮 hub 不改 `hub.py` 生产逻辑，只增收口测试与文档

生产代码零改动。新增 `tools/test_scaffold.py` 演练断言 7 项：表单干净、
实测样本提取、生成包与入库文件逐字节一致、source_order 登记、入库状态
在临时仓走完 validate → build → build --check → fixtures 全链路、
PR 链接可逆、反向探针。文档同步：`docs/scaffold/README.md` 记演练经过
与结论，`docs/adding-a-source.md` 标注 jokeapi 为首个脚手架投稿，
`README.md` 当前可用源表增一行。hub 无 `ARCHITECTURE.md`，结构树
（README 仓库结构节）不枚举单个源，无需改动。

## 未决 / 后续

- manifest 签名：仍为无签名状态（D4 起的既有状态，见 ADR-004/005）；
  `verify` 仍报“无签名”，其余门禁全过；维护者发布时用 `tools/hub.py sign`
  统一重签，本轮不持有私钥、不代签。
- 注册表 `registry.json` 的 hub 描述尚未提及新增源与脚手架演练：
  留待下次注册表重签时一并更新（ADR-004 未决项延续）。
- D5 收口：本轮后 D5 完成，进入 D6（治理与法律收口）。脚手架页 v1
  作用域不变：只做 GET、无凭据、JSON 的 rule 型；POST / 加密 / 登录
  仍走 L1.5 / L3 手工流程。

## 验证

- `validate`：6 个源通过（含 jokeapi）。
- `build`：`ott-repo.json` 6 个源；`build --check` 通过；
  `texts/` 静态 profile 内容无变化。
- `verify`：zenquotes 脚本 checksum 一致；manifest 无签名（预期，见上）。
- `fixtures`：zenquotes 回放通过；rule 型源按既有规则跳过回放。
- `tools/` 全量测试 79 passed（D5-part1 时 72 项 + 本轮演练 7 项），
  零新增失败。
- 演练表单与实测样本、生成包与入库文件逐字节一致的断言均在
  `tools/test_scaffold.py`（JOKEAPI_FORM / JOKEAPI_LIVE_SAMPLE），
  演练可复现、可回归。
