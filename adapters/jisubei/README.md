# jisubei — 极速杯每日文本（L1.5 ott-rule，AES 逆向）

来源：https://www.jsxiaoshi.com/index.php/Api/Text/getContent（赛文 API）

- 极速杯（52dazi 打字比赛）每日文本；POST 需 AES-CBC 加密请求体。
- 本源以 L1.5 DSL 规则（`steps`）内联在 manifest：`aes_cbc_encrypt` → `base64_encode` →
  `regex_replace`（去首字符）→ `concat` 包裹为 `{"0": ...}`。密钥/IV 为公开逆向参数。
- 层级：L1.5（受限 DSL 引擎，45 原语白名单，无任意代码执行面）。

## 许可

- 逆向参数仅供技术学习；抓取行为应遵守目标站 robots.txt 与当地版权法，使用者自负全责。
- 本规则仅分发请求构造声明，不托管任何正文内容。
