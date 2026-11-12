/**
 * L2 脚手架页纯逻辑（D5-part1）。
 *
 * 本文件不含 DOM、不含网络：浏览器与 node 共用同一份逻辑。
 * 浏览器里由 index.html 以 <script src="scaffold.js"> 引入，
 * node 里以 require() 引入（tools/test_scaffold.py 用它做门禁）。
 *
 * 与仓库内既有实现保持同构，改动任一处即改语义：
 * - adapter.json / rule.json 的形状与 `tools/hub.py new-source --type rule`
 *   的骨架一致（字段顺序、缩进 2 格、ensure_ascii=False、末尾换行，
 *   与 hub.py dump_json 同口径）。
 * - extractJsonPath 是 typetype 侧 ott_sdk/rule.py extract_json_path
 *   的逐行镜像（含 `items[0]` 段查不到键返回 "" 的口径，见 isSupportedJsonPath）。
 * - classifyExtractSpec 是 ott_sdk/extract.py classify_extract_spec 的镜像。
 * - validateForm 的包形状校验与 tools/hub.py cmd_validate 的 rule 分支同口径
 *  （id == 目录名、label 非空、rule.json 含 request）。
 */

"use strict";

const SCAFFOLD_CONFIG = {
  owner: "whynusn",
  repo: "ott-source-hub",
  // PR 开向的目标分支 = 仓库默认分支。改默认分支时同步改这里。
  branch: "main",
  // GitHub 新文件页的 URL 长度上限经验值：超出则改走“下载 + 手动粘贴”。
  prUrlLengthLimit: 7000,
};

/** 上游 ToS 状态：设计文档 §5.1——未知 / 禁止的上游不进默认启用、进灰名单。 */
const TOS_OPTIONS = {
  allowed: {
    label: "允许",
    defaultEnabled: true,
    readmeLine: "上游 ToS 状态：允许（投稿人确认上游条款允许此类使用）。",
  },
  unknown: {
    label: "未知",
    defaultEnabled: false,
    readmeLine:
      "上游 ToS 状态：未知（未确认上游条款是否允许；灰名单，未默认启用，需维护者复核）。",
  },
  forbidden: {
    label: "明确禁止",
    defaultEnabled: false,
    readmeLine:
      "上游 ToS 状态：明确禁止（上游条款禁止此类使用；灰名单，未默认启用，仅作记录，维护者复核后决定是否收录）。",
  },
};

/** 生成文件在包内的相对路径（与 new-source 的 rule 包结构一致）。 */
function packagePaths(sourceId) {
  return {
    adapter: "adapters/" + sourceId + "/adapter.json",
    rule: "adapters/" + sourceId + "/code/rule.json",
    readme: "adapters/" + sourceId + "/README.md",
  };
}

function deriveHost(apiUrl) {
  try {
    return new URL(apiUrl).hostname;
  } catch (e) {
    return "";
  }
}

/** 与 hub.py dump_json 同口径：2 格缩进、不转义非 ASCII、末尾换行。 */
function dumpJson(obj) {
  return JSON.stringify(obj, null, 2) + "\n";
}

// ---------------------------------------------------------------------------
// extract：ott_sdk/extract.py classify_extract_spec 的镜像
// ---------------------------------------------------------------------------

function classifyExtractSpec(spec) {
  if (!spec) {
    return "stringify";
  }
  const stripped = spec.trim();
  if (stripped.startsWith("$.") || stripped.startsWith("$[")) {
    return "json";
  }
  if (stripped === "$") {
    return "stringify";
  }
  if (stripped.startsWith("/") && stripped.endsWith("/")) {
    return "regex";
  }
  if (stripped.includes("?P<")) {
    return "regex";
  }
  return "css";
}

// ---------------------------------------------------------------------------
// extract_json_path：ott_sdk/rule.py 的逐行镜像
// ---------------------------------------------------------------------------

