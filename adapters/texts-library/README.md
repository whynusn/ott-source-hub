# 社区文本库（静态）

本仓 `texts/` 目录的社区投稿文本，以 OTT Core v1 Static Profile 形态发布：
客户端订阅 manifest 后，在开源文库里按 `texts.ott-source-hub` authority
聚合展示（条目来自 `texts/entries.json`，详情见 `texts/entries/<id>.json`，
长文分段见 `texts/segments/<revision>/<n>.txt`）。

## 这不是一个 adapter 包的“源”

它没有 rule / script / bridge：`type: "instance"` 只是把 `texts/` 这个静态
profile 挂进 manifest 的载体。文本本身的唯一事实来源是 `texts/*.txt`，
front-matter 规范、许可白名单、查重与合规扫描见 `texts/README.md`；
`texts/entries.json` 等静态文件全部由 `tools/hub.py build` 生成，勿手改。

## 三通道端点

优先级即尝试顺序（客户端按 priority 升序 failover）：

1. GitHub Pages：`https://whynusn.github.io/ott-source-hub/texts/`
2. jsDelivr：`https://cdn.jsdelivr.net/gh/whynusn/ott-source-hub@main/texts/`
3. raw.githubusercontent：`https://raw.githubusercontent.com/whynusn/ott-source-hub/main/texts/`

三个通道 serving 同一份 `texts/` 内容；任一通道挂了，客户端按顺序试下一个。
