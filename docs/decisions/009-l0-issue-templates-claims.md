# ADR-009: L0 Issue 模板 + 源认领登记 + rights.status unmaintained

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`spec/schemas/ott-repo.schema.json` / `spec/repo-manifest-spec.md`（协议仓 commit 1215802）/ `tools/hub.py` / `claims.json` / `.github/ISSUE_TEMPLATE/` / `docs/claiming-a-source.md` / `registry/GOVERNANCE.md` / `README.md` / `tools/test_claims.py` / `tools/test_issue_templates.py` / `tools/test_texts_profile.py`（1 行）

## 背景

去中心化设计文档（`ott-decentralization-design.md` §三、四）定下的四级贡献
阶梯里，L0（Issue 模板填空，零 git）与源认领制（CODEOWNERS 式）一直只有
文字，没有落地：本仓 `.github/` 只有 CI，没有任何 Issue 模板；
`GOVERNANCE.md` 的“源认领”一节只写了“在源 README 里写认领人”，没有机器
可读的登记、没有校验、没有失效规则；`rights.status` 只有 active /
disputed / taken-down 三态，“长期无人认领的源标记 unmaintained”写在设计
文档里却没有对应的状态值。

本轮是 D6 治理收口 part2（协议 + hub 侧），对应 09:00 方向提问的选项
“L0 Issue 模板 + 文本源认领”。typetype 客户端的 `unmaintained` 展示
（徽章 / 文案）是 part2，见“遗留”。

## 决定

### 1. 协议层先行：rights.status 新增 unmaintained（协议仓）

- `ott-repo.schema.json` 两处 `status` 枚举（`$defs.sourceRights` 与
  ott-instance 行内）均加 `unmaintained`，描述同步。
- `repo-manifest-spec.md` 状态表与语义段同步：unmaintained = 无人认领的源，
  客户端继续服务、降级展示（没有人盯着上游变化，条目可能悄悄过期）。
- 新 fixture `valid-rights-unmaintained.json`（Jokes 源改 unmaintained，
  其余三态保留）挂进 `VALID_FIXTURES`；`invalid-rights-bad-status.json`
  仍用 `removed`，继续被拒。
- 注意：hub CI 的 schema job 钉扎协议仓 tag `v1.2.0-rc1`（供应链安全），
  线上 CI 在协议仓下一次打 tag 之前仍用旧 schema——本轮已用本地新 schema
  校验通过（见“验证”），tag 升级是维护者发布动作，不由本轮代办（ADR-008
  同款处理）。

### 2. hub 生成：RIGHTS_STATUSES 加 unmaintained

- `tools/hub.py` 的 `RIGHTS_STATUSES` 加 `"unmaintained"`；
  `normalize_source_rights` 不动（枚举驱动）。本次没有源被标记
  unmaintained，`ott-repo.json` 构建产物零变化，`build --check` 直接通过。
- 兼容性：旧客户端把未知状态归一为 active（typetype
  `ott_federation_provider.py` 的 `else "active"` 分支），本值发出后旧
  客户端仍可正常服务，不中断；新客户端的展示见“遗留”。

### 3. 源认领登记：claims.json + validate 强制校验

- 仓根新增 `claims.json`（`{version: 1, claims: [...]}`，机器可读）：
  每条认领 `{source_id, claimed_by (GitHub handle), since (YYYY-MM-DD),
  可选 note ≤200 字}`。六个现存源种子认领均为维护者 `whynusn`、
  `since` 2026-11-24（认领制落地当天登记）。
- `tools/hub.py` 新增 `validate_claims(root, adapter_statuses)`（纯标准库），
  在 `cmd_validate` 末尾调用，与 adapter 校验同一错误通道：
  文件缺失、version 不是 1、未知顶层/条目字段、源不存在、一源多条、
  handle 非法、since 非法或晚于今天、note 超长、**已标记 unmaintained
  的源仍有认领**，一律拒绝。空 claims 列表合法（零认领也是合法状态）。
