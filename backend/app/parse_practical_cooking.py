#!/usr/bin/env python3
"""
Parser for:
Practical Cooking and Serving
Janet McKenzie Hill (1919)

Input:
    text extracted from the PDF, including lines such as:
    ===== PAGE 186 =====

Output:
    1) high-confidence recipe JSON suitable for Cooking Nexus import
    2) review JSON containing lower-confidence candidates

The parser is intentionally conservative. It does not invent recipe data.
"""

import argparse
import json
import re
from pathlib import Path

BOOK_TITLE = "Practical Cooking and Serving"
BOOK_AUTHOR = "Janet McKenzie Hill"
BOOK_YEAR = 1919

GENERIC_TITLE_PHRASES = (
    "AVERAGE COMPOSITION",
    "COMPOSITION OF",
    "MATERIALS FOR",
    "UTENSILS FOR",
    "REGARDING",
    "ACCOMPANIMENTS",
    "CARE OF",
    "SELECTION OF",
    "SERVICE OF",
    "GENERAL REMARKS",
    "PROPORTIONS OF",
    "TIME TABLE",
    "FOOD VALUE",
    "VARIETIES OF",
    "METHODS OF",
    "PREPARATION OF",
    "THE COOKING OF",
    "THE FIVE FOOD",
    "WHERE THESE",
    "ELEMENTARY PROCESSES",
    "TERMS USED",
    "RECIPES FOR",
)

RECIPE_VERB_RE = re.compile(
    r"\b(?:add|arrange|bake|beat|blend|boil|broil|brown|chill|chop|combine|"
    r"cook|cool|cream|cut|drain|dress|fold|fry|garnish|grate|heat|knead|"
    r"melt|mix|pare|peel|pour|press|rinse|roast|roll|scald|season|serve|"
    r"sift|simmer|slice|soak|spread|sprinkle|stir|strain|turn|wash|whip)\b",
    re.I,
)

QTY = (
    r"(?:\d+(?:\s*/\s*\d+)?|one|two|three|four|five|six|seven|eight|nine|"
    r"ten|twelve|half|quarter|a|an|i|j|f|§|\^)"
)

UNITS = (
    r"(?:cups?|cupfuls?|tablespoonfuls?|tablespoons?|teaspoonfuls?|teaspoons?|"
    r"pounds?|ounces?|pints?|quarts?|gills?|wine-?glasses?|glasses?|cans?|"
    r"packages?)"
)

MEASURE_RE = re.compile(
    rf"\b{QTY}\s+(?:{UNITS}|eggs?|apples?|lemons?|oranges?|potatoes?|"
    rf"onions?|cloves?|bananas?|tomatoes?|peaches?|pears?|figs?|dates?|"
    rf"carrots?|beets?|turnips?|cucumbers?|beans?|berries?|bunch(?:es)?|"
    rf"heads?|stalks?|slices?)\b",
    re.I,
)

MEASURED_INGREDIENT_RE = re.compile(
    rf"\b{QTY}\s+{UNITS}\s+(?:of\s+)?([^.;]+)",
    re.I,
)

COUNT_INGREDIENT_RE = re.compile(
    rf"\b{QTY}\s+("
    rf"(?:eggs?|apples?|lemons?|oranges?|potatoes?|onions?|cloves?|bananas?|"
    rf"tomatoes?|peaches?|pears?|figs?|dates?|carrots?|beets?|turnips?|"
    rf"cucumbers?|beans?|berries?|"
    rf"bunch(?:es)?\s+of\s+\w+|heads?\s+of\s+\w+)"
    rf")\b",
    re.I,
)

OCR_FIXES = {
    "floiu": "flour",
    "floiu:": "flour",
    "mOk": "milk",
    "mok": "milk",
    "mUk": "milk",
    "eqq": "egg",
    "egq": "egg",
    "commeal": "cornmeal",
    "baking-powder": "baking powder",
}


def normalize_space(value: str) -> str:
    value = value.replace("\u00ad", "")
    return re.sub(r"\s+", " ", value).strip()


def repair_linebreak_hyphenation(text: str) -> str:
    # Join words split by OCR at the end of a line:
    # "table-\n spoonful" -> "tablespoonful"
    return re.sub(r"([A-Za-z])-\s*\n\s*([a-z])", r"\1\2", text)


def normalize_title(value: str) -> str:
    value = normalize_space(value)
    value = re.sub(r"^[*•\-\s]+", "", value)
    # Printed page number sometimes appears at the end of a running header.
    value = re.sub(r"\s+\d{1,3}$", "", value)
    return value.strip(" .")


