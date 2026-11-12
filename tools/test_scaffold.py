"""L2 脚手架页（D5-part1）门禁。

scaffold.js 是浏览器与 node 共用的纯逻辑：本文件用 node 跑它，
断言生成包与 `hub.py new-source` 骨架同形、生成包过 `hub.py validate` /
`build` / `build --check` 全链路、JSON 路径提取与 Python 引擎逐例同值、
表单校验正反例、PR 链接可逆、页面零外部资源。

运行：``python -m pytest tools/test_scaffold.py``（借用 typetype 的 .venv，
与本仓其他 tools 测试一致）。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

import pytest

import hub

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
SCAFFOLD_JS = ROOT / "docs" / "scaffold" / "scaffold.js"
INDEX_HTML = ROOT / "docs" / "scaffold" / "index.html"

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node 不可用")

HITOKOTO_FORM = {
    "id": "my-quotes",
    "label": "我的名言源",
    "tags": "quote, chinese",
    "contributor": "tester",
    "apiUrl": "https://api.example.com/quotes/random",
    "titlePath": "$.author",
    "contentPath": "$.text",
    "truncate": True,
    "tosStatus": "allowed",
    "tosNote": "上游文档说明接口可自由调用。",
}

_NODE_DRIVER = """
const s = require(%s);
const input = JSON.parse(require('fs').readFileSync(0, 'utf-8'));
const out = s[input.fn].apply(null, input.args);
process.stdout.write(JSON.stringify(out === undefined ? null : out));
"""


def node_call(fn: str, *args):
    """调 scaffold.js 的纯函数，返回 JSON 解码后的结果。"""
    script = _NODE_DRIVER % json.dumps(str(SCAFFOLD_JS))
    payload = json.dumps({"fn": fn, "args": list(args)}, ensure_ascii=False)
    proc = subprocess.run(
        [NODE, "-e", script],
        input=payload.encode("utf-8"),
        capture_output=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"node 调用失败：{proc.stderr.decode()}"
    return json.loads(proc.stdout.decode("utf-8"))


def _copy_repo(tmp_path: Path) -> Path:
    dest = tmp_path / "hub"
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    return dest


@needs_node
def test_generated_package_matches_new_source_skeleton(tmp_path):
    """生成包与 hub.py new-source 的 rule 骨架同形（字段与顺序一致）。"""
    ref_root = tmp_path / "ref"
    (ref_root / "adapters").mkdir(parents=True)
    assert hub.cmd_new_source(ref_root, "my-quotes", "rule") == 0
    ref_adapter = json.loads((ref_root / "adapters" / "my-quotes" / "adapter.json").read_text())
    ref_rule = json.loads((ref_root / "adapters" / "my-quotes" / "code" / "rule.json").read_text())

    files = node_call("buildAdapterPackage", HITOKOTO_FORM)
    adapter = json.loads(files["adapters/my-quotes/adapter.json"])
    rule = json.loads(files["adapters/my-quotes/code/rule.json"])

    assert list(adapter) == list(ref_adapter)  # id/type/label/rule/tags/default_enabled/rights
    assert adapter["type"] == "rule" and adapter["rule"] == "code/rule.json"
    # D6：脚手架生成的包默认带源级 rights（license unknown、status active、
    # provenance 为 API 主机），与 new-source 骨架同形
    assert adapter["rights"] == {
        "license": "unknown",
        "provenance": "api.example.com（公开 JSON API；内容版权归原作者）",
        "status": "active",
    }
    assert list(rule) == list(ref_rule)  # kind/request/extract/transform/permissions/rights
    assert rule["kind"] == "json-api"
    assert rule["request"]["method"] == "GET"
    assert rule["permissions"]["network"] == ["api.example.com"]
    assert rule["rights"] == {"min_api_level": 1}
    # JSON 输出与 hub.py dump_json 同口径：2 格缩进、末尾换行、中文不转义
    assert files["adapters/my-quotes/adapter.json"].endswith("\n")
    assert "我的名言源" in files["adapters/my-quotes/adapter.json"]
    readme = files["adapters/my-quotes/README.md"]
    assert "my-quotes — 我的名言源" in readme
    assert "https://api.example.com/quotes/random" in readme
    assert "`title` ← `$.author`" in readme and "`content` ← `$.text`" in readme
    assert "上游 ToS 状态：允许" in readme
    assert "贡献者：tester" in readme


@needs_node
def test_generated_package_passes_full_hub_gate(tmp_path):
    """脚手架生成的包在临时仓里走完真实 CI 链：validate → build → build --check。"""
    repo = _copy_repo(tmp_path)
    files = node_call("buildAdapterPackage", HITOKOTO_FORM)
    for rel, content in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    cfg_path = repo / "hub.config.json"
    cfg = json.loads(cfg_path.read_text())
    cfg["source_order"].append("my-quotes")
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")

    def run_hub(*args):
        proc = subprocess.run(
            [sys.executable, str(TOOLS / "hub.py"), "--root", str(repo), *args],
            capture_output=True, text=True, timeout=120,
        )
        return proc

    assert run_hub("validate").returncode == 0
    built = run_hub("build")
    assert built.returncode == 0, built.stderr
    manifest = json.loads((repo / "ott-repo.json").read_text())
    assert any(s.get("rule_id") == "my-quotes" for s in manifest["sources"])
    assert run_hub("build", "--check").returncode == 0
    assert run_hub("fixtures").returncode == 0


@needs_node
@pytest.mark.parametrize(
    "data,path,expected",
    [
        ({"hitokoto": "春眠不觉晓", "from": "孟浩然"}, "$.from", "孟浩然"),
        ({"hitokoto": "春眠不觉晓", "from": "孟浩然"}, "$.hitokoto", "春眠不觉晓"),
        ([{"title": "A", "content": "a1"}, {"title": "B", "content": "b1"}], "$[0].title", "A"),
        # 引擎口径：$[n] 后缀被静默丢弃，只取第 n 个元素整体再 stringify（取 title）
        ([{"title": "A", "content": "a1"}, {"title": "B", "content": "b1"}], "$[1].content", "B"),
        ([{"title": "A", "content": "a1"}, {"title": "B", "content": "b1"}], "$[1]", "B"),
        ([[1, 2], [3, 4]], "$[1][0]", "3"),
        ([{"title": "A", "content": "a1"}], "$", "A"),  # $ = 整体 stringify：取首个非空元素
        ({"a": {"b": "deep"}}, "$.a.b", "deep"),
        ({"items": [{"title": "", "text": "x"}, {"title": "T2", "text": "y"}]},
         "$.items[*].title", "T2"),  # [*] 取第一个非空
        ({"items": [{"title": "", "text": "x"}]}, "$.items[*].text", "x"),
        ({"items": [{"title": "T"}]}, "$.items[0]", ""),  # 引擎口径：key[n] 段查不到键
        ({"a": 1}, "$.nope", ""),
        ({"count": 42}, "$.count", "42"),
        ({"ok": True}, "$.ok", "True"),  # 与 Python str(True) 同口径
        ({"hitokoto": "x"}, "$.hitokoto", "x"),
    ],
)
def test_extract_json_path_matches_python_engine(data, path, expected):
    """JS 提取与 Python 引擎逐例同值（含 [*] 取首个非空、key[n] 口径）。"""
    assert node_call("extractJsonPath", data, path) == expected


@needs_node
def test_classify_extract_spec_matches_python_dispatch():
    cases = {
        "$.a": "json",
        "$[0]": "json",
        "$": "stringify",
        "": "stringify",
        "/foo/": "regex",
        "a?P<x>b": "regex",
        ".cls": "css",
    }
    for spec, expected in cases.items():
        assert node_call("classifyExtractSpec", spec) == expected, spec


@needs_node
@pytest.mark.parametrize(
    "patch,error_substr",
    [
        ({"id": "My_Source"}, "源 id"),
        ({"id": ""}, "源 id"),
        ({"id": "a--b"}, "源 id"),
        ({"label": ""}, "label"),
        ({"apiUrl": "not a url"}, "API 地址"),
        ({"apiUrl": "ftp://example.com/x"}, "API 地址"),
        ({"titlePath": "/foo/"}, "不是 JSON 路径"),
        ({"contentPath": "$.items[0]"}, "[*]"),
        ({"contentPath": "$[0].title"}, "静默丢弃"),
        ({"titlePath": "$.a..b"}, "空段"),
        ({"tosStatus": ""}, "ToS"),
    ],
)
def test_validate_form_rejects(patch, error_substr):
    form = dict(HITOKOTO_FORM)
    form.update(patch)
    result = node_call("validateForm", form)
    assert any(error_substr in e for e in result["errors"]), result


@needs_node
def test_validate_form_warnings_and_tos_grey_list():
    form = dict(HITOKOTO_FORM, apiUrl="http://api.example.com/q", tosStatus="forbidden", tags="")
    result = node_call("validateForm", form)
    assert result["errors"] == []
    assert any("http" in w for w in result["warnings"])
    assert any("灰名单" in w for w in result["warnings"])
    assert any("标签" in w for w in result["warnings"])
    files = node_call("buildAdapterPackage", form)
    adapter = json.loads(files["adapters/my-quotes/adapter.json"])
    assert adapter["default_enabled"] is False  # 未知 / 禁止不上默认启用
    assert "上游 ToS 状态：明确禁止" in files["adapters/my-quotes/README.md"]

    allowed = node_call("buildAdapterPackage", HITOKOTO_FORM)
    assert json.loads(allowed["adapters/my-quotes/adapter.json"])["default_enabled"] is True


@needs_node
def test_pr_url_round_trips_and_length_guard():
    files = node_call("buildAdapterPackage", HITOKOTO_FORM)
    for rel, content in files.items():
        pr = node_call("buildPrUrl", rel, content)
        assert pr["tooLong"] is False
        parsed = urllib.parse.urlparse(pr["url"])
        assert parsed.scheme == "https" and parsed.netloc == "github.com"
        assert parsed.path == "/whynusn/ott-source-hub/new/main"
        query = urllib.parse.parse_qs(parsed.query)
        assert query["filename"] == [rel]
        assert query["value"] == [content]  # 解码后与原文一致
    big = node_call("buildPrUrl", "adapters/x/README.md", "x" * 9000)
    assert big["tooLong"] is True


@needs_node
def test_pr_body_contains_maintainer_steps():
    body = node_call("buildPrBody", HITOKOTO_FORM)
    assert "my-quotes" in body
    assert "source_order" in body
    assert "validate" in body and "build --check" in body
    assert "sign" in body


def test_page_has_no_external_resources():
    """零服务器结构检查：页面不引用任何外部资源；唯一外链目标是 PR 链接。"""
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert 'src="scaffold.js"' in html  # 相对引用
    assert '<script src="http' not in html
    assert 'href="http' not in html
    assert "<link" not in html
    assert "fetch(url" in html  # 唯一 fetch：用户填的 API 地址
    assert "https://github.com" not in html  # PR 链接由 scaffold.js 生成，不在页面写死

    js = SCAFFOLD_JS.read_text(encoding="utf-8")
    assert "fetch(" not in js
    assert "XMLHttpRequest" not in js
    assert js.count("https://") == 1  # 仅 buildPrUrl 里的 github.com 基址
    assert "https://github.com/" in js


@needs_node
def test_scaffold_js_is_deterministic_json():
    """生成包两次输出完全一致（投稿人复核 / CI 复现的基础）。"""
    files_a = node_call("buildAdapterPackage", HITOKOTO_FORM)
    files_b = node_call("buildAdapterPackage", HITOKOTO_FORM)
    assert files_a == files_b


# ---------------------------------------------------------------------------
# D5-part2 收口演练：脚手架页真实投稿复现（ADR-007）
#
# 2026-11-12 演练：以“不懂 git 的投稿人”视角，用脚手架页给 JokeAPI
# （公开 JSON API，无凭据、无 token）填表，实测响应预览、生成包、走
# 一键开 PR 链接；维护者按 PR 描述登记 source_order、跑全门禁后入库。
# 以下断言把演练结果钉死：表单、实测样本、生成包与入库文件逐字节一致，
# 入库状态过全门禁；任一环节退化即失败。
# ---------------------------------------------------------------------------

JOKEAPI_FORM = {
    "id": "jokeapi",
    "label": "英文笑话",
    "tags": "joke, english",
    "contributor": "D5-part2 演练",
    "apiUrl": "https://v2.jokeapi.dev/joke/Programming,Misc,Pun?type=single&safe-mode",
    "titlePath": "$.category",
    "contentPath": "$.joke",
    "truncate": True,
    "tosStatus": "allowed",
    "tosNote": "JokeAPI 官方文档说明：无需 API token、注册或付费即可使用（https://sv443.net/jokeapi/v2/）。",
}

# 2026-11-12T19:48Z 对上游的实测响应原文（演练时 curl 抓取）。
JOKEAPI_LIVE_SAMPLE = {
    "error": False,
    "category": "Pun",
    "type": "single",
    "joke": 'A horse walks into a bar.\n"Hey", the Bartender says.\n"Sure", the horse replies.',
    "flags": {
        "nsfw": False,
        "religious": False,
        "political": False,
        "racist": False,
        "sexist": False,
        "explicit": False,
    },
    "id": 73,
    "safe": True,
    "lang": "en",
}

JOKEAPI_FILES = [
    "adapters/jokeapi/adapter.json",
    "adapters/jokeapi/code/rule.json",
    "adapters/jokeapi/README.md",
]


@needs_node
def test_rehearsal_form_validates_clean():
    """演练表单零错误、零警告（上游 ToS 允许、https、路径受引擎支持）。"""
    result = node_call("validateForm", JOKEAPI_FORM)
    assert result == {"errors": [], "warnings": []}


@needs_node
def test_rehearsal_live_sample_extracts():
    """页面“测试抓取”预览：实测响应上标题与正文均取到非空值。"""
    preview = node_call("previewExtraction", JOKEAPI_LIVE_SAMPLE, JOKEAPI_FORM)
    assert preview["title"] == "Pun"
    assert "horse walks into a bar" in preview["content"]


@needs_node
def test_rehearsal_package_matches_shipped_adapter():
    """入库的三个文件与脚手架页生成结果逐字节一致（未经手工改动）。"""
    files = node_call("buildAdapterPackage", JOKEAPI_FORM)
    assert sorted(files) == sorted(JOKEAPI_FILES)
    for rel in JOKEAPI_FILES:
        shipped = (ROOT / rel).read_text(encoding="utf-8")
        assert files[rel] == shipped, rel


def test_rehearsal_source_registered():
    """演练源已按 PR 描述登记进 source_order（维护者步骤已执行）。"""
    cfg = json.loads((ROOT / "hub.config.json").read_text())
    assert "jokeapi" in cfg["source_order"]


@needs_node
def test_rehearsal_shipped_adapter_passes_full_hub_gate(tmp_path):
    """入库状态在临时仓里走完真实 CI 链：validate → build → build --check → fixtures。"""
    repo = _copy_repo(tmp_path)

    def run_hub(*args):
        proc = subprocess.run(
            [sys.executable, str(TOOLS / "hub.py"), "--root", str(repo), *args],
            capture_output=True, text=True, timeout=120,
        )
        return proc

    assert run_hub("validate").returncode == 0
    built = run_hub("build")
    assert built.returncode == 0, built.stderr
    manifest = json.loads((repo / "ott-repo.json").read_text())
    assert any(s.get("rule_id") == "jokeapi" for s in manifest["sources"])
    assert run_hub("build", "--check").returncode == 0
    assert run_hub("fixtures").returncode == 0


@needs_node
def test_rehearsal_pr_urls_round_trip():
    """入库三文件的 .../new 一键开 PR 链接均在长度限制内且可逆解码。"""
    files = node_call("buildAdapterPackage", JOKEAPI_FORM)
    for rel in JOKEAPI_FILES:
        pr = node_call("buildPrUrl", rel, files[rel])
        assert pr["tooLong"] is False
        parsed = urllib.parse.urlparse(pr["url"])
        query = urllib.parse.parse_qs(parsed.query)
        assert query["filename"] == [rel]
        assert query["value"] == [files[rel]]


@needs_node
def test_rehearsal_probes_catch_mistakes():
    """反向探针：投稿人常犯的两个错误在提交前就被页面拦下。
    (1) 引擎不支持的 $.items[0] 写法被 validateForm 拒绝；
    (2) 错取 twopart 专属字段 $.setup 时，实测预览正文为空，投稿人当场可见。"""
    bad_path = dict(JOKEAPI_FORM, contentPath="$.items[0]")
    result = node_call("validateForm", bad_path)
    assert any("[*]" in e for e in result["errors"])

    wrong_field = dict(JOKEAPI_FORM, contentPath="$.setup")
    preview = node_call("previewExtraction", JOKEAPI_LIVE_SAMPLE, wrong_field)
    assert preview["title"] == "Pun" and preview["content"] == ""
