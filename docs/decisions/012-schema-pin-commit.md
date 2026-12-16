# ADR-012: schema CI 钉 commit——旧 tag schema 落后于 manifest

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：hub CI schema job 的上游 schema 引用
> 前置：2026-12-08 hub PR #2 首推 CI 两项红——hub-checks（manifest 无签名，既有治理例外，私钥不在本机，不伪造签名、不改警告放行）与 schema（本 ADR）

## 背景

schema job 把权威 schema 钉在 open-typing-texts 的 tag
`v1.2.0-rc1`（旧布局 `schemas/`）。此后 manifest 按 D6/ADR-465
等决策新增源级 `rights`、`source_id` 与 `ipfs_cid` 等字段，
旧 schema 的 `additionalProperties: false` 直接拒绝
（本地复现：`Additional properties are not allowed ('rights',
'source_id' were unexpected)`）。新 schema 在 texts 的
`dev/spec-sdk-split` 分支 `spec/schemas/` 下，尚未打 tag；
manifest 对新 schema 本地验证通过（ott-repo 与 ott-rule-v2
均 OK）。

## 决定

schema 引用从旧 tag 改钉 texts dev 分支 head 的不可变 commit
`52f9bb3858934709de360f500dbb2739fc2ae677`，路径同步为
`spec/schemas/`。钉 commit 与钉 tag 同样可复现、同样防上游
静默变更（供应链口径不变）；texts 合并并打新 tag 后，再把
REF 换成新 tag。升级 schema 仍须经本仓 review 改这一行。

hub-checks 的 verify 无签名失败维持既有例外：等用户签名或
用户拍板，不在本 ADR 范围内动它。

## 影响

- 只改 `.github/workflows/ci.yml` 一处引用与注释；manifest、
  adapter 包、注册表产物一字未动。
- 本地以钉住的 commit 远程取 schema 验证 manifest：两份
  schema 均通过。