def pretty_title(value: str) -> str:
    # Keep title legible in the UI instead of ALL CAPS.
    value = normalize_title(value).title()
    value = value.replace("Eqq", "Egg")
    value = value.replace("Bakinq", "Baking")
    return value


def looks_like_recipe_heading(line: str) -> bool:
    title = normalize_title(line)

    if len(title) < 4 or len(title) > 100:
        return False

    if title.startswith(
        ("PART ", "CHAPTER ", "TABLE ", "FIGURE ", "LIST OF ", "CONTENTS", "MENU")
    ):
        return False

    if any(phrase in title for phrase in GENERIC_TITLE_PHRASES):
        return False

    letters = [c for c in title if c.isalpha()]
    if len(letters) < 4:
        return False

    uppercase_ratio = sum(c.isupper() for c in letters) / len(letters)
    if uppercase_ratio < 0.90:
        return False

    if sum(c.isdigit() for c in title) > 4:
        return False

    return True


def clean_book_lines(raw_text: str):
    raw_text = repair_linebreak_hyphenation(raw_text)

    rows = []
    current_page = None
    first_nonempty_after_page_marker = False

    for raw_line in raw_text.splitlines():
        line = normalize_space(raw_line)

        page_match = re.fullmatch(r"===== PAGE (\d+) =====", line)
        if page_match:
            current_page = int(page_match.group(1))
            first_nonempty_after_page_marker = True
            continue

        if not line:
            continue

        # Skip common running headers immediately after a page marker.
        if first_nonempty_after_page_marker:
            first_nonempty_after_page_marker = False
            if "PRACTICAL COOKING" in line or re.search(r"\b\d{1,3}$", line):
                continue

        rows.append((current_page, line))

    return rows


def part_two_only(rows):
    """
    This exact extracted edition begins the recipe-heavy Part II around PDF page 67
    and Part III around PDF page 703.
    """
    pages_present = [page for page, _ in rows if page is not None]

    if pages_present and max(pages_present) >= 703:
        return [
            (page, line)
            for page, line in rows
            if page is None or 67 <= page < 703
        ]

    # Fallback for a text copy that lost PDF page markers.
    return rows


def split_recipe_candidates(rows):
    headings = []

    for index, (page, line) in enumerate(rows):
        if looks_like_recipe_heading(line):
            headings.append((index, page, normalize_title(line)))

    candidates = []

    for number, (start_index, page, title) in enumerate(headings):
        end_index = (
            headings[number + 1][0]
            if number + 1 < len(headings)
            else len(rows)
        )

        body_lines = [line for _, line in rows[start_index + 1 : end_index]]
        body = normalize_space(" ".join(body_lines))

        if not 40 <= len(body) <= 2500:
            continue

        # A lower-case continuation immediately after an ALL-CAPS line often means
        # the ALL-CAPS text was an illustration caption inserted mid-recipe.
        if body and body[0].islower():
            continue

        measurement_count = len(MEASURE_RE.findall(body))
        cooking_verb_count = len(RECIPE_VERB_RE.findall(body))

        if cooking_verb_count < 1:
            continue

        if measurement_count < 1 and cooking_verb_count < 2:
            continue

        if len(body) > 1500 and cooking_verb_count < 4:
            continue

        candidates.append(
            {
                "page": page,
                "title": title,
                "body": body,
                "measurement_count": measurement_count,
                "cooking_verb_count": cooking_verb_count,
            }
        )

    return candidates


def repair_ocr_ingredient(value: str) -> str:
    for bad, good in OCR_FIXES.items():
        value = re.sub(rf"\b{re.escape(bad)}\b", good, value, flags=re.I)

    return value


def clean_ingredient(value: str) -> str:
    value = normalize_space(value)
    value = re.sub(r"\([^)]*\)", "", value)

    # Stop if OCR joined an ingredient phrase directly to an instruction.
    value = re.split(
        r"\b(?:and stir|then|add|mix|beat|cook|bake|serve|put|pour|turn|let)\b",
        value,
        maxsplit=1,
        flags=re.I,
    )[0]

    value = value.strip(" ,.-")

    value = re.sub(
        r"^(?:fresh|hot|cold|boiling|scalded|melted|sifted|powdered|"
        r"granulated|chopped|grated|fine|rich|soft)\s+",
        "",
        value,
        flags=re.I,
    )

    value = repair_ocr_ingredient(value)
    value = normalize_space(value).lower()

    value = re.sub(
        r"\b(?:each|about|preferred|scant|level)\b.*$",
        "",
        value,
        flags=re.I,
    ).strip(" ,.-")

    return value


