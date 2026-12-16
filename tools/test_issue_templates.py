"""ADR-009 门禁：L0 Issue 模板（GitHub issue forms）结构校验。

覆盖：三份表单 + config.yml 均可解析；每份表单有 name/description 与非空
body；body 每一项的 type 在 GitHub issue forms 白名单内，输入类字段有 id
与 label；每份表单的关键字段标了必填；三份表单均未写 labels（label 由
维护者 triage 时手工打，避免引用不存在的 label 静默失效）；config 禁用
了空白 Issue。

运行：``PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 <typetype 的 .venv>/bin/python
-m pytest tools/test_issue_templates.py``（与本仓其他 tools 测试一致）。
"""

from __future__ import annotations

from pathlib import Path

import yaml

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
TEMPLATES = ROOT / ".github" / "ISSUE_TEMPLATE"

FORM_TYPES = {"markdown", "input", "textarea", "dropdown", "checkboxes"}

# 每份表单必须标必填的关键字段 id。
REQUIRED_FIELDS = {
    "text-request": {"title", "author", "source", "license"},
    "source-request": {"name", "url", "content", "tos"},
    "report": {"target-type", "target", "evidence", "action"},
}


def _load(name: str) -> dict:
    path = TEMPLATES / f"{name}.yml"
    assert path.exists(), f"缺少模板 {path}"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{name}.yml 顶层必须是 mapping"
    return data


def test_template_set_is_exact():
    names = sorted(p.name for p in TEMPLATES.iterdir())
    assert names == [
        "config.yml",
        "report.yml",
        "source-request.yml",
        "text-request.yml",
    ]


def test_config_disables_blank_issues():
    data = yaml.safe_load((TEMPLATES / "config.yml").read_text(encoding="utf-8"))
    assert data["blank_issues_enabled"] is False
    assert len(data["contact_links"]) == 2
    for link in data["contact_links"]:
        assert link["url"].startswith("https://github.com/whynusn/ott-source-hub/")


def test_forms_have_name_description_and_body():
    for name in REQUIRED_FIELDS:
        data = _load(name)
        assert data["name"].strip(), f"{name} 缺少 name"
        assert data["description"].strip(), f"{name} 缺少 description"
        assert data.get("title", "").startswith("["), f"{name} 标题应带 [前缀] "
        body = data["body"]
        assert isinstance(body, list) and body, f"{name} 的 body 须为非空列表"


def test_forms_body_items_are_well_formed():
    for name in REQUIRED_FIELDS:
        data = _load(name)
        seen_ids = set()
        for item in data["body"]:
            assert isinstance(item, dict), f"{name} 的 body 项必须是 mapping"
            assert item["type"] in FORM_TYPES, f"{name} 有未知 type {item['type']!r}"
            if item["type"] == "markdown":
                assert item["attributes"]["value"].strip()
                continue
            item_id = item["id"]
            assert item_id not in seen_ids, f"{name} 的 id {item_id!r} 重复"
            seen_ids.add(item_id)
            assert item["attributes"]["label"].strip(), f"{name} 的 {item_id} 缺少 label"
            if item["type"] == "dropdown":
                assert len(item["attributes"]["options"]) >= 2, f"{name} 的 {item_id} 选项太少"
            if item["type"] == "checkboxes":
                assert item["attributes"]["options"], f"{name} 的 {item_id} 缺少选项"


def test_forms_required_fields_are_marked():
    for name, required_ids in REQUIRED_FIELDS.items():
        data = _load(name)
        by_id = {i.get("id"): i for i in data["body"] if isinstance(i, dict)}
        for field_id in required_ids:
            item = by_id[field_id]
            assert item.get("validations", {}).get("required") is True, (
                f"{name} 的 {field_id} 应标必填"
            )


def test_forms_do_not_reference_labels():
    # labels 须在仓库里存在才能被应用；模板里不写 labels，triage 由维护者手工打。
    for name in REQUIRED_FIELDS:
        data = _load(name)
        assert "labels" not in data, f"{name} 不应写 labels"
        assert "assignees" not in data, f"{name} 不应写 assignees"


def test_report_template_covers_unmaintained():
    data = _load("report")
    by_id = {i.get("id"): i for i in data["body"] if isinstance(i, dict)}
    options = by_id["action"]["attributes"]["options"]
    assert any("unmaintained" in o for o in options)
