# 社区文本库（L1 文本投稿）

> 只会打字就能贡献：一份纯文本 + 文件头声明，PR 到这里，CI 通过即发布。
> 全程不用写代码、不用装任何工具——在 GitHub 网页上点“Add file”就能投。

## 投一份文本（三步）

1. 在本目录新建 `<id>.txt`（`id` 用小写英文 / 数字 / 下划线，如 `jingyesi.txt`），
   按下面格式写文件头 + 正文；
2. 开 PR（GitHub 网页端直接新建文件就会引导开 PR）；
3. 等 CI：`texts` 检查通过即合入，合入后由 `hub.py build` 生成静态 profile，
   下次发布即进客户端的“社区文本库”源。

## 文件头（front-matter）规范

文件必须以 `---` 包裹的文件头开头，之后是正文。字段为 `key: value` 单行形式：

```text
---
title: 静夜思
author: 李白
source: 《李白集》；作者逝世逾 1200 年，公有领域
license: public-domain
language: zh
tags: 唐诗, 古典, 短诗
---
床前明月光，疑是地上霜。
举头望明月，低头思故乡。
```

| 字段 | 必填 | 规则 |
|:---|:---:|:---|
| `title` | ✅ | 标题，≤ 100 字 |
| `author` | ✅ | 作者，≤ 50 字 |
| `source` | ✅ | 出处说明，≤ 200 字；须能佐证许可（如“作者逝世逾百年”） |
| `license` | ✅ | 见下表许可白名单 |
| `language` | | 默认 `zh`；如 `en` |
| `tags` | | 逗号分隔，≤ 10 个，每个 ≤ 20 字 |

文件本身：UTF-8 编码、无 BOM；`id`（文件名去掉 `.txt`）须匹配
`[a-z0-9][a-z0-9_]*`，且与 `entry_id` / Static Profile 的要求一致；
正文 10–20000 字（首尾空白行不计）。

## 许可白名单（缺一不可，CI 强制）

只收以下五类，`license` 字段写规范值（大小写不敏感，`CC-BY-4.0` 会归一为 `CC-BY`）：

| 值 | 含义 |
|:---|:---|
| `CC0` | CC0 公共领域贡献宣告 |
| `public-domain` | 公有领域（作者逝世逾百年、或版权已过期） |
| `CC-BY` | 知识共享署名许可 |
| `CC-BY-SA` | 知识共享署名—相同方式共享许可 |
| `original` | 作者原创声明（投稿人声明自己就是作者） |

`front-matter` 缺 `license` / `source` 的，一律拒绝入库。
`original` 是投稿人的声明：CI 无法核实作者身份，只记录声明本身；
冒名投稿由举报通道（Issue 模板）+ 下架流程处理。

## 不收什么（拒绝清单）

`deny-list.txt`（D6 扩展版，共 20 条）：歌词/歌谱、连载小说/网络小说、
教材/教辅、考试真题/模拟题、未授权转载的现代作品（转载自/转载于、盗版/盗载、
版权所有/未经许可/未经授权）。
命中投稿的 `source` 或 `title` 即拒绝。清单本身公开维护，调整走 PR。

## 查重

同一正文（去空白归一化后的 sha256）只能入库一次；同一 `title` + `author`
也只收一份——重名不同篇的请在标题后加 `（其一）` / `（其二）` 区分。

## 合规扫描

`compliance-words.txt`（D6 扩展版，共 27 条：赌博/毒品/性侵害与人口贩卖/
暴力与公共安全/非法组织类）：命中正文即 CI 失败，进人工复核。
口径是“宁可误拦，不放行”：误拦时投稿人在 PR 中说明，维护者调整词表或放行。

## 发布形态：Static Profile（构建产物，勿手改）

`hub.py build` 从本目录的 `.txt` 生成客户端直接消费的静态文件：

```text
texts/
├── entries.json                  ← 条目摘要列表（entry_id / title / char_count / revision）
├── entries/<id>.json             ← 条目详情（inline 含 content；segmented 含分段信息 + content_hash）
├── segments/<revision>/<n>.txt   ← 长文分段（每段 1000 字，revision 是正文 sha256 前缀）
├── sources.json                  ← 源描述（rights_summary 指向各篇 front-matter license）
└── ott.json                      ← profile 能力声明（static / inline + segmented）
```

- 短文（≤ 1000 字）走 `inline`：详情里直接含全文；
  长文走 `segmented`：详情只含分段信息，客户端按需拉 `segments/<revision>/<n>.txt`。
- `revision` 由正文内容哈希派生：正文一改 revision 即变，旧分段随构建清理，
  客户端不会把旧分段拼到新正文上。
- `entries.json` / `entries/*.json` / `segments/*` / `sources.json` / `ott.json`
  全部是构建产物：`build --check` 校验它们与 `.txt` 一致，过期即失败；
  手改会被下次构建覆盖。
- 客户端入口：hub manifest 里的 `texts-library`（`ott-instance` 源，
  三通道端点 Pages / jsDelivr / raw，见 `adapters/texts-library/`），
  订阅后在开源文库里按 `texts.ott-source-hub` authority 聚合展示。

## 本地自检

```bash
python tools/hub.py texts      # 只跑 L1 检查（格式 / 许可 / 查重 / 合规）
python tools/hub.py build      # 检查通过后生成 ott-repo.json + texts/ 静态 profile
python tools/hub.py build --check   # 确认产物与源文件一致
```

完整门禁见仓库根目录 `README.md` 的 CI 一节。
