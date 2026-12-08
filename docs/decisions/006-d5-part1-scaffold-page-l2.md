# ADR-006: D5-part1 L2 脚手架页（表单 → adapter 包 → 一键开 PR）

> 日期：2026-11-13 ｜ 状态：已接受 ｜ 范围：`docs/scaffold/index.html` / `docs/scaffold/scaffold.js` / `docs/scaffold/README.md` / `tools/test_scaffold.py` / `docs/adding-a-source.md` / `README.md`

## 背景

D5 验收是“不懂 git 的用户按页操作能交出合规 PR（演练）”。L2 的门槛不在
写规则本身——rule 型包只有三个小文件——而在“装 Python、懂 JSON Schema、
懂 git 提交流程”这三道坎。设计文档 §3 定了破局招：GitHub Pages 纯静态页，
填表单 → 浏览器本地生成 `adapter.json` / `rule.json` → 拼
`github.com/.../new` 链接开 PR，全程零服务器、零本地环境。

part1 落功能：页面、生成逻辑、门禁测试、文档接线。part2 再做收口演练
（按页操作交一份真实合规 PR 的全流程演练 + 闭环断言）。

## 决定

### 1. 脚手架页只做 rule 型（L1），GET + 无凭据 + JSON

页面表单只收：源 id / 名称 / 标签 / 贡献者、API 地址、标题与正文两条
JSON 路径、截断开关、上游 ToS 状态与补充说明。生成固定三个文件，
与 `tools/hub.py new-source --type rule` 的骨架同形（字段与顺序一致，
JSON 输出与 `hub.py dump_json` 同口径：2 格缩进、不转义非 ASCII、末尾换行）。

作用域是刻意收窄的：需要 POST / 加密请求体 / 登录的接口仍走 L1.5 / L3
手工流程（`docs/adding-a-source.md` 已写明分流）。L2 的用户画像是
“会上网的人”，不是开发者；把复杂形态塞进表单只会让校验与解释成本
爆炸，收窄反而保住了“按页操作就能交”的验收。

### 2. 纯逻辑与页面分离，同一份 JS 跑在浏览器与 node 里

`scaffold.js` 不含 DOM、不含网络：校验、包生成、JSON 路径提取预览、
PR 链接拼装全是纯函数，浏览器里挂 `window.OttScaffold`，node 里
`module.exports`。`tools/test_scaffold.py` 用 node 跑它做门禁——页面逻辑
不再是“只能人眼点一点”的黑盒。

### 3. 预览提取与客户端引擎逐行同语义，引擎口径不替用户猜

`extractJsonPath` 是 typetype 侧 `ott_sdk/rule.py extract_json_path` 的
逐行镜像（`$.a.b` / `$[n]` / `items[*].title` / `$` 整体 stringify、
列表取首个非空、字典取 title/name/text/content/value、布尔按 Python
`str(True)="True"` 输出）。`classifyExtractSpec` 是
`ott_sdk/extract.py` 的镜像。

镜像过程中挖出两个引擎静默口径，页面直接拦下、不替用户猜：

- `$.items[0]`：引擎把 `items[0]` 当字典键查，查不到返回空串——表单报错，
  提示改用 `items[*]`。
- `$[1].content`：引擎的索引分支取到元素后直接 stringify，`.content`
  后缀被静默丢弃——表单报错，提示顶层列表只填 `$[n]`。

两个口径都由 Python 引擎实测确认（`$[1].content` 实测返回整条元素的
title `"B"`，而非 `content` 字段值），测试里逐例钉死。

### 4. 上游 ToS 状态进包：未知 / 禁止不上默认启用

设计文档 §5.1 要求每个 adapter 的 README 写明上游 ToS 状态，未知或禁止
的上游不进默认启用、进灰名单。页面把 ToS 状态做成三选一必填项：
`allowed` → `default_enabled: true`；`unknown` / `forbidden` →
`default_enabled: false` + 警告 + README 灰名单行。README 同时写明
“本包只描述去哪里取、取哪个字段，不复制、不存储上游正文”。

### 5. 一键开 PR 用 GitHub 网页端 `.../new` 链接，不自建任何提交通道

每文件一个链接：`https://github.com/whynusn/ott-source-hub/new/main?filename=<路径>&value=<内容>`，
打开后内容已预填，点“Commit changes”→“Propose changes”即进入开 PR 流程。
目标分支写在 `SCAFFOLD_CONFIG.branch`（当前 `main`，即仓库默认分支），
改默认分支时同步改这里。URL 长度按 7000 字符设限：超长内容改走
“下载 + 手动上传”分支，页面明示，不静默失败。

`ott-repo.json` 是构建产物，投稿人不碰：PR 描述模板（页面生成、可复制）
里写明了维护者步骤（`source_order` 登记 + `build` + 发布时重签），
与 `docs/adding-a-source.md` 的“签名失效是预期的”口径一致。

### 6. 零服务器结构可测，不只靠承诺

页面零外部资源：无 CDN、无字体、无埋点、无自有后端；唯一 `fetch` 是
浏览器直接请求用户填的 API（测试抓取），目标 API 不允许跨域时页面明说
原因，不影响生成包。`test_scaffold.py` 对 `index.html` /
`scaffold.js` 做结构断言（无外部 `src`/`href`、JS 内无 `fetch`、
全仓仅一处 `https://` 即 PR 链接基址），口径漂移即测试失败。

## 未决 / 后续

- D5-part2 收口演练：按页操作交一份真实合规 PR 的全流程演练
  （用公开 API 做真实例子，演练包不入库或以演练源入库，待定），
  并把演练结论钉成测试断言。
- GitHub Pages 需在仓库设置里把源选为 `docs/` 文件夹，地址为
  `https://whynusn.github.io/ott-source-hub/scaffold/`；本轮只交付页面文件，
  不代开 Pages（需仓库设置权限，留给维护者一步操作）。
- 测试抓取依赖目标 API 的 CORS 策略：不允许跨域的接口只能生成包、不能页内预览，
  页面已明示；后续可考虑在 README 里列一批已知可跨域的示例 API。

## 验证

- `tools/test_scaffold.py`：34 passed。覆盖：生成包与 `new-source` 骨架同形；
  生成包在临时仓走完 `validate` → `build` → `build --check` 全链路
  （manifest 含新源 `rule_id`）；JSON 路径提取与 Python 引擎 13 例同值
  （含 `[*]` 取首个非空、`$[n]` 后缀丢弃口径）；表单校验 10 组反例；
  ToS 灰名单（`forbidden` → `default_enabled: false`）；PR 链接解码后与
  原文一致、超长判长；页面零外部资源结构检查；生成确定性。
- 页面接线检查：内联脚本引用的 18 个元素 id 在 `index.html` 中全部存在，
  调用的 5 个 scaffold 导出函数齐全。
- 引擎口径实测：用 typetype 侧 `ott_sdk/rule.py` 直接验证
  `$[1].content` → `"B"`、`$[1][0]` → `"3"`，与 JS 镜像一致。
