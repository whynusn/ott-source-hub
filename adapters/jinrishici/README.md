# jinrishici — 今日诗词（L2 ott-bridge）

来源：https://v1.jinrishici.com/all.json（今日诗词）

- 免费、无凭据；GET 每次返回随机一句古诗（JSON `{content, origin, author, category}`）。
- 层级：L2（`ott-bridge`，`bridge_kind: "generic-http"`）——客户端按
  `ott-bridge-response.schema.json` 解析单条 entry。
- 无凭据需求（`requires_credentials: false`）。

## 许可

- 今日诗词开放 API；内容为古诗词（多为公有领域作品）。
