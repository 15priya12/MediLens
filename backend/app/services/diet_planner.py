from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .lab_parser import STATUS_CRITICAL, STATUS_HIGH, STATUS_LOW, ParsedLabResult


DIET_DISCLAIMER = "Research/demo only. This diet chart is educational and must be reviewed by a clinician or registered dietitian."

CURATED_RECIPES = [
    {
        "title": "Spinach & chickpea curry",
        "url": "https://www.bbcgoodfood.com/recipes/spinach-chickpea-curry",
        "tags": ["vegetarian", "vegan", "iron", "fiber", "indian"],
    },
    {
        "title": "Chana masala with spinach",
        "url": "https://www.bbcgoodfood.com/recipes/chana-masala-spinach",
        "tags": ["vegetarian", "vegan", "gluten-free", "iron", "indian"],
    },
    {
        "title": "Tofu stir-fry",
        "url": "https://www.bbcgoodfood.com/recipes/tofu-stir-fry",
        "tags": ["vegetarian", "high protein", "low sugar"],
    },
    {
        "title": "Chickpea, tomato & spinach curry",
        "url": "https://www.bbcgoodfood.com/recipes/chickpea-tomato-spinach-curry",
        "tags": ["vegetarian", "vegan", "fiber", "indian"],
    },
    {
        "title": "Spinach & chickpea dhal",
        "url": "https://www.bbcgoodfood.com/recipes/spinach-chickpea-dahl",
        "tags": ["vegetarian", "vegan", "gluten-free", "iron", "indian"],
    },
    {
        "title": "Tofu, greens & cashew stir-fry",
        "url": "https://www.bbcgoodfood.com/recipes/tofu-greens-cashew-stir-fry",
        "tags": ["vegetarian", "high protein", "fiber"],
    },
]

DAY_TEMPLATES = [
    ("Moong dal chilla with mint chutney", "Spinach chickpea curry with brown rice", "Roasted chana and guava", "Tofu vegetable stir-fry with millet"),
    ("Vegetable oats upma with curd or soy curd", "Rajma salad bowl with cucumber and lemon", "Apple with peanut butter", "Palak dal with phulka"),
    ("Besan cheela with tomato salsa", "Chana masala with quinoa or brown rice", "Unsweetened yogurt with seeds", "Mixed vegetable khichdi"),
    ("Sprouts poha with peanuts", "Tofu tikka bowl with salad", "Carrot sticks with hummus", "Lentil soup with sauteed greens"),
    ("Ragi dosa with sambar", "Spinach dal, salad, and small rice portion", "Nuts and citrus fruit", "Paneer/tofu bhurji with vegetables"),
    ("Overnight oats with chia and berries", "Chickpea tomato spinach curry", "Buttermilk or soy milk", "Vegetable millet pulao with dal"),
    ("Idli with sambar", "High-fiber dal bowl with greens", "Fruit plus pumpkin seeds", "Light khichdi with cucumber salad"),
]


def generate_diet_plan(
    patient_name: str | None,
    lab_results: list[ParsedLabResult],
    restrictions: str,
    goals: str,
    model: str | None = None,
) -> tuple[str, str, str]:
    selected_model = model or os.getenv("OLLAMA_MODEL", "llama3.1")
    prompt = build_diet_prompt(patient_name, lab_results, restrictions, goals)
    ollama_text = _call_ollama(prompt, selected_model)
    if ollama_text:
        parsed = _extract_json_object(ollama_text)
        if parsed:
            return render_structured_plan(parsed), f"ollama:{selected_model}", json.dumps(parsed)
    structured = build_rule_based_plan(patient_name, lab_results, restrictions, goals)
    return render_structured_plan(structured), "rule-based-fallback", json.dumps(structured)


