"""End-to-end test: runs meal_coach.py on the synthetic session with the LLM and
the FDC call stubbed (see conftest.py). Exercises the retry loop, because the
stub's first reply contains one suggestion with an invented guideline id."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

import meal_coach

ROOT = Path(__file__).resolve().parent.parent
SESSION = ROOT / "tests" / "data" / "test_session.txt"


def run(stdin_text):
    env = {**os.environ, "MC_LLM": "stub", "MC_FDC": "stub"}
    return subprocess.run([sys.executable, str(ROOT / "meal_coach.py")], input=stdin_text,
                          capture_output=True, text=True, env=env, cwd=ROOT, timeout=120)


def test_live_mode_prompts_for_key_and_keeps_it_in_process(monkeypatch, capsys):
    class InteractiveInput:
        def isatty(self):
            return True

    monkeypatch.delenv("MY_KEY", raising=False)
    monkeypatch.delenv("MC_FDC", raising=False)
    monkeypatch.setattr(meal_coach.sys, "stdin", InteractiveInput())
    prompts = []
    monkeypatch.setattr(
        meal_coach.getpass, "getpass",
        lambda prompt: prompts.append(prompt) or "  test-key  ",
    )

    meal_coach.ensure_fdc_api_key()

    assert os.environ["MY_KEY"] == "test-key"
    assert prompts == [meal_coach.KEY_PROMPT]
    assert "https://fdc.nal.usda.gov/api-key-signup" in capsys.readouterr().out


def test_stub_mode_does_not_require_or_prompt_for_key(monkeypatch):
    monkeypatch.delenv("MY_KEY", raising=False)
    monkeypatch.setenv("MC_FDC", "stub")
    monkeypatch.setattr(
        meal_coach.getpass, "getpass",
        lambda _prompt: pytest.fail("stub mode must not prompt for a key"),
    )

    meal_coach.ensure_fdc_api_key()


def test_noninteractive_live_mode_explains_how_to_set_key(monkeypatch):
    class NoninteractiveInput:
        def isatty(self):
            return False

    monkeypatch.delenv("MY_KEY", raising=False)
    monkeypatch.delenv("MC_FDC", raising=False)
    monkeypatch.setattr(meal_coach.sys, "stdin", NoninteractiveInput())

    with pytest.raises(RuntimeError, match="Set MY_KEY") as error:
        meal_coach.ensure_fdc_api_key()
    assert "fdc.nal.usda.gov/api-key-signup" in str(error.value)


def test_synthetic_session_runs_and_shows_only_verified_swaps():
    result = run(SESSION.read_text(encoding="utf-8"))
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "course demonstration, not a medical service" in out
    assert "We understood these foods: chicken nuggets, French fries, a soda" in out
    assert "Instead of chicken nuggets, try [stub] a lower-sodium alternative." in out
    assert "G99" not in out and "Instead of a soda" not in out  # rejected by Verify
    assert "not medical or dietary advice" in out
    assert "Dietary Guidelines for Americans, 2025-2030" in out


def test_age_outside_range_is_asked_again():
    result = run("1\n11\nabc\n6\napple\n")
    assert result.returncode == 0, result.stderr
    assert result.stdout.count("only supports ages 2 to 10") == 3


def test_unlisted_food_gets_a_no_data_note():
    result = run("6\napple\n")
    assert "No nutrient data found for apple" in result.stdout


def test_empty_meal_exits_with_a_message():
    result = run("6\n   \n")
    assert result.returncode == 1
    assert "could not find any foods" in result.stdout
