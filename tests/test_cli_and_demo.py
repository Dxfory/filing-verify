import json
import time
from pathlib import Path

from filing_verify.cli import main
from filing_verify.core.models import Claim, Document, Page
from filing_verify.core.verdict import verify_claims
from filing_verify.report.html_report import render_html
from filing_verify.report.json_report import render_json
from filing_verify.report.markdown_report import render_markdown

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def _write_doc(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def test_cli_exit_0_when_all_verified(tmp_path: Path, capsys):
    doc = tmp_path / "filing.md"
    claims = tmp_path / "claims.json"
    _write_doc(
        doc,
        "Greater China | 82,378 | 64,377 | 28%\n\nServices grew as reported.\n",
    )
    claims.write_text(
        json.dumps(
            [
                {
                    "id": "gc",
                    "claim": "Greater China net sales increased 28%.",
                    "quote": "Greater China | 82,378 | 64,377 | 28%",
                    "yoy_check": {"current": 82378, "prior": 64377, "reported": "28%"},
                }
            ]
        ),
        encoding="utf-8",
    )
    code = main(["check", "--doc", str(doc), "--claims", str(claims), "--format", "json"])
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["results"][0]["status"] == "VERIFIED"


def test_cli_exit_1_when_any_mismatch(tmp_path: Path, capsys):
    doc = tmp_path / "filing.md"
    claims = tmp_path / "claims.json"
    _write_doc(
        doc,
        "Net sales by category\n\n| Wearables | 37,005 | 37,005 | — % |\n",
    )
    claims.write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "id": "broad",
                        "claim": "All product categories grew",
                        "quote": "Net sales by category",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    code = main(["check", "--doc", str(doc), "--claims", str(claims), "--format", "md"])
    captured = capsys.readouterr()
    assert code == 1
    assert "MISMATCH" in captured.out


def test_cli_exit_2_when_unverified_and_no_mismatch(tmp_path: Path, capsys):
    doc = tmp_path / "filing.md"
    claims = tmp_path / "claims.md"
    _write_doc(doc, "Only local commentary is present.\n")
    claims.write_text(
        "| id | claim | quote |\n| --- | --- | --- |\n| missing | Lisbon campus opened. | research campus in Lisbon |\n",
        encoding="utf-8",
    )
    code = main(["check", "--doc", str(doc), "--claims", str(claims), "--format", "html"])
    captured = capsys.readouterr()
    assert code == 2
    assert "UNVERIFIED" in captured.out
    assert "Citation check only; no semantic judgment performed." in captured.out


def test_cli_exit_3_on_missing_file_and_bad_args(tmp_path: Path, capsys):
    missing = tmp_path / "absent.md"
    claims = tmp_path / "claims.json"
    claims.write_text("[]", encoding="utf-8")
    code = main(["check", "--doc", str(missing), "--claims", str(claims)])
    assert code == 3
    code = main(["check"])
    assert code == 3
    bad = tmp_path / "bad.json"
    doc = tmp_path / "filing.md"
    _write_doc(doc, "hello")
    bad.write_text("{not json", encoding="utf-8")
    code = main(["check", "--doc", str(doc), "--claims", str(bad)])
    assert code == 3


def test_locate_subcommand_json_and_markdown(tmp_path: Path, capsys):
    doc = tmp_path / "filing.md"
    _write_doc(doc, "Intro\n\nUnique quote about 82,378.\n")
    code = main(
        [
            "locate",
            "--doc",
            str(doc),
            "--quote",
            "Unique quote about 82,378.",
            "--format",
            "json",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    payload = json.loads(captured.out)
    assert payload["status"] == "found"
    code = main(
        [
            "locate",
            "--doc",
            str(doc),
            "--quote",
            "Unique quote about 82,378.",
            "--format",
            "md",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert "page" in captured.out.lower()


def test_reports_render_json_markdown_html_and_escape_html():
    doc = Document(
        path="memory",
        format="md",
        pages=[Page.from_text(1, 'Note: <script>alert(1)</script> and 28%.')],
    )
    report = verify_claims(
        doc,
        [
            Claim(
                id="xss",
                claim='Inject <script>alert(1)</script>',
                quote='Note: <script>alert(1)</script> and 28%.',
            )
        ],
    )
    json_text = render_json(report)
    md_text = render_markdown(report)
    html_text = render_html(report)
    payload = json.loads(json_text)
    assert payload["results"][0]["status"] == "VERIFIED"
    assert "VERIFIED" in md_text
    assert "<script>alert(1)</script>" not in html_text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_text
    assert "financial assurance or investment advice" in html_text.lower() or (
        "financial assurance or investment advice" in html_text
    )


def test_check_writes_out_file(tmp_path: Path):
    doc = tmp_path / "filing.md"
    claims = tmp_path / "claims.json"
    out = tmp_path / "report.json"
    _write_doc(doc, "Unique verified sentence is present.\n")
    claims.write_text(
        json.dumps(
            [{"id": "ok", "claim": "Unique verified sentence is present.", "quote": "Unique verified sentence is present."}]
        ),
        encoding="utf-8",
    )
    code = main(
        [
            "check",
            "--doc",
            str(doc),
            "--claims",
            str(claims),
            "--out",
            str(out),
            "--format",
            "json",
        ]
    )
    assert code == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["results"][0]["id"] == "ok"


def test_demo_runs_offline_in_seconds(capsys):
    started = time.perf_counter()
    code = main(["demo", "--format", "md"])
    elapsed = time.perf_counter() - started
    captured = capsys.readouterr()
    assert elapsed < 5
    assert captured.out
    assert "VERIFIED" in captured.out
    assert "MISMATCH" in captured.out
    assert "UNVERIFIED" in captured.out
    # Mixed sample claims include mismatches, so demo uses the check exit policy.
    assert code == 1
    assert EXAMPLES.joinpath("sample_filing.md").is_file()