function pyStringify(value) {
  if (value === null || value === undefined) {
    return "";
  }
  if (typeof value === "string") {
    return value;
  }
  if (typeof value === "boolean") {
    return value ? "True" : "False"; // 与 Python str(True) 同口径
  }
  if (typeof value === "number") {
    // JSON 解析后无法区分 1 与 1.0；整数按 Python str(int) 输出。
    return String(value);
  }
  if (Array.isArray(value)) {
    // 列表取第一个非空元素
    for (const item of value) {
      const s = pyStringify(item);
      if (s) {
        return s;
      }
    }
    return "";
  }
  if (typeof value === "object") {
    for (const k of ["title", "name", "text", "content", "value"]) {
      if (k in value) {
        return pyStringify(value[k]);
      }
    }
    return "";
  }
  return String(value);
}

function navigateIndexOnly(data, raw) {
  let current = data;
  let pos = 0;
  const s = raw;
  while (pos < s.length && s[pos] === "[") {
    const end = s.indexOf("]", pos);
    if (end === -1) {
      return null;
    }
    const inner = s.slice(pos + 1, end);
    if (current === null || current === undefined) {
      return null;
    }
    if (inner === "*") {
      if (!Array.isArray(current) || current.length === 0) {
        return null;
      }
      current = current[0];
    } else {
      const idx = Number(inner);
      if (
        !Number.isInteger(idx) ||
        !Array.isArray(current) ||
        idx < 0 ||
        idx >= current.length
      ) {
        return null;
      }
      current = current[idx];
    }
    pos = end + 1;
  }
  return current;
}

function navigateParts(data, parts, i) {
  let current = data;
  while (i < parts.length) {
    if (current === null || current === undefined) {
      return null;
    }
    const part = parts[i];
    if (part.includes("[*]")) {
      // items[*].title → 先取 items 列表，再对每个元素取剩余路径
      const bracketIdx = part.indexOf("[*]");
      const key = part.slice(0, bracketIdx);
      if (key) {
        if (typeof current === "object" && !Array.isArray(current)) {
          current = current[key];
        } else {
          return null;
        }
      }
      if (!Array.isArray(current)) {
        return null;
      }
      const remaining = [];
      const after = part.slice(bracketIdx + 4).replace(/^\./, "");
      if (after) {
        remaining.push(after);
      }
      remaining.push(...parts.slice(i + 1));
      if (remaining.length === 0) {
        return current.length ? current[0] : null;
      }
      for (const item of current) {
        const val = navigateParts(item, remaining, 0);
        if (val !== null && val !== undefined && pyStringify(val)) {
          return val;
        }
      }
      return null;
    }
    if (typeof current === "object" && !Array.isArray(current)) {
      current = current[part];
    } else if (Array.isArray(current)) {
      const idx = Number(part);
      if (!Number.isInteger(idx) || idx < 0 || idx >= current.length) {
        return null;
      }
      current = current[idx];
    } else {
      return null;
    }
    i += 1;
  }
  return current;
}

/**
 * 从 JSON 数据中按 $.a.b / $[0] / items[*].title 提取文本。
 * 与 ott_sdk/rule.py extract_json_path 同语义；注意引擎口径：
 * `$.items[0]` 这样的段会被当作字典键 "items[0]" 查，查不到返回 ""，
 * 所以 isSupportedJsonPath 会把它拦下来，提示改用 items[*]。
 */
function extractJsonPath(data, path) {
  if (!path || data === null || data === undefined) {
    return "";
  }
  let raw = path.trim();
  if (raw.startsWith("$.")) {
    raw = raw.slice(2);
  } else if (raw.startsWith("$[")) {
    raw = raw.slice(1); // 去掉 $，保留 [0]
  } else if (raw === "$") {
    raw = "";
  }
  if (!raw) {
    return pyStringify(data);
  }
  if (raw.startsWith("[")) {
    return pyStringify(navigateIndexOnly(data, raw));
  }
  const parts = raw.split(".");
  return pyStringify(navigateParts(data, parts, 0));
}

