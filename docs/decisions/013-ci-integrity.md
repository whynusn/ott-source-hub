# ADR-013: CI 完整性——actions/runner/pip 钉版 + 凭据不落盘

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：`.github/workflows/ci.yml`
> + 新增 `.github/dependabot.yml` + `tools/test_ci_workflow.py`。
> 起因：typetype ADR-732 把「texts / hub 两仓 workflow 未盘点」
> 记为已知残留；ADR-012 只修了 schema 引用一处，本 ADR 收口
> 其余同类问题（texts 侧同日 ADR-001）。

## 背景

探针实测（改前）：

- 4 处 `uses:` 全是浮动大版本 tag（checkout@v4 ×2、
  setup-python@v5 ×2），两 job runner 都是
  `ubuntu-latest`：CI 跑的第三方代码与 OS/工具链随上游
  静默漂移，与本地基线脱钩。
- checkout 未关 `persist-credentials`，GITHUB_TOKEN 默认
  写进 `.git/config`；schema job 随后 `pip install` 拉
  第三方包，包的安装脚本能读到该 token。
- `pip install jsonschema` 未钉版：校验口径随上游漂移，
  本地验证过的版本与 CI 实际跑的不是同一份。

## 决策

- actions 钉 commit SHA + semver 注释：checkout
  `11d5960…`（v4.4.0）、setup-python `a26af69…`
  （v5.6.0），与 typetype ADR-732 同钉（同一浮动 tag
  当时指向的 commit，行为零变化）。
- runner 钉 `ubuntu-24.04`（latest 当时指向）。
- 两处 checkout 关 `persist-credentials`；本仓 CI 无任何
  联网 git 操作，无影响。
- `pip install jsonschema==4.26.0`（本地 venv 实测版本，
  manifest 对钉住 schema 验证通过的同一版）。
- 新增 `.github/dependabot.yml`：只开 `github-actions`、
  每周、上限 5 PR，升级走显式 PR。
- 守卫 `tools/test_ci_workflow.py`（零依赖 unittest，
  hub-checks job 新增一步直接跑；本仓 CI 不装 pytest）
  锁死 uses 清单与 SHA 形状、runner 钉版、无 latest、
  persist-credentials 关闭、pip 钉版、Dependabot 形状。
  清单漂移必须同步改守卫，逼升级留痕。

## 不做

- 不动 verify 无签名失败（既有治理例外：私钥不在本机，
  等用户签名或拍板，不伪造签名、不改警告放行）。
- 不顺带升级 action 大版本；manifest 与注册表产物一字未动；
  无界面变化。

## 验证

- hub 四命令 validate / build --check / verify / fixtures
  与守卫 unittest 本地实跑（verify 维持无签名既有失败，
  其余全过；数字见提交信息）。
