"""Meal coach: suggests guideline-backed healthier swaps for a child's meal.

This file is the minimal glue, regenerated from WORKFLOW.md. It calls one atomic
protocol (USDA FoodData Central food search) and the disposable components in
components/; it does not reimplement them.

Usage:  python3.12 meal_coach.py (macOS/Linux)
        py -3.12 meal_coach.py (Windows)
Reads the child's age and the parent's meal description from standard input.
Nothing is written to disk.
"""
import getpass
import json
import os
import sys
from pathlib import Path

import requests

from components.identify_components import identify_components
from components.render_recommendations import render_recommendations
from components.retrieve_guidelines import retrieve_guidelines
from components.suggest_alternatives import suggest_alternatives
from components.summarize_nutrients import summarize_nutrients
from components.verify_recommendations import verify_recommendations

HERE = Path(__file__).resolve().parent
BASE_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
MIN_AGE, MAX_AGE = 2, 10
MAX_ATTEMPTS = 3
KEY_NOTICE = (
    "A FoodData Central API key is required for live USDA searches. Get a free key at "
    "https://fdc.nal.usda.gov/api-key-signup."
)
KEY_PROMPT = "FoodData Central API key (input hidden): "
KEY_REQUIRED_ERROR = f"{KEY_NOTICE} Set MY_KEY in the environment for non-interactive runs."

OPENING = (
    "Welcome. This is a course demonstration, not a medical service. It suggests "
    "healthier swaps for a child's meal using AI and the Dietary Guidelines for "
    "Americans, 2025-2030. It does not know about allergies or medical conditions, "
    "and it is not dietary advice."
)
AGE_PROMPT = f"How old is the child, in years ({MIN_AGE} to {MAX_AGE})? "
MEAL_PROMPT = "What does your child like to eat? List the foods, separated by commas: "


def ensure_fdc_api_key():
    if os.environ.get("MC_FDC", "").lower() == "stub":
        return

    api_key = os.environ.get("MY_KEY", "").strip()
    if api_key:
        os.environ["MY_KEY"] = api_key
        return

    if not sys.stdin.isatty():
        raise RuntimeError(KEY_REQUIRED_ERROR)

    print(KEY_NOTICE)
    try:
        api_key = getpass.getpass(KEY_PROMPT).strip()
    except (EOFError, KeyboardInterrupt):
        raise RuntimeError("No FoodData Central API key was provided.") from None
    if not api_key:
        raise RuntimeError("No FoodData Central API key was provided.")
    os.environ["MY_KEY"] = api_key


def fdc_search(query):
    """Atomic protocol: USDA FoodData Central, Food Search (GET /foods/search).

    The same call as tests/test_fdc_search.py, with pageSize 1. Set MC_FDC=stub
    to read canned responses from tests/data/fdc_stub.json instead.
    """
    if os.environ.get("MC_FDC", "").lower() == "stub":
        stub = json.loads((HERE / "tests" / "data" / "fdc_stub.json").read_text(encoding="utf-8"))
        for keyword, response in stub["by_keyword"].items():
            if keyword in query.lower():
                return response
        return stub["default"]
    api_key = os.environ.get("MY_KEY")
    if not api_key:
        raise RuntimeError(KEY_REQUIRED_ERROR)
    params = {"api_key": api_key, "query": query, "pageSize": 1}
    response = requests.get(BASE_URL, params=params, timeout=30)
    response.raise_for_status()
    return response.json()


def ask_age():
    while True:
        reply = input(AGE_PROMPT).strip()
        if reply.isdigit() and MIN_AGE <= int(reply) <= MAX_AGE:
            return int(reply)
        print(f"This demonstration only supports ages {MIN_AGE} to {MAX_AGE}.")


def run():
    print(OPENING)
    ensure_fdc_api_key()
    guidelines_file = json.loads((HERE / "data" / "dietary_guidelines.json").read_text(encoding="utf-8"))
    source, guidelines = guidelines_file["source"], guidelines_file["guidelines"]

    age = ask_age()
    meal_text = input(MEAL_PROMPT)

    try:
        items = identify_components(meal_text)
    except ValueError:
        print("We could not find any foods in that description. Please list foods separated by commas.")
        return 1
    print("We understood these foods: " + ", ".join(items))

    nutrients = {}
    for item in items:
        try:
            nutrients[item] = summarize_nutrients(fdc_search(item))
        except requests.RequestException:
            nutrients[item] = None
        if nutrients[item] is None:
            print(f"(No nutrient data found for {item}.)")

    retrieved = retrieve_guidelines(items, nutrients, age, guidelines)

    verified, feedback = [], None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            suggestions = suggest_alternatives(age, items, nutrients, retrieved, feedback)
        except ValueError:
            feedback = ["Your last reply was not in the required JSON form."]
            continue
        accepted, rejected = verify_recommendations(suggestions, items, retrieved)
        done = {v["original"].lower() for v in verified}
        verified += [a for a in accepted if a["original"].lower() not in done]
        if not rejected:
            break
        feedback = [r["why"] for r in rejected]

    print()
    print(render_recommendations(items, verified, retrieved, source))
    return 0


def main():
    try:
        sys.exit(run())
    except RuntimeError as error:
        print(error)
        sys.exit(1)


if __name__ == "__main__":
    main()
