# hitokoto — 一言（L1 ott-rule）

来源：https://v1.hitokoto.cn/?c=i（中文一言 API）

- 免费、无凭据；GET 返回单条中文一言 JSON。
- 提取：`title` ← `$.from`，`content` ← `$.hitokoto`。
- 层级：L1（声明式规则，客户端受限解释器执行，无代码执行面）。

## 许可

- 一言开放 API（v1.hitokoto.cn）；内容版权归原作者，按 API 条款使用。