def build_diet_prompt(
    patient_name: str | None,
    lab_results: list[ParsedLabResult],
    restrictions: str,
    goals: str,
) -> str:
    lab_lines = "\n".join(
        f"- {lab.test_name}: {lab.value} {lab.unit or ''}, range {lab.reference_range or 'unknown'}, status {lab.status}"
        for lab in lab_results
    )
    return f"""
You are a healthcare nutrition assistant creating a cautious diet chart from lab-report findings.
Patient: {patient_name or "Unknown"}
Dietary restrictions: {restrictions or "None provided"}
Goals: {goals or "Improve diet quality while considering abnormal lab values"}

Lab values:
{lab_lines or "- No structured lab values were extracted."}

Return only valid JSON with this shape:
{{
  "title": "7-day meal plan for ...",
  "lab_priorities": ["..."],
  "foods_to_include": ["..."],
  "foods_to_limit": ["..."],
  "days": [
    {{"day": "Day 1", "breakfast": "...", "lunch": "...", "snack": "...", "dinner": "...", "why": "..."}}
  ],
  "recipes": [{{"title": "...", "url": "https://...", "why": "..."}}],
  "follow_up_notes": ["..."],
  "disclaimer": "{DIET_DISCLAIMER}"
}}

For each abnormal lab, explain which foods may support the deficiency or reduce risk, without claiming to cure it.
Create exactly 7 days. Use actual recipe URLs, not generic search URLs, when possible.
Do not diagnose. Do not prescribe medication. Mention that abnormal or critical lab values need clinician review.
""".strip()


def build_rule_based_plan(
    patient_name: str | None,
    lab_results: list[ParsedLabResult],
    restrictions: str,
    goals: str,
) -> dict:
    abnormal = [lab for lab in lab_results if lab.status in {STATUS_LOW, STATUS_HIGH, STATUS_CRITICAL}]
    prefer = ["vegetables", "whole grains", "lean protein", "unsweetened fluids"]
    limit = ["fried foods", "sugary drinks", "ultra-processed snacks"]
    notes: list[str] = []
    lab_priorities: list[str] = []
    recipes = select_recipes(restrictions, abnormal)

    for lab in abnormal:
        name = lab.test_name.lower()
        lab_priorities.append(f"{lab.test_name}: {lab.value:g} {lab.unit or ''} is {lab.status} against reference {lab.reference_range or 'unknown'}.")
        if "glucose" in name and lab.status in {STATUS_HIGH, STATUS_CRITICAL}:
            prefer.extend(["high-fiber meals", "low-glycemic carbohydrates"])
            limit.extend(["large refined-carb portions", "desserts"])
            notes.append("Elevated glucose: pair carbohydrates with protein/fiber and avoid sweet drinks.")
        if "hemoglobin" in name and lab.status == STATUS_LOW:
            prefer.extend(["iron-rich foods", "vitamin C with meals"])
            notes.append("Low hemoglobin: discuss iron studies with a clinician before supplementing.")
        if "vitamin d" in name and lab.status in {STATUS_LOW, STATUS_CRITICAL}:
            prefer.extend(["vitamin D fortified foods", "eggs or fortified plant milks if allowed"])
            notes.append("Low Vitamin D: food can help modestly, but sun exposure/supplement decisions need clinician guidance.")
        if "potassium" in name:
            notes.append("Potassium is abnormal: kidney status and medications matter, so diet changes need clinician review.")
        if "creatinine" in name and lab.status in {STATUS_HIGH, STATUS_CRITICAL}:
            limit.extend(["very high protein diets", "excess sodium"])
            notes.append("Creatinine is elevated: avoid aggressive high-protein dieting without medical guidance.")
        if "cholesterol" in name or "ldl" in name or "triglycer" in name:
            prefer.extend(["soluble fiber", "nuts/seeds in modest portions"])
            limit.extend(["trans fats", "excess saturated fat"])

    restrictions_text = restrictions or "None provided"
    goals_text = goals or "Support balanced nutrition based on the lab report."
    patient_text = patient_name or "the patient"
    days = [
        {
            "day": f"Day {index}",
            "breakfast": meals[0],
            "lunch": meals[1],
            "snack": meals[2],
            "dinner": meals[3],
            "why": "Balanced fiber, protein, and micronutrient-focused meals tailored to the selected restrictions.",
        }
        for index, meals in enumerate(DAY_TEMPLATES, start=1)
    ]
    return {
        "title": f"7-day meal plan for {patient_text}",
        "restrictions": restrictions_text,
        "goal": goals_text,
        "lab_priorities": lab_priorities or ["No abnormal lab values were detected in the extracted report."],
        "foods_to_include": list(dict.fromkeys(prefer)),
        "foods_to_limit": list(dict.fromkeys(limit)),
        "days": days,
        "recipes": recipes,
        "follow_up_notes": list(dict.fromkeys(notes)) or ["Review extracted abnormalities and the diet plan with a clinician or registered dietitian."],
        "disclaimer": DIET_DISCLAIMER,
    }


