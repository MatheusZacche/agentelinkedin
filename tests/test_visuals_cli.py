"""E2E tests for app/visuals CLI."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.visuals import __main__ as cli


def _write_draft(path: Path, *, body: str, angle: str = "x", framework: str = "BAB") -> None:
    """Write a frontmatter-style draft.md for testing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = (
        f"---\n"
        f"angle: {angle}\n"
        f"framework: {framework}\n"
        f"hook_type: pergunta\n"
        f"---\n"
        f"{body}\n"
    )
    path.write_text(content, encoding="utf-8")


def _mock_chat_factory(visual_type: str, slide_count: int = 5, tone: str = "didatico"):
    """Returns a fake chat callable that emits valid VisualDirection JSON."""

    def fake_chat(**kwargs):
        payload = {
            "visual_type": visual_type,
            "slide_count": slide_count,
            "tone": tone,
            "rationale": "teste",
        }
        return {
            "message": {"role": "assistant", "content": json.dumps(payload)},
            "prompt_eval_count": 10,
            "eval_count": 5,
        }

    return fake_chat


def test_cli_missing_draft_returns_5(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    exit_code = cli.main(
        ["carousel", "--draft", str(tmp_path / "missing.md"), "--output", str(tmp_path / "out.pdf")]
    )
    assert exit_code == 5
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "refused"
    assert payload["reason"] == "draft_missing"


def test_cli_empty_body_returns_5(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    draft = tmp_path / "draft.md"
    _write_draft(draft, body="")
    exit_code = cli.main(
        ["carousel", "--draft", str(draft), "--output", str(tmp_path / "out.pdf")]
    )
    assert exit_code == 5
    payload = json.loads(capsys.readouterr().out)
    assert payload["reason"] == "empty_body"


def test_cli_carousel_decision_generates_pdf(
    tmp_path: Path, capsys: pytest.CaptureFixture, mock_ollama_client
) -> None:
    draft = tmp_path / "draft.md"
    _write_draft(
        draft,
        body="Para 1: introducao.\n\nPara 2: desenvolvimento.\n\nPara 3: conclusao.",
    )
    mock_ollama_client.chat = _mock_chat_factory("carousel", slide_count=3)
    output = tmp_path / "carousel.pdf"

    exit_code = cli.main(
        ["carousel", "--draft", str(draft), "--output", str(output)]
    )
    assert exit_code == 0
    assert output.exists()
    assert output.stat().st_size > 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert payload["visual_type"] == "carousel"
    assert payload["asset_path"] == str(output)
    assert payload["actual_slide_count"] >= 1


def test_cli_no_visual_decision_skips_pdf_gen(
    tmp_path: Path, capsys: pytest.CaptureFixture, mock_ollama_client
) -> None:
    draft = tmp_path / "draft.md"
    _write_draft(draft, body="Body curto autocontido.")
    mock_ollama_client.chat = _mock_chat_factory("no-visual", slide_count=1)
    output = tmp_path / "out.pdf"

    exit_code = cli.main(
        ["carousel", "--draft", str(draft), "--output", str(output)]
    )
    assert exit_code == 0
    assert not output.exists()  # no PDF generated

    payload = json.loads(capsys.readouterr().out)
    assert payload["visual_type"] == "no-visual"
    assert payload["asset_path"] is None


def test_cli_quote_card_fallback_to_carousel_1(
    tmp_path: Path, capsys: pytest.CaptureFixture, mock_ollama_client
) -> None:
    draft = tmp_path / "draft.md"
    _write_draft(draft, body="Frase forte.\n\nDeveria ser um quote card.")
    mock_ollama_client.chat = _mock_chat_factory("quote-card", slide_count=1)
    output = tmp_path / "quote.pdf"

    exit_code = cli.main(
        ["carousel", "--draft", str(draft), "--output", str(output)]
    )
    assert exit_code == 0
    assert output.exists()  # v1: quote-card -> carousel-1 fallback

    payload = json.loads(capsys.readouterr().out)
    assert payload["visual_type"] == "quote-card"
    assert "fallback" in payload["message"].lower()


def test_cli_no_subcommand_fails() -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code == 2


def test_cli_loads_draft_frontmatter_correctly(
    tmp_path: Path, capsys: pytest.CaptureFixture, mock_ollama_client
) -> None:
    """Verify _load_draft extracts angle/framework/hook_type from frontmatter."""
    draft = tmp_path / "draft.md"
    _write_draft(
        draft,
        body="Para 1.\n\nPara 2.\n\nPara 3.",
        angle="Como automatizar X",
        framework="AIDA",
    )

    captured: dict = {}

    def fake_chat_capture(**kwargs):
        captured["messages"] = kwargs.get("messages", [])
        return {
            "message": {
                "role": "assistant",
                "content": json.dumps(
                    {
                        "visual_type": "carousel",
                        "slide_count": 3,
                        "tone": "didatico",
                        "rationale": "x",
                    }
                ),
            },
            "prompt_eval_count": 1,
            "eval_count": 1,
        }

    mock_ollama_client.chat = fake_chat_capture
    cli.main(
        [
            "carousel",
            "--draft",
            str(draft),
            "--output",
            str(tmp_path / "out.pdf"),
        ]
    )

    # User prompt (messages[1]) should contain the frontmatter values
    user_content = captured["messages"][1]["content"]
    assert "Como automatizar X" in user_content
    assert "AIDA" in user_content
