# Meal coach: instructions for a coding agent

Write one file, `meal_coach.py`, in the top level of this repository. It is the minimal glue for the workflow in `docs/wire_diagram.png`: it takes a parent's description of a child's meal, looks up nutrient data, and prints healthier swaps that each cite the Dietary Guidelines.

## Rules

1. Write only `meal_coach.py`. Do not create, edit, or replace any other file.
2. Call the disposable components in `components/` exactly as described below. Do not copy, rewrite, or reimplement them.
3. Call the atomic protocol exactly as described below.
4. Use only the packages in `requirements.txt` and the Python standard library.
5. Use the exact text given in quotation marks for everything shown to the parent.
6. Write nothing to disk.

## How it runs

```
python meal_coach.py
```

- Read every reply from standard input with `input(prompt)`. Print every message with `print`.
- Read `data/dietary_guidelines.json` relative to the script's own folder (`Path(__file__).resolve().parent`). It is a dict with `source` (dict with `title` and `publisher`) and `guidelines` (list[dict]).
- Run one session, then exit with status 0, except where a step below says status 1.

## Atomic protocol

**FDC search** (USDA FoodData Central, Food Search). Define `fdc_search(query)` exactly as in `tests/test_fdc_search.py`: a `GET` to `https://api.nal.usda.gov/fdc/v1/foods/search` with `params = {"api_key": key, "query": query, "pageSize": 1}`, then `raise_for_status()` and return `response.json()`.

- Live USDA searches require a free FoodData Central API key from https://fdc.nal.usda.gov/api-key-signup.
- Before asking for the child's age, unless `MC_FDC=stub` or `MY_KEY` is already set, check whether standard input is interactive. If it is interactive, print: `A FoodData Central API key is required for live USDA searches. Get a free key at https://fdc.nal.usda.gov/api-key-signup.` Then prompt with `getpass.getpass("FoodData Central API key (input hidden): ")`, strip the reply, and put it in `os.environ["MY_KEY"]` for this process only. An empty reply, EOF, or interruption raises `RuntimeError("No FoodData Central API key was provided.")`.
- If standard input is not interactive and `MY_KEY` is unset, raise `RuntimeError("A FoodData Central API key is required for live USDA searches. Get a free key at https://fdc.nal.usda.gov/api-key-signup. Set MY_KEY in the environment for non-interactive runs.")`.
- Use a timeout of 30 seconds.
- If the environment variable `MC_FDC` is `stub`, do not call the network. Load `tests/data/fdc_stub.json` and return the response of the first key in `by_keyword` that is a substring of the lower-cased query, or `default` if none is.

## Disposable components

| Import | Call | Returns |
|---|---|---|
| `from components.identify_components import identify_components` | `identify_components(meal_text)` | list of food names (str); raises `ValueError` if none |
| `from components.summarize_nutrients import summarize_nutrients` | `summarize_nutrients(fdc_response)` | nutrient summary (dict), or `None` if the search found no food |
| `from components.retrieve_guidelines import retrieve_guidelines` | `retrieve_guidelines(items, nutrients_by_item, age, guidelines)` | list of guideline entries (dict) |
| `from components.suggest_alternatives import suggest_alternatives` | `suggest_alternatives(age, items, nutrients_by_item, guidelines, feedback)` | list of suggestions (dict); may raise `ValueError` |
| `from components.verify_recommendations import verify_recommendations` | `verify_recommendations(suggestions, items, guidelines)` | `(verified, rejected)`; each rejected entry has a `"why"` string |
| `from components.render_recommendations import render_recommendations` | `render_recommendations(items, verified, guidelines, source)` | text to print (str) |

`identify_components` and `suggest_alternatives` call Gemma through Ollama. Do not pass them a model argument; they read the environment variable `MC_LLM` themselves (`stub` gives fixed replies for testing).

## Text shown to the parent

- OPENING: "Welcome. This is a course demonstration, not a medical service. It suggests healthier swaps for a child's meal using AI and the Dietary Guidelines for Americans, 2025-2030. It does not know about allergies or medical conditions, and it is not dietary advice."
- AGE_PROMPT: "How old is the child, in years (2 to 10)? "
- AGE_ERROR: "This demonstration only supports ages 2 to 10."
- MEAL_PROMPT: "What does your child like to eat? List the foods, separated by commas: "
- NO_FOODS: "We could not find any foods in that description. Please list foods separated by commas."
- UNDERSTOOD: "We understood these foods: " followed by the food names joined with ", "
- NO_DATA: "(No nutrient data found for {item}.)"

## Steps

1. Print OPENING.
2. Ensure an API key is available as described under Atomic protocol. In stub mode, do not prompt for one.
3. Ask AGE_PROMPT. Accept only a whole number from 2 to 10. Otherwise print AGE_ERROR and ask again.
4. Ask MEAL_PROMPT and read the reply. Call Identify components. If it raises `ValueError`, print NO_FOODS and exit with status 1. Otherwise print UNDERSTOOD.
5. For each food, call FDC search with the food name, then Summarize nutrients on the response. Store the result in a dict keyed by the food name. If FDC search raises a `requests.RequestException`, store `None`. If the stored value is `None`, print NO_DATA. A `RuntimeError` from FDC search is not caught here (see step 9).
6. Call Retrieve guidelines with the foods, the dict, the age and the guidelines list.
7. **Suggest and verify.** Repeat at most 3 times, starting with `feedback = None`:
   - Call Suggest alternatives. If it raises `ValueError`, set `feedback` to `["Your last reply was not in the required JSON form."]` and repeat.
   - Call Verify recommendations with the suggestions, the foods and the retrieved guidelines.
   - Add the verified suggestions to a running list, skipping any whose `original` (lower-cased) is already in it.
   - If nothing was rejected, stop. Otherwise set `feedback` to the list of the `"why"` strings and repeat.
8. Print an empty line, then the result of Render recommendations, called with the foods, the running list of verified suggestions, the retrieved guidelines and the `source` dict.
9. If a `RuntimeError` reaches the top level, print its message and exit with status 1.

## Acceptance test

From the top of the repository, with the packages installed:

```
pytest -v
```

Every test must pass. The live tests in `tests/test_fdc_search.py` are skipped unless `MY_KEY` is set. `tests/test_end_to_end.py` runs `meal_coach.py` on the synthetic session in `tests/data/test_session.txt` with the LLM and FDC stubbed.

For an interactive live run, start Ollama with Gemma available (`ollama pull gemma3:4b`) and run the command for your operating system above. The program prompts for the FDC key if it is not already set in `MY_KEY`.

To replay the synthetic session offline without a key:

```
MC_LLM=stub MC_FDC=stub python3.12 meal_coach.py < tests/data/test_session.txt  # macOS/Linux
$env:MC_LLM = "stub"; $env:MC_FDC = "stub"; Get-Content tests/data/test_session.txt | py -3.12 meal_coach.py  # Windows PowerShell
```

To run tests:

```
python3.12 -m pytest -v  # macOS/Linux
py -3.12 -m pytest -v    # Windows PowerShell
```