/**
 * 路径是否落在引擎支持的子集内。引擎本身对 `key[n]` 段静默返回 ""，
 * 脚手架页不替用户猜：直接报错，提示改用 `key[*]` 或 `$[n]`。
 */
function isSupportedJsonPath(path) {
  if (!path) {
    return { ok: false, reason: "路径为空" };
  }
  const raw0 = path.trim();
  if (raw0 === "$") {
    return { ok: true };
  }
  let raw = raw0;
  if (raw.startsWith("$.")) {
    raw = raw.slice(2);
  } else if (raw.startsWith("$[")) {
    raw = raw.slice(1);
  } else {
    return { ok: false, reason: "必须是 JSON 路径（以 $. 或 $[ 开头）" };
  }
  if (!raw) {
    return { ok: false, reason: "路径为空" };
  }
  if (raw.startsWith("[")) {
    // 纯索引路径：引擎只走索引链，`$[1].content` 这种写法里 `.content` 会被静默丢弃
    // （见 ott_sdk/rule.py extract_json_path：索引分支直接返回，不再继续导航）。
    if (/^(\[\d+\]|\[\*\])+$/.test(raw)) {
      return { ok: true };
    }
    return {
      ok: false,
      reason:
        "`" + raw0 + "` 在 `[n]` 后还跟了字段，引擎会静默丢弃后缀、只取第 n 个元素整体" +
        "；顶层列表请只填 `$[n]`（取整条），或把列表挂到键下再用 `$.items[*].字段`",
    };
  }
  const segments = raw.split(".");
  for (const seg of segments) {
    if (seg === "") {
      return { ok: false, reason: "路径含空段（连续的点或尾随的点）" };
    }
    if (/^\[\d+\]$/.test(seg) || seg === "[*]") {
      continue;
    }
    if (/^[A-Za-z0-9_-]+$/.test(seg)) {
      continue; // 纯键，或纯数字索引（列表取位）
    }
    if (/^[A-Za-z0-9_-]+\[\*\]$/.test(seg)) {
      continue; // key[*]
    }
    if (/^[A-Za-z0-9_-]+\[\d+\]$/.test(seg)) {
      return {
        ok: false,
        reason:
          "引擎不支持 `" +
          seg +
          "` 这种写法（会被当作键名查不到，返回空串）；请改用 `" +
          seg.replace(/\[\d+\]$/, "[*]") +
          "` 或在外层用 `$[n]`",
      };
    }
    return { ok: false, reason: "不支持的段 `" + seg + "`（只允许键名 / key[*] / [n] / 数字索引）" };
  }
  return { ok: true };
}

// ---------------------------------------------------------------------------
// 表单校验与包生成
// ---------------------------------------------------------------------------

function parseTags(raw) {
  if (!raw) {
    return [];
  }
  const seen = new Set();
  const out = [];
  for (const t of raw.split(/[,\s]+/)) {
    const tag = t.trim().toLowerCase();
    if (tag && !seen.has(tag)) {
      seen.add(tag);
      out.push(tag);
    }
  }
  return out;
}

/**
 * 校验表单。返回 { errors: [...], warnings: [...] }。
 * errors 为零才能生成包；warnings 不拦，但会写进 README / 页面提示。
 * 与 hub.py cmd_validate 的 rule 分支同口径，外加引擎路径子集检查。
 */
