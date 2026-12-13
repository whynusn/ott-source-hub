<!-- 状态: active | 最后验证: 2026-11-24 -->
# 架构决策记录（ott-source-hub）

> 联邦注册表 / 背书 / L1 文本投稿 / L2 脚手架 / 治理法律收口（D1–D6）
> 的决策索引。索引由生成脚本从各 ADR 文件头机械提取后生成；
> 生成脚本：`~/workspace/goals/typetype-ott/hidden_files/regen_hub_adr_index.py`
> （`--check` 校验 / `--apply` 重生成）。手工改表会被覆盖。

## 索引

| 编号 | 标题 | 日期 | 状态 |
|:---|:---|:---|:---|
| 001 | [联邦注册表索引（D1-part1）](./001-registry-index-federation.md) | 2026-11-12 | accepted |
| 002 | [注册表发布签名流程（D1-part2）](./002-registry-publish-signing.md) | 2026-11-12 | accepted |
| 003 | [D3-part1 背书文件格式与验签（聚合后端）](./003-endorsement-format-verification.md) | 2026-11-12 | accepted |
| 004 | [D4-part1 L1 文本投稿（社区文本库 texts/ + 静态 profile 接入）](./004-l1-text-submission.md) | 2026-11-13 | accepted |
| 005 | [D4-part2 L1 文本投稿收口（投稿全流程演练 + 第三篇试点）](./005-d4-part2-l1-closure.md) | 2026-11-13 | accepted |
| 006 | [D5-part1 L2 脚手架页（表单 → adapter 包 → 一键开 PR）](./006-d5-part1-scaffold-page-l2.md) | 2026-11-13 | accepted |
| 007 | [D5-part2 L2 脚手架页收口（真实投稿演练 + 首个脚手架源入库）](./007-d5-part2-scaffold-rehearsal.md) | 2026-11-13 | accepted |
| 008 | [D6-part1 源级 rights 扩展 + 治理法律收口（hub 侧）](./008-d6-part1-rights-governance.md) | 2026-11-13 | accepted |
| 009 | [L0 Issue 模板 + 源认领登记 + rights.status unmaintained](./009-l0-issue-templates-claims.md) | 2026-11-24 | accepted |
| 010 | [IPFS 作为第四镜像通道（注册表侧：可选 ipfs_cid）](./010-ipfs-fourth-mirror-channel.md) | 2026-11-24 | accepted |
| 011 | [认领中间态进注册表（claims 发布 + unmaintained 共存）](./011-claims-in-registry.md) | 2026-11-24 | accepted |
| 012 | [schema CI 钉 commit——旧 tag schema 落后于 manifest](./012-schema-pin-commit.md) | 2026-12-09 | accepted |
| 013 | [CI 完整性——actions/runner/pip 钉版 + 凭据不落盘](./013-ci-integrity.md) | 2026-12-13 | accepted |