def render_structured_plan(plan: dict) -> str:
    lines = [f"# {plan.get('title', '7-day meal plan')}", ""]
    if plan.get("restrictions"):
        lines.append(f"Dietary restrictions considered: {plan['restrictions']}")
    if plan.get("goal"):
        lines.append(f"Goal: {plan['goal']}")
    lines.extend(["", "## Lab priorities"])
    lines.extend(f"- {item}" for item in plan.get("lab_priorities", []))
    lines.extend(["", "## Foods that may help"])
    lines.extend(f"- {item}" for item in plan.get("foods_to_include", []))
    lines.extend(["", "## Foods to avoid or limit"])
    lines.extend(f"- {item}" for item in plan.get("foods_to_limit", []))
    lines.extend(["", "## 7-day meal chart"])
    for day in plan.get("days", []):
        lines.extend(
            [
                f"### {day.get('day', 'Day')}",
                f"- Breakfast: {day.get('breakfast', '')}",
                f"- Lunch: {day.get('lunch', '')}",
                f"- Snack: {day.get('snack', '')}",
                f"- Dinner: {day.get('dinner', '')}",
                f"- Why: {day.get('why', '')}",
            ]
        )
    lines.extend(["", "## Actual recipes"])
    for recipe in plan.get("recipes", []):
        lines.append(f"- {recipe.get('title')}: {recipe.get('url')} ({recipe.get('why', 'Recipe reference')})")
    lines.extend(["", "## Follow-up notes"])
    lines.extend(f"- {note}" for note in plan.get("follow_up_notes", []))
    lines.extend(["", plan.get("disclaimer", DIET_DISCLAIMER)])
    return "\n".join(lines).strip()


def select_recipes(restrictions: str, abnormal: list[ParsedLabResult]) -> list[dict[str, str]]:
    wanted_tags = set(word.strip().lower() for word in restrictions.split(",") if word.strip())
    for lab in abnormal:
        name = lab.test_name.lower()
        if "vitamin d" in name:
            wanted_tags.add("high protein")
        if "hemoglobin" in name or "eosinophils" in name:
            wanted_tags.add("iron")
        if "glucose" in name:
            wanted_tags.add("low sugar")
    scored = []
    for recipe in CURATED_RECIPES:
        score = len(set(recipe["tags"]) & wanted_tags)
        scored.append((score, recipe))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "title": recipe["title"],
            "url": recipe["url"],
            "why": "Matches selected restrictions and lab-aware food priorities.",
        }
        for _, recipe in scored[:5]
    ]


def _call_ollama(prompt: str, model: str) -> str | None:
    url = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
    payload = json.dumps(
        {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.2},
        }
    ).encode("utf-8")
    request = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (TimeoutError, urllib.error.URLError, json.JSONDecodeError):
        return None
    return (data.get("response") or "").strip()


def _ensure_disclaimer(text: str) -> str:
    if DIET_DISCLAIMER in text:
        return text
    return f"{text.rstrip()}\n\n{DIET_DISCLAIMER}"


def _extract_json_object(text: str) -> dict | None:
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None
