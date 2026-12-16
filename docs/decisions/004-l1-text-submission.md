# ADR-004: D4-part1 L1 文本投稿（社区文本库 texts/ + 静态 profile 接入）

> 日期：2026-11-13 ｜ 状态：已接受 ｜ 范围：`texts/` / `tools/texts_check.py` / `tools/hub.py`（`texts` 子命令 + 静态 profile 生成 + `instance_id` 修正）/ `adapters/texts-library/` / `.github/workflows/ci.yml`

## 背景

设计文档把 L1 文本投稿定为生态的命脉（§3）：“文本才是用户真正消费的东西，
规则只是管道。先让文本投稿跑起来，再谈规则投稿。”D4 的验收是“从零投一份
公有领域文本，全程不写代码，CI 通过即发布”。此前 hub 只有规则/桥接/脚本三种
动态源，没有托管静态文本的形态；客户端虽有 Static Profile 消费能力
（`ott_sdk.hub_client.InstanceClient`），但没有任何一个 hub 用它发布文本。
本轮落 L1 的完整闭环：投稿形态 + CI 门禁 + 静态 profile 生成 + manifest 接入。

## 决定

### 1. 投稿单元：一个 `.txt` + `---` 文件头，不引入 YAML 依赖

文件 `texts/<id>.txt`，头部为 `---` 包裹的 `key: value` 单行块，之后是正文。
必填 `title` / `author` / `source` / `license`，可选 `language`（默认 `zh`）/
`tags`。解析器是 `tools/texts_check.py` 里的 30 行手写解析——不引入 PyYAML，
保持 hub 工具“零依赖、任何贡献者都能跑”的约束；未知字段与重复字段直接拒绝，
防止 `licence` 这类拼写错误悄悄入库。

`id`（文件名 stem）须匹配 `[a-z0-9][a-z0-9_]*`：与 Static Profile 的
`entry_id` / `source_key` schema 口径（`^[A-Za-z0-9_]+$`）一致，
投稿时即卡住，不留到 schema 校验才暴露。

### 2. 许可白名单是硬门禁，不是建议

只收 `CC0` / `public-domain` / `CC-BY` / `CC-BY-SA` / `original`（作者原创声明）
五类；`license` 与 `source` 缺一即拒绝入库（设计文档 §5.2）。值归一化
（`CC-BY-4.0` → `CC-BY`、`public domain` → `public-domain`），但不放宽集合。
`original` 是投稿人的声明：CI 无法核实作者身份，只记录声明本身；冒名投稿
由举报通道 + 下架流程处理，不在投稿时做身份核验（零服务器铁律下没有核验手段）。

### 3. 拒绝清单与合规扫描分两层，命中都进人工复核

- `texts/deny-list.txt`（来源层）：歌词、连载小说、教材、考试真题、未授权转载，
  匹配投稿的 `source` / `title`——这类“来源不收”，与内容质量无关。
- `texts/compliance-words.txt`（内容层）：命中正文即 CI 失败，PR 里人工复核。
  口径是“宁可误拦，不放行”（设计文档 §8）；起始版只有十余个无歧义词，
  D6 再扩。两份词表都在仓内公开维护，调整本身走 PR。

### 4. 查重：正文哈希 + 标题作者双重

归一化正文（统一换行、每行去尾空白、去首尾空行）的 sha256 全仓唯一；
同一 `title` + `author` 也只收一份，重名不同篇须在标题后加 `（其一）/（其二）`
区分。查重在 `texts_check.check_all` 里做，不依赖外部服务。

### 5. 静态 profile 是构建产物，revision 由内容哈希派生

`hub.py build` 从 `texts/*.txt` 生成 `entries.json` / `entries/<id>.json` /
`segments/<revision>/<n>.txt` / `sources.json` / `ott.json`，形态对齐 OTT Core v1
Static Profile（typetype 客户端 `InstanceClient` 的既有消费路径，不改客户端
生产代码）：
- 短文（≤ 1000 字）走 `inline`：详情里直接含全文；
  长文走 `segmented`：详情只含分段信息，客户端按需拉分段。
  1000 与客户端 `DEFAULT_STATIC_SEGMENT_SIZE` 取同一值。
- `revision_id` = `r` + 正文 sha256 前 12 位：正文一改 revision 即变，
  旧分段随构建清理，客户端不会把旧分段拼到新正文上。
- 详情含 `content_hash`（全文 sha256）：完整性锚点已发布；客户端现阶段不做
  逐段验签（信任锚仍是 manifest 签名 + TOFU，与规则源的上游内容口径一致），
  逐内容验签列为后续加固项。
- 生成内容不含时间戳：构建确定性，`build --check` 才能稳定比对；
  新鲜度由 revision 与 manifest 的 `updated_at` 表达。
- `build` 在生成前先跑 `texts` 检查：坏文本进不了构建产物；`build --check`
  同时比对 manifest 与 profile 文件，并报告残留的旧生成文件。

### 6. manifest 接入：`texts-library` 是 `ott-instance`，三通道端点

`adapters/texts-library/`（`type: "instance"`）把 `texts/` 静态 profile 挂进
manifest，authority 为 `texts.ott-source-hub`，三通道按 priority 升序 failover：
Pages → jsDelivr → raw。客户端已有 `_InstanceClient` 联邦聚合，
订阅后自动出现在开源文库，不改客户端生产代码（消费证明见 typetype 侧
`tests/test_ott_sdk_texts_library.py`）。

### 7. 顺带修正：`build_source` 不再向 ott-instance 写 `instance_id`

`instance_id` 不在 ott-repo schema 的 ott-instance 白名单内
（`additionalProperties: false`），旧代码一旦有 instance 包就会让 CI 的 schema
job 变红。删除该字段：`authority` 本身就是实例身份。`validate` 同时收紧：
instance 包只允许白名单键，且 `authority` / 非空 `endpoints` 必填，
endpoint 的 `profile` 只允许 `static` / `service`。

## 未决 / 后续

- 客户端展示：详情里的 `author` / `license` / `source` 暂只进详情 JSON，
  列表摘要经 `normalize_summary` 会丢弃这些字段；条目“关于此源 / 许可”展示
  留 D4-part2。
- manifest 签名：本轮加源后旧签名按既有流程丢弃（见 `docs/adding-a-source.md`），
  维护者发布时用 `tools/hub.py sign` 统一重签；`verify` 报“无签名”是预期状态，
  不是回归——其余门禁（validate / texts / build --check / fixtures / 脚本 checksum）
  全部通过。
- 注册表 `registry.json` 的 hub 描述尚未提及文本库：改描述会动注册表签名，
  留待下次注册表重签时一并更新，不单为一句话重签。
- 合规词表 D6 再扩；拒绝清单随投稿实践调整。

## 验证

- `python tools/hub.py texts`：2 篇试点通过；
  `validate` / `build` / `build --check` / `fixtures` 全过；
  `verify`：脚本 checksum 一致，manifest 无签名（预期，见上）。
- `tools/` 全量测试 38 passed（新增 `test_texts_check.py` 14 项 +
  `test_texts_profile.py` 7 项）。
- manifest 与静态 profile 分别过 open-typing-texts 权威 schema
  （`ott-repo.schema.json` / `entry-summary` / `entry-detail` / `static-profile`，
  `v1.2.0-rc1`）。
- 试点文本：李白《静夜思》、王之涣《登鹳雀楼》，均为公有领域。