function validateForm(form) {
  const errors = [];
  const warnings = [];

  const id = (form.id || "").trim();
  if (!id) {
    errors.push("源 id 不能为空");
  } else if (!/^[a-z0-9]+(-[a-z0-9]+)*$/.test(id)) {
    errors.push(
      "源 id 只能用小写字母 / 数字 / 短横线（如 hitokoto、my-quotes），且须与目录名一致"
    );
  }

  if (!(form.label || "").trim()) {
    errors.push("源名称（label）不能为空");
  }

  const apiUrl = (form.apiUrl || "").trim();
  let host = "";
  try {
    const u = new URL(apiUrl);
    if (u.protocol !== "https:" && u.protocol !== "http:") {
      errors.push("API 地址必须是 http(s) 地址");
    } else {
      host = u.hostname;
    }
    if (u.protocol === "http:") {
      warnings.push("API 地址是 http 而非 https：内容可能被中间人篡改，建议优先用 https 接口");
    }
    if (!host) {
      errors.push("API 地址缺少主机名");
    }
  } catch (e) {
    errors.push("API 地址不是合法 URL");
  }

  for (const [name, spec] of [
    ["标题路径", form.titlePath],
    ["正文路径", form.contentPath],
  ]) {
    const s = (spec || "").trim();
    if (!s) {
      errors.push(name + "不能为空");
      continue;
    }
    if (classifyExtractSpec(s) !== "json") {
      errors.push(
        name + " `" + s + "` 不是 JSON 路径：脚手架页只支持 JSON API（以 $. 或 $[ 开头）"
      );
      continue;
    }
    const supported = isSupportedJsonPath(s);
    if (!supported.ok) {
      errors.push(name + "：" + supported.reason);
    }
  }
  if (
    (form.titlePath || "").trim() &&
    (form.titlePath || "").trim() === (form.contentPath || "").trim()
  ) {
    warnings.push("标题路径与正文路径相同：提取出的标题与正文会是同一段文字");
  }

  if (!TOS_OPTIONS[form.tosStatus]) {
    errors.push("请选择上游 ToS 状态（允许 / 未知 / 明确禁止）");
  } else if (form.tosStatus !== "allowed") {
    warnings.push(
      "上游 ToS 状态为「" +
        TOS_OPTIONS[form.tosStatus].label +
        "」：该源不会默认启用（灰名单），需维护者复核后决定是否收录"
    );
  }

  if (!parseTags(form.tags).length) {
    warnings.push("未填标签：建议至少填一个（如 quote、chinese、poetry），方便发现页检索");
  }

  return { errors, warnings };
}

/**
 * 生成 adapter 包：{ 相对路径: 文件内容 }，共 3 个文件。
 * 调用前须先过 validateForm（errors 为零）。
 */
function buildAdapterPackage(form) {
  const id = form.id.trim();
  const label = form.label.trim();
  const apiUrl = form.apiUrl.trim();
  const titlePath = form.titlePath.trim();
  const contentPath = form.contentPath.trim();
  const tags = parseTags(form.tags);
  const tos = TOS_OPTIONS[form.tosStatus] || TOS_OPTIONS.unknown;
  const host = deriveHost(apiUrl);
  const contributor = (form.contributor || "").trim();
  const tosNote = (form.tosNote || "").trim();

  const adapter = {
    id: id,
    type: "rule",
    label: label,
    rule: "code/rule.json",
    tags: tags,
    default_enabled: tos.defaultEnabled,
    // D6 源级 rights：脚手架只能确定“来源是公开 JSON API、版权归原作者”，
    // license 诚实填 unknown；status 默认 active；维护者可在 PR 中改写。
    rights: {
      license: "unknown",
      provenance: host + "（公开 JSON API；内容版权归原作者）",
      status: "active",
    },
  };

  const transforms = ["trim"];
  if (form.truncate) {
    transforms.push("truncate");
  }
  const rule = {
    kind: "json-api",
    request: {
      url: apiUrl,
      method: "GET",
      headers: { Accept: "application/json" },
    },
    extract: { title: titlePath, content: contentPath },
    transform: transforms,
    permissions: { network: [host] },
    rights: { min_api_level: 1 },
  };

  const readmeLines = [
    "# " + id + " — " + label + "（L1 ott-rule）",
    "",
    "来源：" + apiUrl,
    "",
    "- GET 返回 JSON；提取：`title` ← `" + titlePath + "`，`content` ← `" + contentPath + "`。",
    "- 层级：L1（声明式规则，客户端受限解释器执行，无代码执行面）。",
    "- 投稿方式：L2 脚手架页（`docs/scaffold/`）生成，未经手工改动。",
    contributor ? "- 贡献者：" + contributor + "。" : "- 贡献者：（未填）。",
    "",
    "## 许可",
    "",
    "- " + tos.readmeLine,
    tosNote ? "- 投稿人补充：" + tosNote : "- 投稿人补充：（无）。",
    "- 内容版权归原作者，按上游 API 条款使用；本包只描述“去哪里取、取哪个字段”，不复制、不存储上游正文。",
    "",
  ];

  const paths = packagePaths(id);
  const files = {};
  files[paths.adapter] = dumpJson(adapter);
  files[paths.rule] = dumpJson(rule);
  files[paths.readme] = readmeLines.join("\n");
  return files;
}

