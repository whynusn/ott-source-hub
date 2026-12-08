# ADR-008: D6-part1 源级 rights 扩展 + 治理法律收口（hub 侧）

> 日期：2026-11-13 ｜ 状态：已接受 ｜ 范围：`tools/hub.py` / `adapters/*/adapter.json` / `docs/scaffold/scaffold.js` / `texts/deny-list.txt` / `texts/compliance-words.txt` / `TAKEDOWN.md` / `NOTICE` / `docs/adding-a-source.md` / `texts/README.md` / `README.md` / `tools/test_rights.py` / `tools/test_scaffold.py` / `ott-repo.json`（构建产物）

## 背景

D6（治理与法律收口）验收：`rights` 字段扩展（license / provenance / status）、
拒绝清单、合规扫描词表、TAKEDOWN 流程、NOTICE。D4 已在 `texts/` 埋了
拒绝清单与合规词表的起始版（各 12 条，文件头注明“D6 再扩”），注册表仓
骨架（D1）已有 `registry/GOVERNANCE.md` 与 `registry/TAKEDOWN.md`，
但 hub 本仓没有源级权利字段、没有 hub 级下架流程、没有 NOTICE。

本轮是 D6-part1：hub 侧功能落地（协议层 + 生成 + 门禁 + 文档）。
D6-part2 再做 typetype 客户端的 `rights.status` 落地（停用 taken-down 源、
disputed 警告展示）与全流程收口演练（违规投稿被 CI 拦截 + 下架标记演练）。

## 决定

### 1. 协议层先行：源级 rights 进 ott-repo schema（协议仓 commit 776f462）

`ott-repo.schema.json` 新增 `$defs.sourceRights`（license 枚举
CC0 / public-domain / CC-BY / CC-BY-SA / original / mixed / unknown；
provenance ≤200 字；status 枚举 active / disputed / taken-down，默认 active），
五种源类型均可声明；`ott-script` 在原 `min_api_level` 之上合并三字段，
规则内 `rule.rights.min_api_level` 含义不变。`repo-manifest-spec.md`
记 status 语义：disputed 继续服务但警告，taken-down 客户端必须停用，
源保留在 manifest 内备审计。新增 valid-rights / invalid-rights-bad-status
fixtures；协议仓全量 91 passed。

注意：hub CI 的 schema job 钉扎协议仓 tag `v1.2.0-rc1`（供应链安全），
线上 CI 在协议仓下一次打 tag 之前仍用旧 schema——本轮已用本地新 schema
校验通过（见“验证”），tag 升级是维护者发布动作，不由本轮代办。

### 2. hub 生成：rights 从 adapter 包聚合进 manifest

- `tools/hub.py` 新增 `normalize_source_rights(pkg, default_provenance)`：
  非法 license / status / 超长 provenance / 未知字段 / 非法 min_api_level
  均抛 ValueError；`build_source` 对四类源都发射 `rights`，未声明时取
  默认值（license unknown、status active，provenance 按源类型从上游地址派生：
  rule 取 `request.url`、bridge 取 endpoint、script 取 script_url、
  instance 取 authority）。
- `validate` 在包检查时即校验 rights 形状（不等 build 才报错）；
  `build` 捕获归一化错误返回 1 而不是抛 traceback。
- `new-source` 三类骨架都带默认 rights；脚手架页 `buildAdapterPackage`
  同步带默认 rights（provenance 为 `<API 主机>（公开 JSON API；内容版权归原作者）`），
  保持与 `new-source` 骨架同形的 D5 不变量；`jokeapi` 的入库文件用脚手架
  本身重新生成（逐字节一致断言继续钉死）。
- 六个现存源全部写显式 rights：五 rule/bridge/script 源 license 均为
  `unknown`（诚实标注：内容许可由上游控制、尚未确立，不是“可自由使用”），
  texts-library 为 `mixed`（每篇见 front-matter license）；zenquotes
  保留 `min_api_level: 2` 并合并三字段。
- `build` 后 `ott-repo.json` 六源全部带 rights，`updated_at` 刷新，
  旧签名丢弃（D4/D5 同一口径：维护者发布时 `sign` 统一重签，本轮不持有私钥、不代签）。

### 3. 拒绝清单与合规词表扩充（D4 起始版 → D6 扩展版）

- `deny-list.txt`：12 → 20 条。新增歌谱、连载中、网络小说、教辅、模拟题、
  转载自、转载于、盗载，各条均在文件头写清归类理由；“转载自/转载于”命中时
  投稿人可改写 source 为原始出处重投（转载本身不等于侵权，但无法证明授权时宁可拒绝）。
- `compliance-words.txt`：12 → 27 条。新增赌球/六合彩/私彩、冰毒/海洛因/
  大麻/摇头丸、强奸/猥亵/人口贩卖、绑架/制造炸弹/爆炸物/枪支买卖、邪教。
  口径仍是“宁可误拦，不放行”：命中即 CI 失败进人工复核。
- 既有三篇文本（静夜思/登鹳雀楼/春晓）用扩充后词表复核全部通过；
  新模式与新合规词的探针拒绝均已写成 `test_rights.py` 断言。

### 4. hub 级 TAKEDOWN.md 与 NOTICE

- 根目录 `TAKEDOWN.md`：本仓内源与文本的下架流程——Issue 标题前缀
  `[takedown]`、受理（可先行标 disputed/taken-down 再补公示）、核实
  （7 天回应期）、执行（文本删除；源不删包、只把 `rights.status` 改为
  taken-down；权利信息错误只更正字段）、公示、申诉（可恢复 active，
  文本恢复需重新 PR 过 CI）。hub 级除名仍走 `registry/TAKEDOWN.md`。
- 根目录 `NOTICE`：本仓库 CC-BY-SA-4.0；各源 license/provenance 一览表；
  “规则不等于内容”边界（规则源只分发取数描述，不复制、不存储上游正文）；
  社区文本库许可白名单指针；下架通道与隐私声明（不收集用户数据）。

### 5. 本轮 hub 不改客户端，客户端行为不变

typetype 的 `_normalize_source` 目前丢弃未知的源级键：新 manifest 的
`rights` 在旧客户端上被静默丢弃，不影响加载与订阅（已用 typetype 的
`test_ott_repo_manifest.py` 与 `test_ott_hub_integration.py` 对新
manifest + 新 schema 实测通过）。客户端对 `status` 的落地（停用/警告）
是 D6-part2 的工作。

## 未决 / 后续

- D6-part2：typetype 归一化保留源级 rights；`taken-down` 源停用、
  `disputed` 源警告展示；收口演练：一份违规文本投稿被 CI 拦截、
  一份源被标 taken-down 后客户端停用；收口 ADR + ARCHITECTURE 同步。
- 脚手架页目前只生成 rule 型包的默认 rights；POST / 加密 / 登录类源
  仍走手工流程，其 rights 由投稿人在 `adapter.json` 里声明（见
  `docs/adding-a-source.md` 的 rights 一节）。
- 协议仓 schema 的 tag 升级（`v1.2.0-rc1` → 含 rights 的新 tag）与 hub CI
  的 TAG 换版，由维护者发布时一并处理。
- manifest 签名：仍为无签名状态（D4 起的既有状态）；维护者发布时用
  `tools/hub.py sign` 统一重签。
