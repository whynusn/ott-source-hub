# zenquotes — 英文随机名言（L3 ott-script）

来源：https://zenquotes.io/api/random

- 免费、无凭据、无账号；每次 GET 返回一句随机英文名言（JSON 数组）。
- 内容为英文名言，作者见 `a` 字段；单条 inline entry。
- 权限：仅 `network: ["zenquotes.io"]`，无凭据读取、无文件写入。
- 层级：L3（Python 脚本，沙箱执行）——仓库必须签名且 `trust_state=verified` 客户端才执行。

## 许可

- 目标服务为免费公开 API；抓取行为应遵守其服务条款。
- 本脚本产出内容为英文名言引用，不托管于本仓库（脚本分发，非正文分发）。
