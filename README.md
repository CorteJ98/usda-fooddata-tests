# meal-coach

[![tests](https://github.com/RCarrera-695/usda-fooddata-tests/actions/workflows/test.yml/badge.svg)](https://github.com/RCarrera-695/usda-fooddata-tests/actions/workflows/test.yml)

An agentic workflow that takes a parent's description of what their child likes to eat and suggests healthier swaps, each tied to the Dietary Guidelines for Americans, 2025-2030. It is a course project for EPID 695/895, Agentic AI in Healthcare and Public Health (CUNY SPH).

**This is a teaching project. Its suggestions are not medical or dietary advice.**

## How it works

![Workflow wire diagram](docs/wire_diagram.png)

```mermaid
flowchart TD
    A[Parent: age and meal text] --> B[meal_coach.py glue]
    B --> C[Identify components<br/>LLM disposable component]
    C --> D[Food names]
    D --> E[FDC search<br/>atomic HTTP protocol]
    E --> F[Summarize nutrients<br/>disposable component]
    F --> G[Retrieve guidelines<br/>disposable component]
    G --> H[Suggest alternatives<br/>LLM disposable component]
    H --> I[Verify recommendations<br/>disposable component]
    I --> J{Rejected?}
    J -->|Yes, up to 3 attempts| H
    J -->|No| K[Render recommendations<br/>disposable component]
    K --> L[Verified swaps and citations]
```

The parent gives the child's age (2 to 10) and lists the foods the child likes. An LLM splits the text into separate foods. Each food is looked up in USDA FoodData Central for sodium, sugars and saturated fat. The workflow then selects the Dietary Guidelines entries that apply to this child and these foods, and an LLM proposes swaps that must cite those entries by id. A rule check rejects any swap that names a food the parent did not list, cites nothing, or cites an id that was not provided. Rejected swaps go back to the LLM with the reason, up to three attempts. Only verified swaps are shown, with the guideline wording they cite.

The workflow is agentic because an LLM processes text inside two components (Identify components and Suggest alternatives). Nothing the LLM writes is shown unless it passes the verification step. Nothing is written to disk.

## Components

| Component | Type | File | Input → output |
|---|---|---|---|
| Identify components | Disposable component (LLM) | `components/identify_components.py`, `prompts/identify_components.txt` | meal text `str` → food names `list[str]` |
| FDC search | Atomic protocol: [USDA FoodData Central, Food Search](https://fdc.nal.usda.gov/api-guide) (`GET /foods/search`) | glue (`fdc_search`) | food name `str` → JSON search response |
| Summarize nutrients | Disposable component | `components/summarize_nutrients.py` | search response → top hit with energy, sodium, sugars, saturated fat per 100 g, or `None` |
| Retrieve guidelines | Disposable component | `components/retrieve_guidelines.py`, `data/dietary_guidelines.json` | foods, nutrients, age, guideline entries → entries that apply |
| Suggest alternatives | Disposable component (LLM) | `components/suggest_alternatives.py`, `prompts/suggest_alternatives.txt` | age, foods, nutrients, entries, feedback → swaps citing entry ids |
| Verify recommendations | Disposable component (rule check) | `components/verify_recommendations.py` | swaps, foods, entries → (verified, rejected with reasons) |
| Display recommendations | Disposable component | `components/render_recommendations.py` | verified swaps → text for the parent |

Both LLM components call Gemma through `components/llm.py`.

- **The atomic protocol** is a cited, reusable tool. Its unit tests (`tests/test_fdc_search.py`) define the exact call the glue makes.
- **Disposable components** were written for this workflow. The glue calls them and never rewrites them.
- **The glue** (`meal_coach.py`) is the only code a coding agent writes from `WORKFLOW.md`.

## One-command setup and run

You need Python 3.9 or newer. From the repository directory, run:

```bash
# macOS/Linux
python3 setup_and_run.py

# Windows PowerShell
py -3 setup_and_run.py
```

The script creates `.venv`, installs packages from `requirements.txt`, and
checks for Ollama. If Ollama is missing, it opens the official download page;
finish the installation and rerun the script if needed. It downloads the
`gemma3:4b` model if needed, asks for your FoodData Central API key without
echoing it, then starts the live workflow. Get a free key at
https://fdc.nal.usda.gov/api-key-signup. The key is used for this run only and
is not saved.

To run the synthetic case without Ollama or an API key:

```bash
# macOS/Linux
python3 setup_and_run.py --offline-demo

# Windows PowerShell
py -3 setup_and_run.py --offline-demo
```

To remove only the setup script (Ollama and `.venv` are left untouched), run:

```bash
# macOS/Linux
python3 setup_and_run.py --remove-script

# Windows PowerShell
py -3 setup_and_run.py --remove-script
```

The script asks you to type `DELETE` before removing itself.

## Manual setup

Create a virtual environment:

```bash
# macOS/Linux
python3 -m venv .venv

# Windows PowerShell
py -3 -m venv .venv
```

Activate it (`source .venv/bin/activate` on macOS/Linux or
`.venv\Scripts\Activate.ps1` in Windows PowerShell), then install dependencies:

```bash
python -m pip install -r requirements.txt
```

Install Ollama from https://ollama.com/download and fetch the model with
`ollama pull gemma3:4b`. The live app will prompt for your key if `MY_KEY` is not
set. For non-interactive runs, set `MY_KEY` in the environment or configure it
as a GitHub Actions secret.

## Running the workflow

After activating `.venv`, run the live workflow with:

```bash
python meal_coach.py
```

In live mode, the command prompts for the API key if needed, then asks for the
child's age and meal.

For the key-free synthetic workflow, use `setup_and_run.py --offline-demo` as
shown above. It uses fixed replies and synthetic nutrient data, so it does not
test live USDA connectivity.

Settings, all optional:

| Variable | Default | Effect |
|---|---|---|
| `MY_KEY` | (none) | FoodData Central API key. Prompted for in interactive live runs; required in non-interactive runs unless `MC_FDC=stub`. |
| `MC_MODEL` | `gemma3:4b` | Ollama model tag |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server address |
| `MC_LLM` | (unset) | `stub` replaces Gemma with fixed replies, for testing without Ollama |
| `MC_FDC` | (unset) | `stub` replaces the FDC call with synthetic responses from `tests/data/fdc_stub.json` |

## Running the tests

Activate `.venv` first, as described under Manual setup, or run the tests using
the Python executable inside `.venv`.

```bash
python -m pytest -v
```

To run only the disposable-component unit tests:

```bash
python -m pytest -v tests/test_components.py
```

Everything runs offline with the LLM and FDC stubbed, except `tests/test_fdc_search.py`, which calls the real USDA API. Those live tests are skipped unless `MY_KEY` is set.

| Test file | Covers |
|---|---|
| `test_fdc_search.py` | FDC search protocol: ordinary query, data-type filter, sorting, pagination, nutrient fields, empty result, invalid key, missing query, and a weekly drift check on the result count |
| `test_components.py` | All six disposable components and the LLM call: input checks, stub replies, JSON parsing, prompt contents, retrieval by age and food, rejection reasons, and one expected limitation of Verify |
| `test_end_to_end.py` | The whole workflow on the synthetic session, including the retry after a rejected swap, the age check, the no-data note and an empty meal |
| `test_setup_and_run.py` | Explicit confirmation before removing the setup script |

GitHub Actions runs every test on each push and pull request, and every Monday. The live FDC tests use the repository secret `MY_KEY`.

## Regenerating the glue

`WORKFLOW.md` is a complete set of instructions for a coding agent. Given only `WORKFLOW.md` and the wire diagram, a fresh LLM session should write `meal_coach.py`, and the regenerated file must pass `pytest -v`. **Not yet verified with a fresh session.**

## Data

- `data/dietary_guidelines.json`: 12 excerpts from the Dietary Guidelines for Americans, 2025-2030, each with an id, topic, age range and section. Some are exact quotes and some are paraphrases (flagged `exact_quote`). To be checked against the official document before the final submission.
- `tests/data/fdc_stub.json`: **synthetic** nutrient values for offline tests. They are not real USDA data.
- `tests/data/test_session.txt`: one synthetic session (age 6; chicken nuggets, French fries, a soda).

## Known limitations

- **Verify checks that a citation exists, not that it fits.** A swap that cites a real but irrelevant guideline id still passes (tested in `test_verify_does_not_check_relevance_of_the_citation`).
- **The FDC lookup takes the top search hit.** For a name like "nuggets" that may be a branded product that differs from what the child eats, and the values are per 100 g, not per serving.
- **Retrieval uses rough thresholds and keywords** (sodium 400 mg, sugars 10 g, saturated fat 5 g per 100 g; words such as "soda" or "fries"). They are screens chosen for this project, not values from the Guidelines.
- **Total sugars are used where added sugars are not reported**, so fruit and plain milk can be flagged for sugar.
- **Ages 2 to 10 only**, because that is the range of the guideline excerpts included so far. Ages 2 to 4 have fewer excerpts (no whole-foods or dairy entry yet), so some meals get no verified swaps for them.
- **Allergies, medical conditions and cultural food needs are not asked about.** The opening and closing messages say so.
- **English only, command line only.**
- **The LLM can misread the parent's text** (it is shown back to the parent) and can propose weak swaps. Only the rule check stands between its output and the parent.
- **Live runs with Gemma have not yet been tested.** The tests stub the model.

## Citations

- U.S. Department of Health and Human Services and U.S. Department of Agriculture (2026). *Dietary Guidelines for Americans, 2025-2030*. (Add the URL of the copy you used.)
- U.S. Department of Agriculture, Agricultural Research Service. FoodData Central API Guide. OpenAPI specification version 1.0.1. https://fdc.nal.usda.gov/api-guide
- Gemma Team, Google DeepMind (2025). Gemma 3 technical report. arXiv:2503.19786.
