#!/usr/bin/env python3
"""
Cooking Nexus cookbook parser v2

Tailored for:
    Practical Cooking and Serving
    Janet McKenzie Hill (1919)

Purpose:
    Convert OCR/plain-text extraction of the book into conservative,
    structured JSON suitable for Cooking Nexus recipe import.

Key v2 changes:
    - Strong chapter/part/section boundary detection.
    - Better OCR cleanup for titles and ingredient text.
    - Stricter ingredient validation to reject obvious OCR garbage.
    - Separates high-confidence output from review output.
    - Preserves source page and raw text for auditing.
    - Does NOT invent missing quantities, times, dietary tags, or costs.

Usage:
    python -m app.parse_practical_cooking_v2 \
        data/cookbooks/practical_cooking.txt

Optional:
    python -m app.parse_practical_cooking_v2 \
        data/cookbooks/practical_cooking.txt \
        data/cookbooks/practical_cooking.json \
        --review-output data/cookbooks/practical_cooking_review.json
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Iterable

BOOK_TITLE = "Practical Cooking and Serving"
BOOK_AUTHOR = "Janet McKenzie Hill"
BOOK_YEAR = 1919

# This extraction is recipe-heavy in Part II. Part III becomes menus / reference
# material. Keeping the range conservative greatly reduces false positives.
RECIPE_PDF_PAGE_START = 67
RECIPE_PDF_PAGE_END = 703

# ---------------------------------------------------------------------------
# OCR / text normalization
# ---------------------------------------------------------------------------

OCR_WORD_FIXES = {
    # Common OCR substitutions seen in this exact extraction.
    "floiu": "flour",
    "floiu:": "flour",
    "mOk": "milk",
    "mok": "milk",
    "mUk": "milk",
    "mUk.": "milk",
    "eqq": "egg",
    "egq": "egg",
    "eqg": "egg",
    "eqgs": "eggs",
    "eqa": "egg",
    "noqq": "nog",
    "noqg": "nog",
    "bakinq": "baking",
    "cookinq": "cooking",
    "commeal": "cornmeal",
    "jmce": "juice",
    "jtiice": "juice",
    "daret": "claret",
    "tiie": "the",
    "imtil": "until",
    "usmg": "using",
    "txim": "turn",
    "tiun": "turn",
    "roimds": "rounds",
    "pimch": "punch",
    "stifl": "stiff",
    "weU": "well",
    "seaisonings": "seasonings",
    "pufiy": "puffy",
    "saut6": "saute",
    "HoUandaise": "Hollandaise",
    "consomm6": "consomme",
    "boUed": "boiled",
    "vinegai": "vinegar",
    "ApoUinaris": "Apollinaris",
    "spoonfiJds": "spoonfuls",
    "piuree": "puree",
    "tablespoonfub": "tablespoonfuls",
    "tablespoonftils": "tablespoonfuls",
    "tablespoonf ul": "tablespoonful",
    "teaspoonf ul": "teaspoonful",
    "hard-htoiled": "hard-boiled",
    "wellbeaten": "well-beaten",
    "baking-powder": "baking powder",
}

TITLE_FIXES = {
    "Eqq": "Egg",
    "Egq": "Egg",
    "Eqg": "Egg",
    "Eqgs": "Eggs",
    "Eqa": "Egg",
    "Egos": "Eggs",
    "Noqq": "Nog",
    "Noqg": "Nog",
    "Bakinq": "Baking",
    "Cookinq": "Cooking",
    "F^Ish": "Fish",
    "Crfeiwe": "Creme",
    "Qrape": "Grape",
    "Qreen": "Green",
    "C0Ns0Mm6": "Consomme",
    "Beep": "Beef",
    "Sponqb": "Sponge",
    "Qratin": "Gratin",
    "Stockbridqe": "Stockbridge",
}


def normalize_space(value: str) -> str:
    value = value.replace("\u00ad", "")
    return re.sub(r"\s+", " ", value).strip()


def repair_linebreak_hyphenation(text: str) -> str:
    # OCR often makes "table-\n spoonful". Join only lower-case continuations.
    return re.sub(r"([A-Za-z])-[ \t]*\n[ \t]*([a-z])", r"\1\2", text)


def apply_ocr_fixes(value: str) -> str:
    for bad, good in OCR_WORD_FIXES.items():
        value = re.sub(rf"\b{re.escape(bad)}\b", good, value, flags=re.I)
    return value


def normalize_title(value: str) -> str:
    value = normalize_space(value)
    value = re.sub(r"^[*•\-\s]+", "", value)
    value = re.sub(r"\s+\d{1,3}$", "", value)  # running page number
    return value.strip(" .")


def pretty_title(value: str) -> str:
    value = apply_ocr_fixes(normalize_title(value)).title()
    for bad, good in TITLE_FIXES.items():
        value = re.sub(rf"\b{re.escape(bad)}\b", good, value)
    value = re.sub(r"\s+", " ", value).strip()
    value = re.sub(r",?\s+No\.?$", "", value, flags=re.I)
    return value


# ---------------------------------------------------------------------------
# Structural detection
# ---------------------------------------------------------------------------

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
    "SUGGESTIONS FOR",
    "HOW TO SELECT",
    "HOW TO BUY",
    "HOW TO CLEAN",
    "HOW TO PREPARE",
    "HOW TO COOK",
    "GENERAL RULES",
    "GENERAL DIRECTIONS",
)

HARD_BOUNDARY_RE = re.compile(
    r"^(?:"
    r"PART\s+[IVXLCDM]+\b|"
    r"CHAPTER\s+[IVXLCDM0-9A-Z]+\b|"
    r"CONTENTS\b|"
    r"LIST\s+OF\s+ILLUSTRATIONS\b|"
    r"INDEX\b|"
    r"MENU\b|"
    r"MENUS\s+FOR\b|"
    r"PRACTICAL\s+COOKING\s+AND\s+SERVING\b"
    r")",
    re.I,
)

# Illustration captions were OCR-interleaved into several recipe paragraphs.
# Example: "...pressing out all the juice; STUFFED EGGS FOR PICNICS.
# (See page 61.)".  Cut the recipe before such captions.
ILLUSTRATION_INTRUSION_RE = re.compile(
    r"(?:^|[;.!?]\s+)"
    r"(?P<caption>[A-Z][A-Z0-9 '&,.:()\-]{5,})"
    r"\s*\(\s*See\s+page[s]?\b",
)


def cut_inline_intrusions(value: str) -> str:
    match = ILLUSTRATION_INTRUSION_RE.search(value)
    if match:
        value = value[: match.start()]

    # Defensive cut for structural text that was merged onto the same OCR line.
    structural = re.search(
        r"(?:^|[.!?]\s+)"
        r"(?:CHAPTER\s+[IVXLCDM0-9A-Z]+|PART\s+[IVXLCDM]+|"
        r"LIST OF ILLUSTRATIONS|CONTENTS)\b",
        value,
        flags=re.I,
    )
    if structural:
        value = value[: structural.start()]

    return normalize_space(value)

# Major explanatory headings that should stop a preceding recipe even if they
# look like all-caps recipe titles to a naive parser.
NON_RECIPE_SECTION_PREFIXES = (
    "THE ",
    "HOW ",
    "GENERAL ",
    "COOKING OF ",
    "SELECTION ",
    "PREPARATION ",
    "CARE OF ",
    "SERVING OF ",
    "REGARDING ",
)


def is_hard_boundary(line: str) -> bool:
    line = normalize_title(line)
    if not line:
        return False
    if HARD_BOUNDARY_RE.match(line):
        return True
    return False


def looks_like_recipe_heading(line: str) -> bool:
    title = normalize_title(line)

    if len(title) < 4 or len(title) > 100:
        return False

    if is_hard_boundary(title):
        return False

    if title.startswith(("TABLE ", "FIGURE ", "FACING PAGE", "FACING FACE")):
        return False

    if re.search(r"\(\s*See\s+page", title, flags=re.I):
        return False

    if title.startswith(("COOKING ", "TO COOK ", "TO PREPARE ", "TO SELECT ")):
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

    # Very long explanatory all-caps headings are usually sections, not dishes.
    words = title.split()
    if len(words) > 12:
        return False

    if title.startswith(NON_RECIPE_SECTION_PREFIXES) and len(words) > 5:
        return False

    return True


def clean_book_lines(raw_text: str):
    raw_text = repair_linebreak_hyphenation(raw_text)

    rows: list[tuple[int | None, str]] = []
    current_page: int | None = None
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

        # The first line after a marker is often a running header such as
        # "382 PRACTICAL COOKING AND SERVING" or "DEVIL'S FOOD 407".
        if first_nonempty_after_page_marker:
            first_nonempty_after_page_marker = False
            if "PRACTICAL COOKING" in line:
                continue
            if re.match(r"^\d{1,3}\s+", line):
                continue
            if re.search(r"\s+\d{1,3}$", line) and len(line.split()) <= 8:
                # Keep obvious recipe headings, but drop obvious running headers.
                candidate = re.sub(r"\s+\d{1,3}$", "", line)
                if not looks_like_recipe_heading(candidate):
                    continue
                line = candidate

        rows.append((current_page, line))

    return rows


def part_two_only(rows):
    pages = [p for p, _ in rows if p is not None]
    if pages and max(pages) >= RECIPE_PDF_PAGE_END:
        return [
            (page, line)
            for page, line in rows
            if page is None
            or RECIPE_PDF_PAGE_START <= page < RECIPE_PDF_PAGE_END
        ]
    return rows


# ---------------------------------------------------------------------------
# Recipe signals
# ---------------------------------------------------------------------------

RECIPE_VERB_RE = re.compile(
    r"\b(?:add|arrange|bake|beat|blend|boil|broil|brown|chill|chop|combine|"
    r"cook|cool|cream|cut|drain|dress|fold|fry|garnish|grate|heat|knead|"
    r"melt|mix|pare|peel|poach|pour|press|rinse|roast|roll|scald|season|"
    r"serve|sift|simmer|slice|soak|spread|sprinkle|stir|strain|turn|wash|"
    r"whip|line|remove|set|place|fill)\b",
    re.I,
)

QTY = (
    r"(?:\d+(?:\s*/\s*\d+)?|one|two|three|four|five|six|seven|eight|nine|"
    r"ten|eleven|twelve|half|quarter|fourth|third|a|an|i|j|f|s|§|\^)"
)

UNITS = (
    r"(?:cups?|cupfuls?|tablespoonfuls?|tablespoons?|teaspoonfuls?|teaspoons?|"
    r"pounds?|ounces?|pints?|quarts?|gills?|wine-?glasses?|glasses?|cans?|"
    r"packages?|bottles?|jars?|pecks?|gallons?)"
)

COUNT_NOUNS = (
    r"(?:eggs?|apples?|lemons?|oranges?|potatoes?|onions?|cloves?|bananas?|"
    r"tomatoes?|peaches?|pears?|figs?|dates?|carrots?|beets?|turnips?|"
    r"cucumbers?|beans?|berries?|pimentos?|peppers?|mushrooms?|oysters?|"
    r"bunch(?:es)?|heads?|stalks?|slices?|sprigs?)"
)

MEASURE_RE = re.compile(rf"\b{QTY}\s+(?:{UNITS}|{COUNT_NOUNS})\b", re.I)

# Capture a measured phrase, but stop before the next measurement or sentence.
MEASURED_PHRASE_RE = re.compile(
    rf"\b{QTY}\s+{UNITS}\s+(?:of\s+)?"
    rf"(?P<name>.*?)"
    rf"(?=(?:\s+{QTY}\s+(?:{UNITS}|{COUNT_NOUNS})\b)|[.;]|$)",
    re.I,
)

COUNT_PHRASE_RE = re.compile(
    rf"\b{QTY}\s+(?P<name>{COUNT_NOUNS}(?:\s+of\s+[A-Za-z-]+)?)\b",
    re.I,
)

# These often appear as standalone ingredient-list items without a quantity.
SHORT_INGREDIENT_LINE_RE = re.compile(
    r"^(?:salt(?: and pepper)?|pepper|cayenne|toast|onion juice|"
    r"white sauce|cream sauce|chicken stock|mushrooms?|oysters?|"
    r"parsley|cress|mint leaves?|vanilla(?: extract)?|cinnamon|nutmeg|"
    r"cream|milk|butter|sugar|flour|water)$",
    re.I,
)

SUSPICIOUS_INGREDIENT_WORDS = {
    "gauge",
    "page",
    "pages",
    "minute",
    "minutes",
    "hour",
    "hours",
    "degree",
    "degrees",
    "illustration",
    "illustrations",
    "recipe",
    "recipes",
    "desired",
    "needed",
    "taste",
    "serve",
    "serving",
    "cook",
    "cooking",
    "bake",
    "boil",
    "stir",
    "mix",
    "add",
    "turn",
    "put",
    "pour",
    "let",
    "when",
    "until",
    "better",
    "into",
    "between",
    "for",
}

# Broad food-word validation. This intentionally favors precision over recall.
FOOD_WORDS = {
    "almond", "almonds", "anchovy", "apple", "apples", "apricot", "asparagus",
    "bacon", "banana", "bananas", "bean", "beans", "beef", "beet", "beets",
    "berries", "berry", "bread", "brandy", "broth", "butter", "buttermilk",
    "cabbage", "carrot", "carrots", "celery", "cheese", "cherries",
    "cherry", "chicken", "chocolate", "cider", "cinnamon", "claret", "cloves",
    "cocoa", "coffee", "corn", "cornmeal", "cream", "currant", "currants",
    "dates", "egg", "eggs", "fig", "figs", "fish", "flour", "garlic", "gelatine",
    "ginger", "grape", "grapes", "ham", "honey", "lamb", "lemon",
    "lemons", "lettuce", "lobster", "macaroni", "meat", "milk", "mint",
    "molasses", "mushroom", "mushrooms", "mustard", "nut", "nuts", "nutmeg",
    "oatmeal", "oil", "olive", "olives", "onion", "onions", "orange", "oranges",
    "oyster", "oysters", "parsley", "peach", "peaches", "pear", "pears", "peas",
    "pepper", "peppers", "pimentos", "pineapple", "pork", "potato", "potatoes",
    "raisin", "raisins", "raspberries", "raspberry", "rice", "rum", "salmon",
    "salt", "sauce", "sausage", "sherry", "spinach", "strawberries", "strawberry",
    "stock", "sugar", "syrup", "tea", "toast", "tomato", "tomatoes", "tongue",
    "turnip", "turnips", "vanilla", "veal", "vinegar", "walnut", "walnuts",
    "water", "wheat", "wine", "yeast",
}

# Multi-word pantry concepts worth preserving before falling back to individual
# food words.  Longer phrases are checked first.
CANONICAL_MULTIWORDS = (
    "cream of tartar",
    "baking powder",
    "powdered sugar",
    "granulated sugar",
    "brown sugar",
    "cider vinegar",
    "lemon juice",
    "orange juice",
    "pineapple juice",
    "chicken stock",
    "beef stock",
    "white stock",
    "white sauce",
    "cream sauce",
    "salt pork",
    "pea beans",
    "red currants",
    "olive oil",
    "vanilla extract",
    "cocoa powder",
    "sour milk",
    "sweet milk",
    "whole wheat flour",
    "wheat flour",
    "egg yolks",
    "egg whites",
)

DESCRIPTOR_PREFIX_RE = re.compile(
    r"^(?:(?:fresh|hot|cold|boiling|scalded|melted|sifted|powdered|granulated|"
    r"chopped|grated|fine|rich|soft|canned|cooked|boiled|warm|moist|"
    r"blanched|seeded|dry|thin|thick|sweet|freshly made)[,\s]+)+",
    re.I,
)


def split_recipe_candidates(rows):
    """Split by recipe headings, but stop early at hard structural boundaries."""
    headings: list[tuple[int, int | None, str]] = []

    for index, (page, line) in enumerate(rows):
        if looks_like_recipe_heading(line):
            headings.append((index, page, normalize_title(line)))

    heading_indices = {index: (page, title) for index, page, title in headings}
    candidates = []

    for n, (start_index, page, title) in enumerate(headings):
        next_heading_index = headings[n + 1][0] if n + 1 < len(headings) else len(rows)

        body_rows = []
        for i in range(start_index + 1, next_heading_index):
            _, line = rows[i]
            if is_hard_boundary(line):
                break
            body_rows.append(rows[i])

        body_lines = [line for _, line in body_rows]
        body = cut_inline_intrusions(normalize_space(" ".join(body_lines)))

        if not 35 <= len(body) <= 2200:
            continue

        # Captions inserted into text often leave a lower-case continuation.
        if body and body[0].islower():
            continue

        measurement_count = len(MEASURE_RE.findall(body))
        verb_count = len(RECIPE_VERB_RE.findall(body))

        if verb_count < 1:
            continue
        if measurement_count < 1 and verb_count < 2:
            continue
        if len(body) > 1500 and verb_count < 4:
            continue

        candidates.append(
            {
                "page": page,
                "title": title,
                "body": body,
                "body_lines": body_lines,
                "measurement_count": measurement_count,
                "cooking_verb_count": verb_count,
            }
        )

    return candidates


# ---------------------------------------------------------------------------
# Ingredient extraction
# ---------------------------------------------------------------------------


def strip_measurement_leakage(value: str) -> str:
    # If another quantity/unit leaked into the captured name, keep only what came
    # before it. Example: "French mustard, i cup of cold ham" -> "French mustard".
    value = re.split(rf"\s+{QTY}\s+(?:{UNITS}|{COUNT_NOUNS})\b", value, maxsplit=1, flags=re.I)[0]
    return value


def clean_ingredient(value: str) -> str:
    value = apply_ocr_fixes(normalize_space(value))
    value = strip_measurement_leakage(value)
    value = re.sub(r"\([^)]*\)", "", value)
    value = value.strip(" ,.;:-\"'")

    # Remove preparation adjectives first so "warm, boiled rice" becomes "rice"
    # instead of being mistaken for an instruction beginning with "boiled".
    previous = None
    while value != previous:
        previous = value
        value = DESCRIPTOR_PREFIX_RE.sub("", value).strip(" ,.;:-")

    # Stop when an actual instruction / prose tail begins.
    value = re.split(
        r"\b(?:and\s+stir|then|add(?:ed|ing)?|mix(?:ed|ing)?|beat(?:en|ing)?|"
        r"cook(?:ed|ing)?|bak(?:e|ed|ing)|serv(?:e|ed|ing)|put|pour(?:ed|ing)?|"
        r"turn(?:ed|ing)?|let|heat(?:ed|ing)?|boil(?:ed|ing)?|fry|fried|frying|"
        r"roast(?:ed|ing)?|chill(?:ed|ing)?|strain(?:ed|ing)?|cover(?:ed|ing)?|"
        r"spread(?:ing)?|sprinkle(?:d|ing)?)\b",
        value,
        maxsplit=1,
        flags=re.I,
    )[0]

    value = normalize_space(value).lower().strip(" ,.;:-\"'")

    # Remove obvious prose tails / OCR column leakage.
    value = re.split(
        r"\s+(?:in|into|on|upon|from)\s+(?:a|an|the)\s+",
        value,
        maxsplit=1,
        flags=re.I,
    )[0]
    value = re.split(
        r"\s+(?:may|can|should|will|would|could|if|when|which|that)\b",
        value,
        maxsplit=1,
        flags=re.I,
    )[0]

    value = re.split(
        r",\s*(?:shredded|chopped|grated|sliced|peeled|seeded|cut|melted|softened|"
        r"juice only|to taste|if desired|about|scant|level|sprinkled|garnish)\b",
        value,
        maxsplit=1,
        flags=re.I,
    )[0]

    value = re.sub(r"\s+freshly\s+made$", "", value, flags=re.I)
    value = re.sub(r"\s+(?:over|under|with|without|at|to|from)$", "", value, flags=re.I)
    value = re.sub(r"^[•*^§\-]*[ijf]\s+(?=[a-z])", "", value, flags=re.I)
    value = re.sub(r"\b(?:each|preferred|scant|level)\b.*$", "", value, flags=re.I)
    value = re.sub(r"(?:,?\s+)(?:and|or)$", "", value, flags=re.I)
    value = re.sub(r"^(?:the|better|and|or|of|for)\s+", "", value, flags=re.I)
    value = re.sub(r"\s+(?:for|between|into)$", "", value, flags=re.I)

    # Normalize a few presentation/preparation phrases to pantry-search concepts.
    value = re.sub(r"^(?:sprigs?\s+of\s+)?parsley$", "parsley", value, flags=re.I)
    value = re.sub(r"^slices?\s+of\s+bread$", "bread", value, flags=re.I)
    value = re.sub(r"^celery\s+leaves$", "celery", value, flags=re.I)
    value = re.sub(r"^mashed\s+potatoes$", "potatoes", value, flags=re.I)
    value = re.sub(r"^strong\s+tea\s+infusion$", "tea", value, flags=re.I)

    # A quoted/brand OCR prefix such as '"Dot" chocolate' should resolve to
    # chocolate; leaving the brand fragment harms pantry matching.
    value = re.sub(r'^dot["\']?\s+', "", value, flags=re.I)

    return normalize_space(value).strip(" ,.;:-\"'")


def ingredient_is_clean(value: str) -> bool:
    if not value or not 2 <= len(value) <= 50:
        return False

    if re.search(r"\d", value):
        return False

    words = re.findall(r"[a-zA-Z]+", value.lower())
    if not words or len(words) > 6:
        return False

    if value in {"juice", "syrup", "the juice of", "juice of", "and", "or"}:
        return False

    if '"' in value or "'" in value and len(value.split()) > 3:
        return False

    if value.endswith((" of", " and", " or", " the")):
        return False

    if any(word in SUSPICIOUS_INGREDIENT_WORDS for word in words):
        return False

    if re.search(rf"\b(?:{UNITS})\b", value, re.I):
        return False

    if RECIPE_VERB_RE.search(value):
        return False

    if not any(word in FOOD_WORDS for word in words):
        return False

    return True


def canonical_food_terms(value: str) -> list[str]:
    """Recover clean pantry concepts from a messy OCR phrase.

    When a phrase is already clean, keep it. If it contains multiple joined
    ingredients or prose, fall back to recognized multi-word / food terms.
    """
    value = clean_ingredient(value)
    if not value:
        return []

    # A short clean phrase is the most informative form.
    if (
        ingredient_is_clean(value)
        and len(value.split()) <= 4
        and not re.search(r"[,;/]", value)
        and not re.search(r"\b(?:and|or)\b", value, flags=re.I)
    ):
        return [value]

    lower = value.lower()
    terms: list[str] = []

    # Preserve useful multi-word pantry ingredients first.
    occupied = lower
    for phrase in sorted(CANONICAL_MULTIWORDS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(phrase)}\b", occupied):
            terms.append(phrase)
            occupied = re.sub(rf"\b{re.escape(phrase)}\b", " ", occupied)

    # Then recover remaining individual foods. Avoid generic words when a more
    # specific food is present (e.g. "lemon juice" was already captured above).
    tokens = re.findall(r"[a-zA-Z]+", occupied)
    for token in tokens:
        t = token.lower()
        if t in FOOD_WORDS and t not in {"juice", "sauce", "stock", "syrup"}:
            # Normalize a few plurals for better pantry matching.
            singular_map = {
                "eggs": "eggs",
                "lemons": "lemons",
                "oranges": "oranges",
                "tomatoes": "tomatoes",
                "potatoes": "potatoes",
                "onions": "onions",
                "beans": "beans",
                "berries": "berries",
                "mushrooms": "mushrooms",
                "oysters": "oysters",
                "raisins": "raisins",
                "currants": "currants",
            }
            t = singular_map.get(t, t)
            if t not in terms:
                terms.append(t)

    return [term for term in terms if ingredient_is_clean(term)]


def add_ingredient(found: list[str], value: str):
    for term in canonical_food_terms(value):
        if term not in found:
            found.append(term)


def extract_ingredients(candidate):
    body = apply_ocr_fixes(candidate["body"])
    found: list[str] = []

    # 1) Measured phrases from the entire recipe.
    for match in MEASURED_PHRASE_RE.finditer(body):
        phrase = match.group("name")

        # Split alternatives, but only when each side remains a plausible food.
        alternatives = re.split(r"\s*,?\s+or\s+", phrase, maxsplit=1, flags=re.I)
        for part in alternatives:
            add_ingredient(found, part)

    # 2) Counted food nouns (eggs, lemons, onions, etc.).
    for match in COUNT_PHRASE_RE.finditer(body):
        name = match.group("name")
        # "6 lemons" should search as lemons, not as "6 lemons".
        name = re.sub(rf"^{QTY}\s+", "", name, flags=re.I)
        add_ingredient(found, name)

    # 3) Short standalone ingredient-list lines before instructions begin.
    # This catches "Salt and pepper.", "Toast.", "Onion juice.", etc.
    for line in candidate.get("body_lines", []):
        fixed = apply_ocr_fixes(normalize_space(line)).strip(" .")
        if RECIPE_VERB_RE.search(fixed):
            # Once a line clearly becomes instructions, don't treat later prose
            # as ingredient-list material.
            break

        for part in re.split(r"\s{2,}|\.(?:\s+|$)", fixed):
            part = normalize_space(part).strip(" .")
            if SHORT_INGREDIENT_LINE_RE.fullmatch(part):
                add_ingredient(found, part)

    return [{"name": value} for value in found[:24]]


# ---------------------------------------------------------------------------
# Instructions / confidence
# ---------------------------------------------------------------------------


def clean_instruction_text(value: str) -> str:
    value = cut_inline_intrusions(apply_ocr_fixes(normalize_space(value)))
    # Hard safety cut: if a structural heading somehow leaked into body text,
    # discard everything from that heading onward.
    value = re.split(
        r"\b(?:CHAPTER\s+[IVXLCDM0-9A-Z]+|PART\s+[IVXLCDM]+|LIST OF ILLUSTRATIONS|CONTENTS)\b",
        value,
        maxsplit=1,
        flags=re.I,
    )[0]
    return normalize_space(value)


def extract_instruction_steps(candidate):
    body = clean_instruction_text(candidate["body"])
    if not body:
        return []

    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'])", body)
    steps = []

    for part in parts:
        part = normalize_space(part)
        if len(part) < 12:
            continue

        if is_hard_boundary(part):
            break

        # Bare ingredient-list fragments are not instructions.
        if MEASURE_RE.search(part) and not RECIPE_VERB_RE.search(part) and len(part) < 180:
            continue

        # Require at least one actual cooking/action signal for short steps.
        if len(part) < 120 and not RECIPE_VERB_RE.search(part):
            continue

        steps.append(part)

    if not steps and RECIPE_VERB_RE.search(body):
        steps = [body]

    if len(steps) > 12:
        grouped = []
        for i in range(0, len(steps), 2):
            grouped.append(" ".join(steps[i : i + 2]))
        steps = grouped[:12]

    return steps


def suspicious_title(title: str) -> bool:
    title_l = title.lower()
    bad = (
        "cooking fish in",
        "cooking of",
        "methods of",
        "regarding",
        "materials for",
        "utensils for",
        "general rule",
        "general directions",
        "how to",
        "selection of",
        "preparation of",
        "care of",
    )
    return any(x in title_l for x in bad)


def build_record(candidate):
    ingredients = extract_ingredients(candidate)
    instructions = extract_instruction_steps(candidate)
    title = pretty_title(candidate["title"])

    measurements = candidate["measurement_count"]
    verbs = candidate["cooking_verb_count"]

    # Conservative confidence model. High confidence requires useful searchable
    # ingredients plus usable instructions and a dish-like title.
    instruction_blob = " ".join(instructions)
    clean_boundaries = not re.search(
        r"\b(?:CHAPTER|PART|LIST OF ILLUSTRATIONS|CONTENTS)\b|\(\s*See\s+page",
        instruction_blob,
        flags=re.I,
    )

    if (
        not suspicious_title(title)
        and clean_boundaries
        and len(ingredients) >= 3
        and len(instructions) >= 1
        and measurements >= 2
        and verbs >= 1
    ):
        confidence = "high"
    elif (
        not suspicious_title(title)
        and len(ingredients) >= 1
        and len(instructions) >= 1
        and verbs >= 1
    ):
        confidence = "medium"
    else:
        confidence = "low"

    page = candidate["page"]

    return {
        "title": title,
        "description": (
            f"Recipe parsed from {BOOK_TITLE} by {BOOK_AUTHOR} ({BOOK_YEAR})"
            + (f", extracted PDF page {page}." if page else ".")
        ),
        "ingredients": ingredients,
        "instructions": instructions,
        "dietary_tags": [],
        "prep_time_minutes": None,
        "cost_band": None,
        "_source_book": BOOK_TITLE,
        "_source_author": BOOK_AUTHOR,
        "_source_year": BOOK_YEAR,
        "_source_page": page,
        "_parse_confidence": confidence,
        "_raw_text": clean_instruction_text(candidate["body"]),
    }


# ---------------------------------------------------------------------------
# Output validation / CLI
# ---------------------------------------------------------------------------


def dedupe_records(records: Iterable[dict]):
    output = []
    seen = set()

    for record in records:
        key = (record["title"].casefold(), record.get("_source_page"))
        if key in seen:
            continue
        seen.add(key)
        output.append(record)

    return output


def main():
    parser = argparse.ArgumentParser(
        description="Parse Practical Cooking and Serving into Cooking Nexus recipe JSON (v2)."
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
    rows = part_two_only(clean_book_lines(raw_text))
    candidates = split_recipe_candidates(rows)

    main_records = []
    review_records = []

    for candidate in candidates:
        record = build_record(candidate)
        confidence = record["_parse_confidence"]

        if confidence == "high" or (args.include_medium and confidence == "medium"):
            main_records.append(record)
        else:
            review_records.append(record)

    main_records = dedupe_records(main_records)
    review_records = dedupe_records(review_records)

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

    confidence_counts = {"high": 0, "medium": 0, "low": 0}
    for candidate in candidates:
        c = build_record(candidate)["_parse_confidence"]
        confidence_counts[c] += 1

    print(f"Candidate sections found: {len(candidates)}")
    print(f"High confidence:          {confidence_counts['high']}")
    print(f"Medium confidence:        {confidence_counts['medium']}")
    print(f"Low confidence:           {confidence_counts['low']}")
    print(f"Main recipes written:     {len(main_records)}")
    print(f"Needs review:             {len(review_records)}")
    print(f"Main output:              {output_path}")
    print(f"Review output:            {review_path}")


if __name__ == "__main__":
    main()