/**
 * 用浏览器里的实测响应预览提取结果（与客户端引擎同语义）。
 * 返回 { title, content }，任一为空串即表示该路径在该响应上取不到值。
 */
function previewExtraction(sampleJson, form) {
  return {
    title: extractJsonPath(sampleJson, (form.titlePath || "").trim()),
    content: extractJsonPath(sampleJson, (form.contentPath || "").trim()),
  };
}

// ---------------------------------------------------------------------------
// GitHub 一键开 PR
// ---------------------------------------------------------------------------

/**
 * 拼 GitHub 网页端“新建文件”链接：打开后文件内容已预填，
 * 点“Commit changes”→“Propose changes”即进入开 PR 流程。
 * 超长内容会超出浏览器 URL 长度，调用方改走“下载 + 手动粘贴”。
 */
function buildPrUrl(relPath, content) {
  const base =
    "https://github.com/" +
    SCAFFOLD_CONFIG.owner +
    "/" +
    SCAFFOLD_CONFIG.repo +
    "/new/" +
    SCAFFOLD_CONFIG.branch;
  const url =
    base +
    "?filename=" +
    encodeURIComponent(relPath) +
    "&value=" +
    encodeURIComponent(content);
  return { url, tooLong: url.length > SCAFFOLD_CONFIG.prUrlLengthLimit };
}

/** PR 描述模板（投稿人复制进 PR 正文；维护者步骤一并写清）。 */
function buildPrBody(form) {
  const id = (form.id || "").trim();
  const tos = TOS_OPTIONS[form.tosStatus] || TOS_OPTIONS.unknown;
  return [
    "## 新源投稿（L2 脚手架页生成）",
    "",
    "- 源 id：`" + id + "`（`adapters/" + id + "/`）",
    "- 上游：" + (form.apiUrl || "").trim(),
    "- 上游 ToS 状态：" + tos.label,
    "- 生成工具：`docs/scaffold/`（GitHub Pages 纯静态页），未手工改动生成文件。",
    "",
    "## 维护者合并前",
    "",
    "- [ ] 将 `" + id + "` 加入 `hub.config.json` 的 `source_order`",
    "- [ ] 运行 `python tools/hub.py validate && python tools/hub.py build && python tools/hub.py build --check`",
    "- [ ] 合并后发布时用 `tools/hub.py sign` 统一重签（签名失效是预期的）",
    "",
  ].join("\n");
}

const OttScaffold = {
  SCAFFOLD_CONFIG,
  TOS_OPTIONS,
  packagePaths,
  deriveHost,
  dumpJson,
  classifyExtractSpec,
  extractJsonPath,
  isSupportedJsonPath,
  parseTags,
  validateForm,
  buildAdapterPackage,
  previewExtraction,
  buildPrUrl,
  buildPrBody,
};

if (typeof module !== "undefined" && module.exports) {
  module.exports = OttScaffold;
}
if (typeof window !== "undefined") {
  window.OttScaffold = OttScaffold;
}
