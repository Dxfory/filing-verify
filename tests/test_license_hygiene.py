import ast
import re
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FORBIDDEN_NAME_RE = re.compile(r"(pymupdf|fitz|py-mupdf)", re.I)
COPYLEFT_RE = re.compile(
    r"(\bAGPL\b|\bLGPL\b|\bGPL\b|GNU Affero|GNU General Public License|GNU Lesser General Public License)",
    re.I,
)
NETWORK_OR_LLM_RE = re.compile(
    r"\b(openai|anthropic|httpx|requests|aiohttp|urllib\.request|telemetry|api_key|API_KEY)\b"
)


def _installed_distributions():
    return list(metadata.distributions())


def test_license_file_is_full_apache_2():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "Apache License" in text
    assert "Version 2.0, January 2004" in text
    assert "TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION" in text
    assert "END OF TERMS AND CONDITIONS" in text
    assert "APPENDIX: How to apply the Apache License to your work." in text


def test_pyproject_declares_apache_and_no_agpl_pdf_stack():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "Apache" in text or "LICENSE" in text
    assert "pypdf" in text
    assert FORBIDDEN_NAME_RE.search(text) is None
    assert "pymupdf" not in text.lower()


def test_installed_dependencies_contain_zero_agpl_or_gpl_packages():
    offenders = []
    for dist in _installed_distributions():
        name = dist.metadata.get("Name") or ""
        license_field = dist.metadata.get("License") or ""
        classifiers = " ".join(dist.metadata.get_all("Classifier") or [])
        blob = f"{license_field} {classifiers}"
        if FORBIDDEN_NAME_RE.search(name):
            offenders.append(name)
            continue
        if COPYLEFT_RE.search(blob):
            # Ignore license texts that mention GPL only as a compatibility note
            # when the declared license is clearly permissive.
            declared = license_field.lower()
            if any(token in declared for token in ["mit", "bsd", "apache", "psf", "isc", "python"]):
                if not COPYLEFT_RE.search(license_field):
                    continue
            offenders.append(f"{name}: {license_field or classifiers}")
    assert offenders == []


def test_source_tree_has_no_pymupdf_llm_or_network_imports():
    offenders = []
    for path in SRC.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if FORBIDDEN_NAME_RE.search(source):
            offenders.append(str(path))
            continue
        tree = ast.parse(source)
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module)
            for name in names:
                if FORBIDDEN_NAME_RE.search(name) or NETWORK_OR_LLM_RE.search(name):
                    offenders.append(f"{path}:{name}")
        if NETWORK_OR_LLM_RE.search(source):
            offenders.append(str(path))
    assert offenders == []


def test_examples_are_self_authored_and_contain_no_sec_full_text_markers():
    filing = (ROOT / "examples" / "sample_filing.md").read_text(encoding="utf-8")
    assert "self-authored synthetic" in filing.lower()
    assert "Meridian Harbor Devices" in filing
    # Guard against accidentally pasting a real 10-K cover legend.
    assert "UNITED STATES SECURITIES AND EXCHANGE COMMISSION" not in filing
    assert "Washington, D.C. 20549" not in filing
