"""Cross-platform setup launcher for the meal coach."""
import argparse
import getpass
import os
import shutil
import subprocess
import sys
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_DIR = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
APP = ROOT / "meal_coach.py"
SESSION = ROOT / "tests" / "data" / "test_session.txt"
OLLAMA_URL = "https://ollama.com/download"
FDC_KEY_URL = "https://fdc.nal.usda.gov/api-key-signup"
MODEL = "gemma3:4b"
MIN_PYTHON = (3, 9)


def venv_python():
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def install_python_requirements():
    if sys.version_info < MIN_PYTHON:
        raise RuntimeError("Python 3.9 or newer is required to run this setup script.")
    if not venv_python().exists():
        print(f"Creating a virtual environment at {VENV_DIR}")
        venv.EnvBuilder(with_pip=True).create(VENV_DIR)
    python = venv_python()
    print("Installing Python packages from requirements.txt...")
    subprocess.run(
        [str(python), "-m", "pip", "install", "-r", str(REQUIREMENTS)],
        check=True,
    )
    return python


def remove_script(script_path, confirmation):
    if confirmation != "DELETE":
        return False
    script_path.unlink()
    return True


def get_ollama_executable():
    executable = shutil.which("ollama")
    if executable:
        return executable

    print("Ollama is not installed or is not on PATH.")
    print(f"Opening the official download page: {OLLAMA_URL}")
    webbrowser.open(OLLAMA_URL)
    if not sys.stdin.isatty():
        raise RuntimeError(
            f"Install Ollama from {OLLAMA_URL}, then rerun this script interactively."
        )
    input("Install Ollama, restart this terminal if needed, then press Enter to check again. ")
    executable = shutil.which("ollama")
    if not executable:
        raise RuntimeError(
            "Ollama was not found. Finish installing it from the official page, "
            "then rerun this script."
        )
    return executable


def ensure_ollama_model(ollama):
    result = subprocess.run(
        [ollama, "list"], capture_output=True, text=True, check=False
    )
    if result.returncode:
        raise RuntimeError(
            "The Ollama command is installed, but its local service is unavailable. "
            "Start the Ollama app (or run `ollama serve` in another terminal) and "
            "rerun this script."
        )
    installed_models = {
        line.split()[0]
        for line in result.stdout.splitlines()[1:]
        if line.split()
    }
    if MODEL not in installed_models:
        if not sys.stdin.isatty():
            raise RuntimeError(
                f"Install the model before a non-interactive run with `ollama pull {MODEL}`."
            )
        print(f"Downloading the required model {MODEL}...")
        if input("This downloads the model from Ollama. Continue? [Y/n] ").strip().lower() in {
            "n", "no"
        }:
            raise RuntimeError("Model download cancelled; the live workflow needs Gemma.")
        subprocess.run([ollama, "pull", MODEL], check=True)


def get_fdc_key():
    api_key = os.environ.get("MY_KEY", "").strip()
    if api_key:
        return api_key
    if not sys.stdin.isatty():
        raise RuntimeError(
            f"A FoodData Central API key is required. Get one at {FDC_KEY_URL}, "
            "then set MY_KEY before running this script non-interactively."
        )

    print(f"Get a free FoodData Central API key at {FDC_KEY_URL}")
    try:
        api_key = getpass.getpass(
            "Paste your FoodData Central API key (input hidden): "
        ).strip()
    except (EOFError, KeyboardInterrupt):
        raise RuntimeError("No FoodData Central API key was provided.") from None
    if not api_key:
        raise RuntimeError("No FoodData Central API key was provided.")
    return api_key


def run_app(python, api_key):
    env = os.environ.copy()
    env["MY_KEY"] = api_key
    env.pop("MC_FDC", None)
    env.pop("MC_LLM", None)
    return subprocess.run([str(python), str(APP)], cwd=ROOT, env=env).returncode


def run_offline_demo(python):
    env = os.environ.copy()
    env.update({"MC_LLM": "stub", "MC_FDC": "stub"})
    with SESSION.open(encoding="utf-8") as session:
        return subprocess.run(
            [str(python), str(APP)], cwd=ROOT, env=env, stdin=session
        ).returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description="Set up and run the meal coach.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--offline-demo",
        action="store_true",
        help="run the synthetic case with stubs; no Ollama or API key needed",
    )
    modes.add_argument(
        "--remove-script",
        action="store_true",
        help="remove this setup script after explicit confirmation",
    )
    args = parser.parse_args(argv)

    if args.remove_script:
        print("This removes only setup_and_run.py; it does not uninstall Ollama or .venv.")
        if not sys.stdin.isatty():
            print("Script removal requires an interactive terminal.", file=sys.stderr)
            return 1
        confirmation = input("Type DELETE to remove this script: ")
        if remove_script(Path(__file__).resolve(), confirmation):
            print("Setup script removed.")
        else:
            print("Removal cancelled.")
        return 0

    try:
        python = install_python_requirements()
        if args.offline_demo:
            return run_offline_demo(python)
        ollama = get_ollama_executable()
        api_key = get_fdc_key()
        ensure_ollama_model(ollama)
        return run_app(python, api_key)
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        print(
            f"Setup command failed with exit code {error.returncode}: {error.cmd}",
            file=sys.stderr,
        )
        return error.returncode or 1
    except OSError as error:
        print(f"Setup failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
