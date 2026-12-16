"""ADR-013 门禁：CI workflow 完整性——工具链不许静默漂移。

锁四件事：actions 钉 40 位 commit SHA + semver 注释（清单漂移
必须同步改 EXPECTED_USES，逼升级留痕）；runner 钉版无 latest；
checkout 关 persist-credentials（GITHUB_TOKEN 不落盘）；pip
安装钉版。零依赖 unittest，hub-checks job 直接跑（本仓 CI 不
装 pytest）；pytest 也能收集。

运行：``python -m unittest discover -s tools -p 'test_ci_workflow.py'``
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CI = ROOT / ".github" / "workflows" / "ci.yml"
DEPENDABOT = ROOT / ".github" / "dependabot.yml"

EXPECTED_USES = {
    "actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0",
    "actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # v5.6.0",
}


class CiWorkflowIntegrityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = CI.read_text(encoding="utf-8")

    def test_actions_pinned_to_sha_with_semver_comment(self) -> None:
        uses = re.findall(r"uses:\s*(\S+.*)", self.text)
        self.assertEqual(len(uses), 4)  # 两 job 各 checkout + setup-python
        self.assertEqual(set(uses), EXPECTED_USES)
        for use in uses:
            self.assertRegex(use, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$")

    def test_runner_pinned_no_latest(self) -> None:
        self.assertEqual(self.text.count("runs-on: ubuntu-24.04"), 2)
        self.assertNotIn("-latest", self.text)
        self.assertNotIn('"latest"', self.text)

    def test_checkout_does_not_persist_credentials(self) -> None:
        self.assertEqual(self.text.count("persist-credentials: false"), 2)

    def test_pip_install_pinned(self) -> None:
        self.assertIn("pip install jsonschema==4.26.0", self.text)
        self.assertNotRegex(self.text, r"pip install jsonschema\s*$")

    def test_dependabot_only_github_actions_weekly(self) -> None:
        text = DEPENDABOT.read_text(encoding="utf-8")
        self.assertIn('package-ecosystem: "github-actions"', text)
        self.assertIn('interval: "weekly"', text)
        self.assertIn("open-pull-requests-limit: 5", text)
        self.assertEqual(text.count("package-ecosystem:"), 1)


if __name__ == "__main__":
    unittest.main()
