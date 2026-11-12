# L2 脚手架页（D5-part1）

浏览器内生成 rule 型 adapter 包的纯静态页：填表单 → 生成
`adapters/<id>/{adapter.json, code/rule.json, README.md}` → 拼 GitHub
`.../new` 链接一键开 PR。全程零服务器、零本地环境。

## 托管

- 文件：`docs/scaffold/index.html` + `docs/scaffold/scaffold.js`（自包含，
  无外部资源、无 CDN、无字体、无埋点）。
- GitHub Pages 源选 `docs/` 文件夹后，访问地址为
  `https://whynusn.github.io/ott-source-hub/scaffold/`。
- 本地直接双击 `index.html` 也能用（`fetch` 测试抓取仍受目标 API 的
  CORS 限制，与托管方式无关）。

## 文件分工

| 文件 | 作用 |
|---|---|
| `scaffold.js` | 纯逻辑：表单校验、包生成、JSON 路径提取预览、PR 链接拼装。浏览器与 node 共用同一份代码，`tools/test_scaffold.py` 用 node 跑它做门禁 |
| `index.html` | 页面 + 接线：表单、测试抓取（`fetch` 用户填的 API）、下载 / 复制、PR 步骤 |

## 与既有实现的同构口径（改动即改语义）

- 包形状与 `tools/hub.py new-source --type rule` 的骨架一致；JSON 输出与
  `hub.py dump_json` 同口径（2 格缩进、不转义非 ASCII、末尾换行）。
- `extractJsonPath` 是 typetype 侧 `ott_sdk/rule.py extract_json_path` 的
  逐行镜像；`classifyExtractSpec` 是 `ott_sdk/extract.py` 的镜像。
  注意引擎口径：`$.items[0]` 这种段会被当作字典键查，查不到返回空串——
  页面会直接报错，提示改用 `items[*]`。
- 表单校验与 `hub.py cmd_validate` 的 rule 分支同口径（id == 目录名、
  label 非空、rule.json 含 request），外加引擎路径子集检查。

## GitHub `.../new` 链接机制

链接形如：

```text
https://github.com/whynusn/ott-source-hub/new/main?filename=<路径>&value=<内容>
```

`filename` 与 `value` 均 URL 编码。打开后网页编辑器里文件内容已预填，
点“Commit changes”→“Propose changes”即进入开 PR 流程；三个文件各一个链接，
按页面第 6 步顺序点开即可。

限制：

- 浏览器 URL 长度有限（本页按 7000 字符设限）：内容过长的包走“下载 +
  手动上传”分支，页面会明示。
- `ott-repo.json` 是构建产物，投稿人不碰；PR 描述模板里写明了维护者步骤
  （`source_order` 登记 + `build` + 发布时重签），见 `buildPrBody`。
- 目标分支写在 `scaffold.js` 的 `SCAFFOLD_CONFIG.branch`（当前 `main`，
  即仓库默认分支）；改默认分支时同步改这里。

## 作用域（v1）

- 只做 **rule 型（L1）**：GET、无凭据、返回 JSON 的公开 API。
  需要 POST / 加密请求体 / 登录的接口走 L1.5 / L3 手工流程
  （见 `docs/adding-a-source.md`）。
- 上游 ToS 状态未知 / 明确禁止的源不默认启用（灰名单），见设计文档 §5.1。
- 测试抓取是浏览器直接请求用户填的 API：目标 API 不允许跨域（CORS）时
  会报错，这不影响生成包；页面会说明原因。
- 生成包默认带源级 rights（D6）：`license: unknown`（脚手架无法确立内容许可，
  诚实填 unknown）、`provenance: <API 主机>（公开 JSON API；内容版权归原作者）`、
  `status: active`；维护者可在 PR 中改写（见 `docs/adding-a-source.md` 的 rights 一节）。

## 测试

```bash
python -m pytest tools/test_scaffold.py -v
```

覆盖：包生成与 `new-source` 骨架同形、生成包过 `hub.py validate`
（临时仓）、JSON 路径提取与 Python 引擎逐例同值、表单校验正反例、
PR 链接可逆解码、页面零外部资源结构检查。

## D5-part2 演练：首个脚手架投稿已入库（ADR-007）

2026-11-12，以“不懂 git 的投稿人”视角完整走了一遍本页流程，目标上游
为 JokeAPI（公开 JSON API，无凭据、无 token、无付费）：

- 表单：`id=jokeapi`，`label=英文笑话`，API
  `https://v2.jokeapi.dev/joke/Programming,Misc,Pun?type=single&safe-mode`，
  `title ← $.category`，`content ← $.joke`，`truncate` 开，ToS 状态“允许”
  （官方文档说明无需 token、注册或付费）。
- 实测预览：对当时的真实响应抓取，标题取到 `Pun`、正文取到完整笑话；
  投稿人常犯的两个错误在提交前即被拦下——`$.items[0]` 写法被表单校验
  拒绝、错取 twopart 专属字段 `$.setup` 时预览正文为空。
- 生成包未经手工改动入库：`adapters/jokeapi/` 三个文件与本页
  `buildAdapterPackage` 输出逐字节一致（`tools/test_scaffold.py`
  演练断言钉死）；三个 `.../new` 开 PR 链接均在长度限制内且可逆解码。
- 维护者按 PR 描述登记 `source_order` 后，`validate / build /
  build --check / fixtures` 全过，`ott-repo.json` 含 `jokeapi`；
  `verify` 仍报 manifest 无签名——D4 起的既有状态，发布时统一重签。

演练结论：D5 验收“不懂 git 的用户按页操作能交出合规 PR”已覆盖。