def extract_ingredients(body: str):
    found = []

    for match in MEASURED_INGREDIENT_RE.finditer(body):
        ingredient = clean_ingredient(match.group(1))

        if not ingredient or len(ingredient) > 60:
            continue

        # "molasses or sugar" should be searchable as two possible ingredients.
        alternatives = re.split(r"\s+or\s+|,\s*or\s*", ingredient)

        for alternative in alternatives[:2]:
            alternative = clean_ingredient(alternative)
            if alternative:
                found.append(alternative)

    for match in COUNT_INGREDIENT_RE.finditer(body):
        ingredient = clean_ingredient(match.group(1))
        if ingredient:
            found.append(ingredient)

    # De-duplicate while preserving order.
    output = []
    seen = set()

    for ingredient in found:
        if not 2 <= len(ingredient) <= 60:
            continue

        if ingredient in seen:
            continue

        seen.add(ingredient)
        output.append({"name": ingredient})

    return output[:24]


def extract_instruction_steps(body: str):
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'])", body)
    steps = []

    for part in parts:
        part = normalize_space(part)

        if len(part) < 15:
            continue

        # Avoid turning a bare ingredient-list sentence into a cooking step.
        if (
            MEASURE_RE.search(part)
            and not RECIPE_VERB_RE.search(part)
            and len(part) < 180
        ):
            continue

        steps.append(part)

    if not steps:
        steps = [body]

    # Prevent a single historical recipe from producing dozens of tiny UI steps.
    if len(steps) > 12:
        grouped = []
        for index in range(0, len(steps), 2):
            grouped.append(" ".join(steps[index : index + 2]))
        steps = grouped[:12]

    return steps


def build_record(candidate):
    ingredients = extract_ingredients(candidate["body"])

    measurements = candidate["measurement_count"]
    verbs = candidate["cooking_verb_count"]

    if measurements >= 2 and verbs >= 2 and len(ingredients) >= 2:
        confidence = "high"
    elif measurements >= 1 and verbs >= 2 and len(ingredients) >= 1:
        confidence = "medium"
    else:
        confidence = "low"

    page = candidate["page"]

    return {
        "title": pretty_title(candidate["title"]),
        "description": (
            f"Recipe parsed from {BOOK_TITLE} by {BOOK_AUTHOR} ({BOOK_YEAR})"
            + (f", extracted PDF page {page}." if page else ".")
        ),
        "ingredients": ingredients,
        "instructions": extract_instruction_steps(candidate["body"]),
        "dietary_tags": [],
        "prep_time_minutes": None,
        "cost_band": None,

        # Metadata beginning with "_" is for review/debugging.
        # Your importer can ignore these fields.
        "_source_book": BOOK_TITLE,
        "_source_author": BOOK_AUTHOR,
        "_source_year": BOOK_YEAR,
        "_source_page": page,
        "_parse_confidence": confidence,
        "_raw_text": candidate["body"],
    }


def main():
    parser = argparse.ArgumentParser(
        description="Parse Practical Cooking and Serving into Cooking Nexus recipe JSON."
    )

    parser.add_argument("input_txt", help="Text extracted from the cookbook PDF")
    parser.add_argument(
        "output_json",
        nargs="?",
        default="data/cookbooks/practical_cooking.json",
        help="High-confidence recipe output JSON",
    )
    parser.add_argument(
        "--review-output",
        default="data/cookbooks/practical_cooking_review.json",
        help="Medium/low-confidence candidates for manual review",
    )
    parser.add_argument(
        "--include-medium",
        action="store_true",
        help="Also include medium-confidence recipes in the main output",
    )

    args = parser.parse_args()

    input_path = Path(args.input_txt)
    output_path = Path(args.output_json)
    review_path = Path(args.review_output)

    raw_text = input_path.read_text(encoding="utf-8", errors="replace")

    rows = clean_book_lines(raw_text)
    rows = part_two_only(rows)
    candidates = split_recipe_candidates(rows)

    main_records = []
    review_records = []

    for candidate in candidates:
        record = build_record(candidate)
        confidence = record["_parse_confidence"]

        if confidence == "high" or (
            args.include_medium and confidence == "medium"
        ):
            main_records.append(record)
        else:
            review_records.append(record)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    review_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_text(
        json.dumps(main_records, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    review_path.write_text(
        json.dumps(review_records, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Candidate sections found: {len(candidates)}")
    print(f"Main recipes written:     {len(main_records)}")
    print(f"Needs review:             {len(review_records)}")
    print(f"Main output:              {output_path}")
    print(f"Review output:            {review_path}")


if __name__ == "__main__":
    main()
