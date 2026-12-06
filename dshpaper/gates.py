"""
Deterministic gatekeeper for the P0 Tool Contract v1.

Rule: model prose is never evidence. Every pass must be backed by a hash,
an AST check, an SPDX classification, or a visual determinism check.
"""
from __future__ import annotations

import ast
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

try:
    from .contract import (
        SOURCE_STAGE_VALUES,
        ToolEnvelope,
        parse_iso_datetime,
        sha256_file,
        sha256_json,
        validate_envelope_dict,
    )
except ImportError:  # running as a plain script from tools/
    from contract import (  # type: ignore[no-redef]
        SOURCE_STAGE_VALUES,
        ToolEnvelope,
        parse_iso_datetime,
        sha256_file,
        sha256_json,
        validate_envelope_dict,
    )

DOI_RE = re.compile(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$")

NON_COMMERCIAL_EXACT = {
    "CC-BY-NC-4.0",
    "CC-BY-NC-SA-4.0",
    "CC-BY-NC-ND-4.0",
    "CC-BY-NC",
    "LicenseRef-Inria-NonCommercial",
    "LicenseRef-Research-Only",
    "NOASSERTION",
}

NC_PATTERNS = (
    re.compile(r"^CC-BY-NC(?:-|$)", re.IGNORECASE),
    re.compile(r"non[-_ ]?commercial", re.IGNORECASE),
    re.compile(r"research[-_ ]?only", re.IGNORECASE),
)

SAFE_SPDX_EXACT = {
    "MIT",
    "Apache-2.0",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "ISC",
    "CC0-1.0",
    "CC-BY-4.0",
    "Unlicense",
    "NCSA",
    "Zlib",
    "Python-2.0",
    "MPL-2.0",
}

ALLOWED_IMPORTS = {
    "__future__",
    "argparse",
    "array",
    "bisect",
    "collections",
    "contextlib",
    "copy",
    "csv",
    "dataclasses",
    "datetime",
    "decimal",
    "enum",
    "fractions",
    "functools",
    "hashlib",
    "heapq",
    "io",
    "itertools",
    "json",
    "math",
    "numbers",
    "operator",
    "os",
    "pathlib",
    "random",
    "re",
    "statistics",
    "string",
    "struct",
    "sys",
    "time",
    "typing",
    "unittest",
    "xml",
    "zlib",
}

#: 可信证据源：按「来源类别」登记，而不是按某一篇论文实际用到的域名。
#: 加一类来源（例如新的预印本站）只需要改这里，不需要改任何判据逻辑。
TRUSTED_EVIDENCE_DOMAINS = {
    # 出版商 / DOI 解析
    "doi.org", "dl.acm.org", "ieeexplore.ieee.org", "link.springer.com",
    "openaccess.thecvf.com", "www.sciencedirect.com", "onlinelibrary.wiley.com",
    "www.usenix.org", "proceedings.mlr.press",
    # 预印本 / 开放评审
    "arxiv.org", "export.arxiv.org", "openreview.net",
    # 索引与社区目录
    "kesen.realtimerendering.com", "paperswithcode.com", "huggingface.co",
    # 代码托管
    "github.com", "api.github.com", "raw.githubusercontent.com", "gitlab.com",
}

#: 允许的托管后缀。GitHub Pages 上的项目主页是论文官方页的常见形态，
#: 但任何人都能开一个，所以按后缀放行时会在门禁里留一条 INFO 记录。
TRUSTED_HOST_SUFFIXES = (".github.io",)


def domain_allowed(host: str, allowed: set[str] | None = None) -> tuple[bool, bool]:
    """返回 (allowed, soft)。soft=True 表示靠后缀放行，需留痕。

    `allowed=None` 走内置注册表（含托管后缀）；传了显式集合就是穷举白名单，
    不再套用后缀规则——否则调用方给的限制会被悄悄放宽。
    """
    host = host.lower().strip()
    if allowed is not None:
        for domain in allowed:
            domain = domain.lower().strip()
            if domain.startswith("*.") and host.endswith(domain[1:]):
                return True, True
            if host == domain:
                return True, False
        return False, False

    for domain in TRUSTED_EVIDENCE_DOMAINS:
        if host == domain.lower():
            return True, False
    for suffix in TRUSTED_HOST_SUFFIXES:
        if host.endswith(suffix):
            return True, True
    return False, False


FORBIDDEN_CALLS = {"__import__", "exec", "eval", "compile"}
FORBIDDEN_OS_ATTR_PREFIXES = ("system", "popen", "exec", "spawn", "fork")


@dataclass
class GateResult:
    gate_name: str
    passed: bool
    commercial_allowed: bool = True
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _line(node: ast.AST) -> int:
    return int(getattr(node, "lineno", 0))


def _spdx_tokens(expression: str) -> list[str]:
    return [
        token
        for token in re.split(r"[\s()]+", expression.strip())
        if token and token not in {"AND", "OR", "WITH"}
    ]


def classify_spdx(expression: str) -> tuple[bool, list[str]]:
    """Return (commercial_allowed, reasons). Conservative on unknown licenses."""
    if not expression:
        return False, ["SPDX_MISSING: 许可证为空，商业打包必须阻断"]

    reasons: list[str] = []
    for token in _spdx_tokens(expression):
        if token in NON_COMMERCIAL_EXACT:
            reasons.append(f"SPDX_NON_COMMERCIAL: {token}")
            continue
        if any(pattern.search(token) for pattern in NC_PATTERNS):
            reasons.append(f"SPDX_NON_COMMERCIAL: {token}")
            continue
        if token.startswith("LicenseRef-"):
            reasons.append(
                f"SPDX_UNVERIFIED_LICENSE_REF: {token}，需人工核实后才能商业打包"
            )
            continue
        if token not in SAFE_SPDX_EXACT:
            reasons.append(
                f"SPDX_NOT_IN_SAFE_LIST: {token}，保守阻断商业打包，允许免费科普"
            )
    if reasons:
        return False, reasons
    return True, [f"SPDX_OK: {expression}"]


def gate_fact_and_provenance(
    envelope_dict: dict[str, Any],
    article_markdown: str,
    raw_evidence_dir: str | Path,
    expected_artifact_file: str | Path | None = None,
    allowed_domains: set[str] | None = None,
) -> GateResult:
    reasons: list[str] = []
    contract_reasons = validate_envelope_dict(envelope_dict)
    reasons.extend(contract_reasons)
    try:
        envelope = ToolEnvelope.from_dict(envelope_dict)
    except Exception as exc:  # noqa: BLE001
        return GateResult(
            "gate_1_fact_provenance", False, reasons=[f"ENVELOPE_PARSE_ERROR: {exc}"]
        )

    if envelope.status == "blocked":
        reasons.append(
            "ENVELOPE_BLOCKED: " + "; ".join(envelope.blocked_reasons or ["无原因"])
        )
    elif envelope.status == "error":
        reasons.append("ENVELOPE_ERROR: 工具自身报告执行失败")

    actual_artifact_hash = (
        sha256_file(expected_artifact_file)
        if expected_artifact_file is not None
        else sha256_json(envelope.payload)
    )
    if actual_artifact_hash != envelope.artifact_hash:
        reasons.append(
            "ARTIFACT_HASH_MISMATCH: "
            f"声明={envelope.artifact_hash}, 实际={actual_artifact_hash}"
        )

    if not envelope.evidence:
        reasons.append("MISSING_EVIDENCE: 缺少原始证据，禁止无证据生成")
    evidence_root = Path(raw_evidence_dir)
    for index, item in enumerate(envelope.evidence):
        candidates = (
            evidence_root / f"{item.evidence_id}.bin",
            evidence_root / f"evidence_{index}.bin",
        )
        snapshot = next((candidate for candidate in candidates if candidate.exists()), None)
        if snapshot is None:
            reasons.append(
                f"EVIDENCE_FILE_MISSING[{index}]: 找不到 {item.evidence_id}.bin"
            )
            continue
        actual_hash = sha256_file(snapshot)
        if actual_hash != item.content_hash:
            reasons.append(
                f"EVIDENCE_HASH_MISMATCH[{index}]: "
                f"声明={item.content_hash}, 实际={actual_hash}"
            )
        if item.http_status != 200:
            reasons.append(f"EVIDENCE_HTTP_STATUS[{index}]: {item.http_status}")
        if parse_iso_datetime(item.fetched_at) is None:
            reasons.append(f"INVALID_FETCHED_AT[{index}]: {item.fetched_at}")
        host = re.sub(r"^https?://", "", item.source_url).split("/", 1)[0].lower()
        ok, soft = domain_allowed(host, allowed_domains)
        if not ok:
            reasons.append(f"EVIDENCE_DOMAIN_NOT_ALLOWED[{index}]: {host}")
        elif soft:
            reasons.append(
                f"INFO_EVIDENCE_DOMAIN_SUFFIX[{index}]: {host} 按托管后缀放行，非注册表精确匹配"
            )

    stage = envelope.payload.get("source_stage", "unknown")
    if stage not in SOURCE_STAGE_VALUES:
        reasons.append(f"INVALID_SOURCE_STAGE: {stage}")
    elif stage == "unknown":
        reasons.append("UNKNOWN_SOURCE_STAGE: 必须声明 preprint/accepted/proceedings")
    elif stage == "preprint":
        lower_article = article_markdown.lower()
        has_preprint = "预印本" in article_markdown or "preprint" in lower_article
        has_not_final = "非最终版" in article_markdown or "not final" in lower_article
        if not (has_preprint and has_not_final):
            reasons.append(
                "PREPRINT_NOTICE_MISSING: 预印本阶段必须同时标注“预印本”与“非最终版”"
            )

    doi = envelope.payload.get("doi")
    if doi and not DOI_RE.fullmatch(str(doi)):
        reasons.append(f"INVALID_DOI_FORMAT: {doi}")

    if "[NEEDS_VERIFY]" in article_markdown:
        reasons.append("UNRESOLVED_NEEDS_VERIFY: 正文仍有未核验标记")

    # INFO_ 开头的条目是留痕，不是失败（与 gate_2/gate_4 的约定一致）
    blocking = [r for r in reasons if not r.startswith("INFO_")]
    return GateResult(
        "gate_1_fact_provenance",
        passed=not blocking,
        reasons=reasons,
        commercial_allowed=True,
    )


def gate_spdx_license(
    source: str | dict[str, Any] | ToolEnvelope,
    target_commercial_bundle: bool,
) -> GateResult:
    licenses: list[str] = []
    if isinstance(source, str):
        licenses = [source]
    elif isinstance(source, ToolEnvelope):
        licenses = [item.license_spdx for item in source.evidence]
        if source.payload.get("spdx_license"):
            licenses.append(str(source.payload["spdx_license"]))
    else:
        envelope = ToolEnvelope.from_dict(source)
        licenses = [item.license_spdx for item in envelope.evidence]
        if envelope.payload.get("spdx_license"):
            licenses.append(str(envelope.payload["spdx_license"]))

    if not licenses:
        licenses = ["NOASSERTION"]

    allowed = True
    reasons: list[str] = []
    for license_id in licenses:
        ok, details = classify_spdx(license_id)
        if not ok:
            allowed = False
            reasons.extend(details)

    if not allowed:
        if target_commercial_bundle:
            return GateResult(
                "gate_2_spdx_license",
                passed=False,
                commercial_allowed=False,
                reasons=["COMMERCIAL_BLOCKED_BY_LICENSE"] + reasons,
            )
        return GateResult(
            "gate_2_spdx_license",
            passed=True,
            commercial_allowed=False,
            reasons=["INFO_FREE_ONLY: 允许免费科普，商业打包已锁定禁用"] + reasons,
        )

    return GateResult(
        "gate_2_spdx_license",
        passed=True,
        commercial_allowed=True,
        reasons=reasons or ["SPDX_OK"],
    )


def gate_zero_dependency_ast(py_file: str | Path) -> GateResult:
    path = Path(py_file)
    if not path.exists():
        return GateResult(
            "gate_3_zero_dep_ast", False, reasons=[f"FILE_NOT_FOUND: {path}"]
        )

    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (UnicodeDecodeError, SyntaxError) as exc:
        return GateResult(
            "gate_3_zero_dep_ast", False, reasons=[f"PARSE_ERROR: {exc}"]
        )

    reasons: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "*":
                    reasons.append(f"WILDCARD_IMPORT@{_line(node)}")
                    continue
                top_pkg = alias.name.split(".", 1)[0]
                if top_pkg not in ALLOWED_IMPORTS:
                    reasons.append(
                        f"FORBIDDEN_IMPORT@{_line(node)}: {alias.name}"
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                reasons.append(f"RELATIVE_IMPORT@{_line(node)}: single-file repro only")
                continue
            if any(alias.name == "*" for alias in node.names):
                reasons.append(f"WILDCARD_IMPORT@{_line(node)}")
            if not node.module:
                continue
            top_pkg = node.module.split(".", 1)[0]
            if top_pkg not in ALLOWED_IMPORTS:
                reasons.append(f"FORBIDDEN_IMPORT@{_line(node)}: {node.module}")
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in FORBIDDEN_CALLS:
                reasons.append(f"DYNAMIC_EXECUTION@{_line(node)}: {func.id}")
            elif isinstance(func, ast.Attribute):
                if func.attr in {"import_module", "reload"}:
                    reasons.append(f"DYNAMIC_IMPORT@{_line(node)}: {func.attr}")
                if isinstance(func.value, ast.Name) and func.value.id == "os":
                    if func.attr.startswith(FORBIDDEN_OS_ATTR_PREFIXES):
                        reasons.append(f"FORBIDDEN_OS_CALL@{_line(node)}: os.{func.attr}")

    return GateResult(
        "gate_3_zero_dep_ast",
        passed=not reasons,
        reasons=reasons,
    )


_PPM_WHITESPACE = b" \t\r\n"


def _skip_ppm_space_and_comments(data: bytes, index: int) -> int:
    length = len(data)
    while index < length:
        while index < length and data[index] in _PPM_WHITESPACE:
            index += 1
        if index < length and data[index : index + 1] == b"#":
            while index < length and data[index : index + 1] not in (b"\n", b"\r"):
                index += 1
            continue
        break
    return index


def _parse_ppm(path: Path) -> tuple[int, int, float]:
    data = path.read_bytes()
    tokens: list[bytes] = []
    index = 0
    length = len(data)
    while len(tokens) < 4:
        index = _skip_ppm_space_and_comments(data, index)
        if index >= length:
            raise ValueError("PPM header truncated")
        start = index
        while index < length:
            current = data[index : index + 1]
            if current in _PPM_WHITESPACE or current == b"#":
                break
            index += 1
        if index == start:
            raise ValueError("PPM header token empty")
        tokens.append(data[start:index])

    index = _skip_ppm_space_and_comments(data, index)
    magic, width_raw, height_raw, maxval_raw = tokens
    width = int(width_raw)
    height = int(height_raw)
    maxval = int(maxval_raw)
    if width <= 0 or height <= 0:
        raise ValueError("PPM dimensions must be positive")
    if maxval != 255:
        raise ValueError(f"PPM maxval must be 255, got {maxval}")

    pixel_count = width * height
    sum_gray = 0.0
    sum_sq = 0.0

    if magic == b"P6":
        expected = pixel_count * 3
        rgb = data[index : index + expected]
        if len(rgb) != expected:
            raise ValueError(
                f"PPM P6 pixel bytes incomplete: expected {expected}, got {len(rgb)}"
            )
        for offset in range(0, expected, 3):
            gray = 0.299 * rgb[offset] + 0.587 * rgb[offset + 1] + 0.114 * rgb[offset + 2]
            sum_gray += gray
            sum_sq += gray * gray
    elif magic == b"P3":
        text = data[index:].decode("ascii")
        values: list[int] = []
        for token in re.split(r"\s+", text.strip()):
            if not token or token.startswith("#"):
                continue
            values.append(int(token))
            if len(values) == pixel_count * 3:
                break
        if len(values) != pixel_count * 3:
            raise ValueError("PPM P3 pixel values incomplete")
        for offset in range(0, len(values), 3):
            gray = 0.299 * values[offset] + 0.587 * values[offset + 1] + 0.114 * values[offset + 2]
            sum_gray += gray
            sum_sq += gray * gray
    else:
        raise ValueError(f"Unsupported PPM magic: {magic!r}; expected P3 or P6")

    mean = sum_gray / pixel_count
    variance = max(0.0, sum_sq / pixel_count - mean * mean)
    return width, height, math.sqrt(variance)


def _validate_svg(path: Path) -> list[str]:
    reasons: list[str] = []
    try:
        root = ET.fromstring(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, ET.ParseError) as exc:
        return [f"INVALID_SVG_XML: {exc}"]
    if not root.tag.endswith("svg"):
        reasons.append("INVALID_SVG_ROOT")
    for element in root.iter():
        if element.tag.endswith("script"):
            reasons.append("SVG_SCRIPT_FORBIDDEN")
        for key, value in element.attrib.items():
            lower_key = key.lower()
            lower_value = value.lower()
            if lower_key.startswith("on"):
                reasons.append(f"SVG_EVENT_HANDLER_FORBIDDEN: {key}")
            if ("href" in lower_key or lower_key == "src") and lower_value.startswith(
                ("http://", "https://", "//")
            ):
                reasons.append(f"SVG_EXTERNAL_RESOURCE_FORBIDDEN: {key}={value}")
    return reasons


def gate_visual_determinism(
    svg_run1: str | Path,
    ppm_run1: str | Path,
    svg_run2: str | Path,
    ppm_run2: str | Path,
    expected_size: tuple[int, int] = (800, 600),
    min_std: float = 5.0,
) -> GateResult:
    paths = [Path(svg_run1), Path(ppm_run1), Path(svg_run2), Path(ppm_run2)]
    reasons: list[str] = []
    for path in paths:
        if not path.exists() or path.stat().st_size == 0:
            reasons.append(f"VISUAL_ARTIFACT_MISSING: {path}")

    if paths[0].resolve() == paths[2].resolve():
        reasons.append("SAME_SVG_FILE: 两次运行必须使用不同输出路径")
    if paths[1].resolve() == paths[3].resolve():
        reasons.append("SAME_PPM_FILE: 两次运行必须使用不同输出路径")
    if reasons:
        return GateResult("gate_4_visual_determinism", False, reasons=reasons)

    for path in (paths[0], paths[2]):
        reasons.extend(f"{path.name}: {item}" for item in _validate_svg(path))

    stats: list[tuple[int, int, float]] = []
    for path in (paths[1], paths[3]):
        try:
            stats.append(_parse_ppm(path))
        except Exception as exc:  # noqa: BLE001 - gate reports parse failures
            reasons.append(f"PPM_PARSE_ERROR[{path.name}]: {exc}")

    for path, (width, height, std) in zip((paths[1], paths[3]), stats):
        if (width, height) != expected_size:
            reasons.append(
                f"PPM_SIZE_MISMATCH[{path.name}]: expected {expected_size}, got {(width, height)}"
            )
        if std <= min_std:
            reasons.append(
                f"BLANK_OR_FLAT_IMAGE[{path.name}]: std={std:.2f} <= {min_std}"
            )

    if sha256_file(paths[0]) != sha256_file(paths[2]):
        reasons.append("NON_DETERMINISTIC_SVG: 两次运行 SVG 哈希不一致")
    if sha256_file(paths[1]) != sha256_file(paths[3]):
        reasons.append("NON_DETERMINISTIC_PPM: 两次运行 PPM 哈希不一致")

    passed = not reasons
    if passed and len(stats) == 2:
        reasons.append(f"INFO_VISUAL_STD: run1={stats[0][2]:.2f}, run2={stats[1][2]:.2f}")

    return GateResult(
        "gate_4_visual_determinism",
        passed=passed,
        reasons=reasons,
    )