- 认领不是权限：只回答“这个源有人管吗”，不改合并/签名/发布权。
  认领超过 12 个月无动静，维护者公示 7 天后可移除（流程见认领指南）。

### 4. L0 Issue 模板：三份表单 + config

`.github/ISSUE_TEMPLATE/` 新增：

- `text-request.yml`（想要一份文本）：标题 / 作者 / 来源 / 许可（下拉，
  白名单五类 + 未知）必填；开头几行、为什么想要可选；两条确认勾选必填。
- `source-request.yml`（想要一个网站做源）：网站名称 / 地址 / 能取到什么
  内容 / 上游 ToS 状态（允许 / 未知 / 明确禁止）必填；备注可选。
- `report.yml`（举报 / 下架举证）：举报对象（hub / 源 / 静态文本）/
  目标 / 证据 / 期望处理（含“标记无人维护”）必填；补充说明可选；属实确认必填。
- `config.yml`：禁用空白 Issue；两个联系链接（投稿指南、治理与除名规则）。

三份表单**均不写 `labels:`**：label 须在仓库里存在才能被应用，模板里写
不存在的 label 会静默失效；triage 打 label 是维护者的动作，见测试锁定。

### 5. 文档同步

- 新增 `docs/claiming-a-source.md`（怎么认领、认领何时失效、与 L0 的关系）。
- `registry/GOVERNANCE.md`：§源认领改写为 claims.json 机制 + 失效规则；
  §除名加一句：举证走 report 模板。
- `README.md` 目录树：加 `claims.json`、`.github/`、认领指南三行。

## 验证

- 协议仓：旧 schema 下新 fixture 应拒（已验红）；`test_repo_manifest.py`
  14 passed；全量 91 passed / 57 subtests，与 D6 基线一致，新增失败 0。
- hub 新测试 20 passed（`test_claims.py` 13 + `test_issue_templates.py` 7）；
  改前红：旧 hub.py 下认领测试 13 失败（模板测试与 hub.py 无关，仍过）。
- hub `tools/` 全量 **113 passed**（基线 93 passed + 1 个既有失败；
  本轮新增 20 通过，并顺手修了那个既有失败——见下）。
- 附带修复（既有失败，非本轮引入）：`test_texts_profile.py` 的
  `test_manifest_instance_entry_has_no_instance_id` 在 HEAD 即失败——D6-part1
  给 manifest 的 instance 条目加了 `rights`，该测试的期望键集没同步。
  已在期望键集里补 `"rights"`（断言“无 instance_id”的本意不变）；
  stash 对照确认改前即失败。
- hub 五条命令：`validate` / `build --check` / `fixtures` / `texts` 全过；
  `verify` exit 1 与基线一致——manifest 当前无签名（D6-part1 丢弃旧签名，
  维护者发布时统一重签，本轮不持有私钥、不代签）；checksum 一致。
  输出与改前基线逐行相同，无新增失败。

## 遗留

- **part2（客户端，下轮）**：typetype 接受并展示 `unmaintained`——
  `ott_sdk/manifest.py` 的 `RIGHTS_STATUSES` 与
  `ott_federation_provider.py` 的状态白名单加新值；
  `SourceBadges.js` 的 `rightsStatusLabel` / `rightsStatusColor` 加
  “无人维护”徽章与文案；`RepoEntriesPanel` / `SourceInfoDialog` 相应展示；
  目标测试 + ui_probe 截图（需一个 unmaintained 源的 fixture manifest）。
  在 part2 落地前，旧客户端把 unmaintained 归一为 active 正常服务，
  不中断、不误判。
- 协议仓下次打 tag 后，hub CI 的 schema job 钉扎 tag 须同步升级
  （维护者发布动作）。
- 方向提问（09:00）仍未回复；本轮按既定口径未重问，沿 09:00 选项自主
  推进了 L0 + 认领这一项。
