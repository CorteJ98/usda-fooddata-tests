# meal-coach

[![tests](https://github.com/RCarrera-695/usda-fooddata-tests/actions/workflows/test.yml/badge.svg)](https://github.com/RCarrera-695/usda-fooddata-tests/actions/workflows/test.yml)

An agentic workflow that takes a parent's description of what their child likes to eat and suggests healthier swaps, each tied to the Dietary Guidelines for Americans, 2025-2030. It is a course project for EPID 695/895, Agentic AI in Healthcare and Public Health (CUNY SPH).

**This is a teaching project. Its suggestions are not medical or dietary advice.**

## How it works

```mermaid
flowchart TD
    parent["GLUE: parent input<br/>age (2-10) and meal text"]
    ident["DISPOSABLE (LLM): Identify components<br/>meal text -> food names"]
    fdc["ATOMIC PROTOCOL: FDC search<br/>GET /foods/search, once per food"]
    summ["DISPOSABLE: Summarize nutrients<br/>response -> nutrients per food, or None"]
    ret["DISPOSABLE: Retrieve guidelines<br/>foods, nutrients, age -> applicable entries"]
    sugg["DISPOSABLE (LLM): Suggest alternatives<br/>age, foods, nutrients, entries, feedback -> swaps"]
    ver["DISPOSABLE (rule check): Verify recommendations<br/>swaps, foods, entries -> verified, rejected"]
    rend["DISPOSABLE: Render recommendations<br/>foods, verified swaps, entries, source -> text"]
    out["GLUE: text shown to the parent"]
    data[("data/dietary_guidelines.json")]

    parent -->|"meal text"| ident
    ident -->|"food names"| fdc
    fdc -->|"JSON response"| summ
    summ -->|"nutrients per food"| ret
    data --> ret
    ret -->|"applicable entries"| sugg
    sugg -->|"suggested swaps"| ver
    ver -->|"rejected, with reasons (max 3 attempts)"| sugg
    ver -->|"verified swaps"| rend
    rend -->|"text"| out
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

## Setup

You need Python 3.9 and newer and [Ollama](https://ollama.com/download).
Create a virtual environment from the repository directory:

```bash
# macOS/Linux
python3 -m venv .venv

# Windows PowerShell
py -3 -m venv .venv
```

Activate the environment (`source .venv/bin/activate` on macOS/Linux or
`.venv\Scripts\Activate.ps1` in Windows PowerShell), then install the Python
dependencies:

```bash
pip install -r requirements.txt
```

Install Ollama from https://ollama.com/download and launch the Ollama
application. On Linux, if the service is not already running, start it in a
separate terminal with:

```bash
ollama serve
```

Download the model used by the LLM components:

```bash
ollama pull gemma3:4b
```

Live USDA searches need a free FoodData Central API key. Get one at
https://fdc.nal.usda.gov/api-key-signup.

## Running the workflow

With `.venv` activated, run:

```bash
python3 meal_coach.py
```

If `MY_KEY` is not set, the program displays the key signup page and prompts
you to paste your key; input is hidden. It keeps the key only for the current
process, then asks for the child's age and meal. For non-interactive runs, set
`MY_KEY` in the environment or configure it as a GitHub Actions secret.

To run the synthetic session without Ollama or an API key:

```bash
# macOS/Linux
MC_LLM=stub MC_FDC=stub python meal_coach.py < tests/data/test_session.txt

# Windows PowerShell
$env:MC_LLM = "stub"; $env:MC_FDC = "stub"; Get-Content tests/data/test_session.txt | python meal_coach.py
```

The stubs use fixed replies and synthetic nutrient data; this does not test live
USDA connectivity.

Settings, all optional:

| Variable | Default | Effect |
|---|---|---|
| `MY_KEY` | (none) | FoodData Central API key. Prompted for in interactive live runs; required in non-interactive runs unless `MC_FDC=stub`. |
| `MC_MODEL` | `gemma3:4b` | Ollama model tag |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server address |
| `MC_LLM` | (unset) | `stub` replaces Gemma with fixed replies, for testing without Ollama |
| `MC_FDC` | (unset) | `stub` replaces the FDC call with synthetic responses from `tests/data/fdc_stub.json` |

## Running the tests

Activate `.venv` first, as described under Setup.

```bash
pytest -v
```

To run only the disposable-component unit tests:

```bash
pytest -v tests/test_components.py
```

The component and end-to-end tests run offline with the LLM and FDC stubbed.
Most tests in `tests/test_fdc_search.py` call the real USDA API and are skipped
unless `MY_KEY` is set. The invalid-key test is an exception: it always calls
USDA without a key, including on forks. It needs an internet connection, so
`pytest -v` can fail on an offline machine.

| Test file | Covers |
|---|---|
| `test_fdc_search.py` | FDC search protocol: ordinary query, data-type filter, sorting, pagination, nutrient fields, empty result, invalid key, missing query, and a weekly drift check on the result count |
| `test_components.py` | All six disposable components and the LLM call: input checks, stub replies, JSON parsing, prompt contents, retrieval by age and food, rejection reasons, and one expected limitation of Verify |
| `test_end_to_end.py` | The whole workflow on the synthetic session, including the retry after a rejected swap, the age check, the no-data note and an empty meal |

GitHub Actions runs every test on each push and pull request, and every Monday.
The key-required FDC tests use the repository secret `MY_KEY`.

## Regenerating the glue

`WORKFLOW.md` is a complete set of instructions for a coding agent. The tests
verify the current `meal_coach.py`; they do not verify that a fresh LLM session
can regenerate it from `WORKFLOW.md` and the wire diagram. A fresh-session
regeneration has not been tested.

## Data

- `data/dietary_guidelines.json`: 12 excerpts from the Dietary Guidelines for Americans, 2025-2030, each with an id, topic, age range and section. Some are exact quotes and some are paraphrases (flagged `exact_quote`).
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

## Citations

- U.S. Department of Health and Human Services and U.S. Department of Agriculture (2026). *Dietary Guidelines for Americans, 2025-2030*. https://www.realfood.gov/documents/DGA.pdf
- U.S. Department of Agriculture, Agricultural Research Service. FoodData Central API Guide. OpenAPI specification version 1.0.1. https://fdc.nal.usda.gov/api-guide
- Gemma Team, Google DeepMind (2025). Gemma 3 technical report. arXiv:2503.19786.
