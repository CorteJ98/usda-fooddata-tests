from setup_and_run import remove_script


def test_remove_script_requires_explicit_confirmation(tmp_path):
    script = tmp_path / "setup_and_run.py"
    script.write_text("placeholder", encoding="utf-8")

    assert not remove_script(script, "no")
    assert script.exists()
    assert remove_script(script, "DELETE")
    assert not script.exists()
