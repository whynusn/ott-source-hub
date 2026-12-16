# 背书（Endorsements）

> 背书不是准入。任何人都能建 hub、任何 hub 都能被订阅；背书只是排序与展示信号。
> 一份伪造的背书会被验签拒绝，永远不会抬高展示的背书数。

## 背书是什么

一个 hub 的维护者用**自己的私钥**对另一个 hub 的 `(repo_id, 公钥指纹)` 签名，
表示“我认这个 hub”。签名对象是以下两个字段的 canonical JSON（与 manifest /
注册表签名同一口径：`sort_keys` + 紧凑分隔符 + UTF-8）：

```json
{"target_pubkey_fingerprint": "<64 位 hex>", "target_repo_id": "<目标 hub 的 repo_id>"}
```

客户端（typetype `ott_sdk.endorsements`，见 ADR-418）用注册表里登记的背书人公钥
验签；验签通过才计入展示的背书数。

## 文件格式

每份背书一个文件，以 PR 形式提交到本目录，文件名：

```
<endorser_repo_id>--<target_repo_id>.json
```

文件内容（5 个字段，缺一不可）：

```json
{
  "endorser_repo_id": "io.example.hub-a",
  "target_repo_id": "io.example.hub-b",
  "target_pubkey_fingerprint": "<目标 hub 在 registry.json 里登记的指纹>",
  "signature": "<128 位 hex，Ed25519 签名>",
  "signed_at": "2026-11-12T22:00:00+08:00"
}
```

## 工作流

1. **签发**（背书人本地，私钥绝不进仓）：
   ```bash
   python tools/registry_endorse.py sign --key-file <背书人种子文件> \
       --endorser <背书人 repo_id> --target <目标 repo_id> \
       --target-pubkey <目标指纹> --registry registry/registry.json
   ```
   `--registry` 用于交叉核对：背书人必须是注册表已列 hub、目标指纹必须与登记一致，
   否则拒绝签发。自背书直接拒绝。
2. **提交**：把生成的文件以 PR 交到本目录。评审只看“文件格式对不对”，不审背书内容——
   背书是背书人自己的判断，注册表不替任何人背书。
3. **聚合**（维护者合并 PR 后）：
   ```bash
   python tools/registry_endorse.py aggregate   # 把验签通过的文件折进 registry.json
   python tools/registry_check.py --verify-endorsements  # 复核发布形态
   python tools/registry_sign.py --key-file <注册表种子>  # 内容已变，必须重签
   ```
   聚合是**全量替换**：`registry.json` 里各 hub 的 `endorsements` 数组完全由本目录
   的文件生成。删文件 = 撤销背书，下次聚合即从索引里消失。发布形态里每条背书只剩
   `{endorser_repo_id, signature, signed_at}`（目标就是外层 hub 本身，无需重复）。

## 验签规则（签发端与客户端同一套）

- 背书人必须是注册表已列的 hub（公钥取自注册表登记，不另行带外取 key）；
- 不许自背书（endorser == target 直接拒绝）；
- 同一目标每个背书人只计一份（重复的第二份无效）；
- 目标指纹必须与注册表登记一致——目标换了 key，旧背书自动失效，不继承；
- 签名必须验过背书消息；伪造、错 key、篡改一律拒绝；
- 目标未知或已被 `suspended` 的背书不聚合。

## 撤销

背书人提 PR 删掉自己的背书文件即可；维护者合并后下次聚合即撤销。目标 hub 换 key
后旧背书自动失效，无需手动清理。
