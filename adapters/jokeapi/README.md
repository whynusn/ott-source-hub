# jokeapi — 英文笑话（L1 ott-rule）

来源：https://v2.jokeapi.dev/joke/Programming,Misc,Pun?type=single&safe-mode

- GET 返回 JSON；提取：`title` ← `$.category`，`content` ← `$.joke`。
- 层级：L1（声明式规则，客户端受限解释器执行，无代码执行面）。
- 投稿方式：L2 脚手架页（`docs/scaffold/`）生成，未经手工改动。
- 贡献者：D5-part2 演练。

## 许可

- 上游 ToS 状态：允许（投稿人确认上游条款允许此类使用）。
- 投稿人补充：JokeAPI 官方文档说明：无需 API token、注册或付费即可使用（https://sv443.net/jokeapi/v2/）。
- 内容版权归原作者，按上游 API 条款使用；本包只描述“去哪里取、取哪个字段”，不复制、不存储上游正文。
