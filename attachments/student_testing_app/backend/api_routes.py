import json
from flask import Blueprint, request, jsonify, Response, send_file, current_app
from capture_output import capture_output, compare_outputs
from extract_starter_code import extract_starter_code
from models import db, Student, StudentAnswer, TestSummary, StudentFeedback, CodeQuestion, MCQQuestion, Session, StudentSelfAssessment
from algorithms.random_selector import RandomQuestionSelector
from algorithms.q_selector import QLearningQuestionSelector
from algorithms.pomdp_selector import POMDPQuestionSelector
from algorithms.bkt_selector import BKTQuestionSelector
from collections import Counter
from io import BytesIO
from sqlalchemy.orm.attributes import flag_modified
import pandas as pd
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash
import re
from ollama_client import query_ollama
from prompts import build_messages
from llm_context import build_task_context
import ast

selector_cache = {}
api_bp = Blueprint('api', __name__)
# [pk680sh] Názov modelu používaného pre adaptívne nápovedy aj interaktívny AI chat.
MODEL = "gpt-oss:20b"
# [pk680sh] História chatu je uložená v pamäti podľa session_id a po reštarte backendu sa vymaže.
history_store = {}

#Student model

#Code consatnts delta
MCQ_CORRECT_DELTA = 0.08
MCQ_INCORRECT_DELTA = -0.06
MCQ_DONT_KNOW_DELTA = -0.10

CODE_CORRECT_DELTA = 0.075
CODE_WRONG_OUTPUT_DELTA = -0.03
CODE_SYNTAX_ERROR_DELTA = -0.045
CODE_RUNTIME_ERROR_DELTA = -0.045
CODE_DONT_KNOW_DELTA = -0.06

CODE_ATTEMPT_ALPHA = 0.75
CODE_MIN_PENALTY_SCALE = 0.08
CODE_MIN_REWARD_SCALE = 0.12
CODE_AI_ASSIST_REWARD_DAMPING = 0.85


ACTIVE_CATEGORIES = [
    "Syntax",
    "Data Structures",
    "Functions and Advanced Concepts",
    "Object-Oriented Programming"
]

PREDTEST_QUESTIONS_PER_CATEGORY = 5
MAIN_TEST_TOTAL_QUESTIONS = 30


def _code_penalty_scale(attempt_number: int, alpha: float = CODE_ATTEMPT_ALPHA):
    attempt_number = max(1, int(attempt_number or 1))
    return max(CODE_MIN_PENALTY_SCALE, alpha ** (attempt_number - 1))


def _code_success_scale(attempt_number: int, alpha: float = 0.82):
    attempt_number = max(1, int(attempt_number or 1))
    return max(CODE_MIN_REWARD_SCALE, alpha ** (attempt_number - 1))

def _clamp_knowledge(value):
    return max(0.0, min(1.0, round(float(value), 4)))


def _default_category_model(initial_knowledge=0.5):
    return {
        "knowledge": _clamp_knowledge(initial_knowledge),
        "attempts": 0,
        "correct": 0,
        "incorrect": 0,
        "dont_know": 0,

        "mcq_total_time": 0,
        "mcq_count": 0,
        "mcq_avg_time": 0.0,

        "mcq_attempts": 0,
        "code_attempts": 0,
        "code_questions_solved": 0,
        "code_giveups": 0,
        "avg_attempts_to_solve": 0.0,

        "mcq_confidence": 0.0,
        "code_confidence": 0.0,

        "recent_outcomes": [],
        "error_history": [],

        "syntax_errors": 0,
        "runtime_errors": 0,
        "wrong_outputs": 0,
        "code_dont_know": 0,
    }

def _build_student_model(categories, initial_knowledge=0.5):
    return {
        category: _default_category_model(initial_knowledge)
        for category in categories
    }


def _ensure_student_model(state, categories):
    student_model = state.get("student_model") or {}

    for category in categories:
        base = _default_category_model(0.5)
        existing = student_model.get(category) or {}
        base.update(existing)
        base["knowledge"] = _clamp_knowledge(base.get("knowledge", 0.5))
        student_model[category] = base

    state["student_model"] = student_model
    return student_model

def _apply_recent_outcomes_trend(change, recent_outcomes):
    good_outcomes = {"mcq_correct", "code_correct"}
    bad_outcomes = {"mcq_incorrect", "mcq_dont_know", "syntax_error", "runtime_error", "wrong_output", "dont_know"}

    if len(recent_outcomes) >= 3:
        last3 = recent_outcomes[-3:]
        if all(x in good_outcomes for x in last3):
            change += 0.01
        elif all(x in bad_outcomes for x in last3):
            change -= 0.01

    return change

def _apply_confidence_damping(change, confidence):
    return change * (1.0 - 0.5 * confidence)

def _update_confidence_and_recent(cat, outcome, source):
    recent = cat.get("recent_outcomes", [])
    recent.append(outcome)
    cat["recent_outcomes"] = recent[-5:]

    if source == "mcq":
        cat["mcq_confidence"] = _clamp_knowledge(min(1.0, cat.get("mcq_attempts", 0) / 8.0))
    elif source == "code":
        closed_code_questions = cat.get("code_questions_solved", 0) + cat.get("code_giveups", 0)
        cat["code_confidence"] = _clamp_knowledge(min(1.0, closed_code_questions / 8.0))

def _classify_code_error(error_text):
    text = (error_text or "").strip()
    if not text:
        return None

    syntax_markers = [
        "SyntaxError",
        "IndentationError",
        "TabError",
        "unexpected indent",
        "expected an indented block",
        "invalid syntax",
        "unindent does not match"
    ]

    lowered = text.lower()
    for marker in syntax_markers:
        if marker.lower() in lowered:
            return "syntax_error"

    return "runtime_error"


def _normalize_ai_feedback(text):
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


def _ai_marks_solution_correct(feedback_text):
    normalized = _normalize_ai_feedback(feedback_text)
    alnum_only = re.sub(r"[^a-z0-9\s]", " ", normalized)
    alnum_only = re.sub(r"\s+", " ", alnum_only).strip()
    return "everything is correct good job" in alnum_only


def _evaluate_code_with_ai(question, student_code, student_output):
    # [pk680sh] Vytvorí sa rovnaký kontext ako pre chat, ale model sa požiada o hodnotiacu spätnú väzbu. (nebolo pouzite v finalnej verzii)
    output_format_hint = _build_output_format_hint(question)

    current_task = build_task_context(
        question=question,
        student_code=student_code,
        student_output=student_output,
        output_format_hint=output_format_hint,
        visible_input=_build_llm_input_summary(question.input_data, question.output, question.instruction)
    )
    messages = build_messages(
        current_task,
        "The student is submitting a solution for evaluation."
    )
    return query_ollama(MODEL, messages)


def _update_mcq_student_model(state, category, is_correct, selected_option, response_time_ms=None):
    student_model = _ensure_student_model(state, state.get("categories") or [category])
    cat = student_model.setdefault(category, _default_category_model(0.5))

    cat["attempts"] += 1
    cat["mcq_attempts"] += 1

    try:
        response_time_ms = int(response_time_ms) if response_time_ms is not None else None
    except (TypeError, ValueError):
        response_time_ms = None

    response_time_seconds = None
    if response_time_ms is not None and response_time_ms >= 0:
        response_time_seconds = round(response_time_ms / 1000.0, 2)
        cat["mcq_total_time"] += response_time_seconds
        cat["mcq_count"] += 1
        cat["mcq_avg_time"] = round(cat["mcq_total_time"] / cat["mcq_count"], 2)

    if selected_option == "E":
        cat["dont_know"] += 1
        outcome = "mcq_dont_know"
        base_change = MCQ_DONT_KNOW_DELTA

    elif is_correct:
        cat["correct"] += 1
        outcome = "mcq_correct"
        base_change = MCQ_CORRECT_DELTA

        if response_time_seconds is not None:
            if response_time_seconds < 10:
                base_change += 0.01
            elif response_time_seconds > 15:
                base_change -= 0.01

    else:
        cat["incorrect"] += 1
        outcome = "mcq_incorrect"
        base_change = MCQ_INCORRECT_DELTA

    recent_before = cat.get("recent_outcomes", [])
    change = _apply_recent_outcomes_trend(base_change, recent_before)
    change = _apply_confidence_damping(change, cat.get("mcq_confidence", 0.0))

    cat["knowledge"] = _clamp_knowledge(cat["knowledge"] + change)

    _update_confidence_and_recent(cat, outcome, "mcq")

    state["student_model"] = student_model
    return cat


def _update_code_student_model(state, category, outcome, attempt_number=1, ai_used=False):
    student_model = _ensure_student_model(state, state.get("categories") or [category])
    cat = student_model.setdefault(category, _default_category_model(0.5))

    attempt_number = max(1, int(attempt_number or 1))

    cat["attempts"] += 1
    cat["code_attempts"] += 1

    if outcome == "correct":
        cat["correct"] += 1
        cat["code_questions_solved"] += 1

        solved_count = cat["code_questions_solved"]
        previous_avg = float(cat.get("avg_attempts_to_solve", 0.0))
        cat["avg_attempts_to_solve"] = round(
            ((previous_avg * (solved_count - 1)) + attempt_number) / solved_count,
            2
        )

        base_change = CODE_CORRECT_DELTA * _code_success_scale(attempt_number)
        if ai_used:
            base_change *= CODE_AI_ASSIST_REWARD_DAMPING

        recent_outcome = "code_correct"

    elif outcome == "dont_know":
        cat["dont_know"] += 1
        cat["code_dont_know"] += 1
        cat["code_giveups"] += 1
        base_change = CODE_DONT_KNOW_DELTA
        recent_outcome = "dont_know"
        cat["error_history"].append({
            "type": "dont_know",
            "attempt": attempt_number
        })

    elif outcome == "syntax_error":
        cat["incorrect"] += 1
        cat["syntax_errors"] += 1
        base_change = CODE_SYNTAX_ERROR_DELTA * _code_penalty_scale(attempt_number)
        recent_outcome = "syntax_error"
        cat["error_history"].append({
            "type": "syntax_error",
            "attempt": attempt_number
        })

    elif outcome == "runtime_error":
        cat["incorrect"] += 1
        cat["runtime_errors"] += 1
        base_change = CODE_RUNTIME_ERROR_DELTA * _code_penalty_scale(attempt_number)
        recent_outcome = "runtime_error"
        cat["error_history"].append({
            "type": "runtime_error",
            "attempt": attempt_number
        })

    else:
        cat["incorrect"] += 1
        cat["wrong_outputs"] += 1
        base_change = CODE_WRONG_OUTPUT_DELTA * _code_penalty_scale(attempt_number)
        recent_outcome = "wrong_output"
        cat["error_history"].append({
            "type": "wrong_output",
            "attempt": attempt_number
        })

    recent_before = cat.get("recent_outcomes", [])
    change = _apply_recent_outcomes_trend(base_change, recent_before)
    change = _apply_confidence_damping(change, cat.get("code_confidence", 0.0))

    cat["knowledge"] = _clamp_knowledge(cat["knowledge"] + change)

    _update_confidence_and_recent(cat, recent_outcome, "code")

    state["student_model"] = student_model
    return cat

def _pick_algorithm_for_student(student_id: int) -> str:
    mod = student_id % 4
    if mod == 1:
        return "random"
    elif mod == 2:
        return "q_learning"
    elif mod == 3:
        return "pomdp"
    else:
        return "bkt"
INPUT_LINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*[:=]\s*(.+)$")


def _extract_function_params(code_text):
    try:
        tree = ast.parse(code_text or "")
    except Exception:
        return []

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            return [arg.arg for arg in node.args.args]

    return []


def _split_top_level_commas(text):
    parts = []
    current = []
    depth_paren = 0
    depth_bracket = 0
    depth_brace = 0
    in_string = False
    string_char = ""
    escape = False

    for ch in str(text):
        if in_string:
            current.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == string_char:
                in_string = False
            continue

        if ch in ("'", '"'):
            in_string = True
            string_char = ch
            current.append(ch)
            continue

        if ch == "(":
            depth_paren += 1
        elif ch == ")":
            depth_paren = max(0, depth_paren - 1)
        elif ch == "[":
            depth_bracket += 1
        elif ch == "]":
            depth_bracket = max(0, depth_bracket - 1)
        elif ch == "{":
            depth_brace += 1
        elif ch == "}":
            depth_brace = max(0, depth_brace - 1)

        if ch == "," and depth_paren == 0 and depth_bracket == 0 and depth_brace == 0:
            part = "".join(current).strip()
            if part:
                parts.append(part)
            current = []
            continue

        current.append(ch)

    tail = "".join(current).strip()
    if tail:
        parts.append(tail)

    return parts


def _normalize_input_chunks(input_data):
    chunks = []

    for raw_line in str(input_data or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue

        split_parts = _split_top_level_commas(line)

        if len(split_parts) > 1 and all(INPUT_LINE_RE.match(part) for part in split_parts):
            chunks.extend(split_parts)
        else:
            chunks.append(line)

    return chunks


def _split_named_input(input_data):
    pairs = []

    for chunk in _normalize_input_chunks(input_data):
        match = INPUT_LINE_RE.match(chunk)
        if not match:
            return []

        name = match.group(1).strip()
        raw_value = match.group(2).strip()
        pairs.append((name, raw_value))

    return pairs


def _split_labelled_literal_input(input_data):
    pairs = []

    for raw_line in str(input_data or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if ":" not in line:
            return []

        left, right = line.split(":", 1)
        label = left.strip()
        raw_value = right.strip()

        if not label or not raw_value:
            return []

        try:
            parsed_value = ast.literal_eval(raw_value)
        except Exception:
            return []

        pairs.append((label, raw_value, parsed_value))

    return pairs


def _sanitize_label_to_name(label, index):
    name = re.sub(r"[^A-Za-z0-9_]+", "_", str(label).strip().lower()).strip("_")
    if not name:
        name = f"value_{index + 1}"
    if name[0].isdigit():
        name = f"value_{index + 1}"
    return name


def _infer_visible_type(value):
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"

    if isinstance(value, list):
        if not value:
            return "list"
        inner = _infer_visible_type(value[0])
        return f"list[{inner}]"

    if isinstance(value, tuple):
        if not value:
            return "tuple"
        inner = _infer_visible_type(value[0])
        return f"tuple[{inner}]"

    if isinstance(value, dict):
        if not value:
            return "dict"
        first_key = next(iter(value.keys()))
        first_val = next(iter(value.values()))
        return f"dict[{_infer_visible_type(first_key)}, {_infer_visible_type(first_val)}]"

    return type(value).__name__

def _try_literal(text):
    try:
        return ast.literal_eval(str(text).strip())
    except Exception:
        return None

def _should_show_raw_format(input_data):
    """Ak vstup obsahuje riadok, ktorý nie je čistý Python literal
    alebo assignment s literal hodnotou, nechaj ho raw."""
    text = str(input_data or "").strip()
    if not text or text.lower() == "nan":
        return False

    for line in [l.strip() for l in text.splitlines() if l.strip()]:
        match = INPUT_LINE_RE.match(line)

        if match:
            raw_value = match.group(2).strip()
            if _try_literal(raw_value) is None:
                return True
        else:
            if _try_literal(line) is None:
                return True

    return False

def _split_top_level_colon(text):
    current = []
    depth_paren = 0
    depth_bracket = 0
    depth_brace = 0
    in_string = False
    string_char = ""
    escape = False

    for i, ch in enumerate(str(text)):
        if in_string:
            current.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == string_char:
                in_string = False
            continue

        if ch in ("'", '"'):
            in_string = True
            string_char = ch
            current.append(ch)
            continue

        if ch == "(":
            depth_paren += 1
        elif ch == ")":
            depth_paren = max(0, depth_paren - 1)
        elif ch == "[":
            depth_bracket += 1
        elif ch == "]":
            depth_bracket = max(0, depth_bracket - 1)
        elif ch == "{":
            depth_brace += 1
        elif ch == "}":
            depth_brace = max(0, depth_brace - 1)

        if ch == ":" and depth_paren == 0 and depth_bracket == 0 and depth_brace == 0:
            left = "".join(current).strip()
            right = str(text)[i + 1:].strip()
            return left, right

        current.append(ch)

    return None, None


def _parse_loose_value(text):
    text = str(text).strip()
    if not text:
        raise ValueError("Empty value")

    parsed = _try_literal(text)
    if parsed is not None:
        return parsed

    lower = text.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if lower in ("none", "null"):
        return None

    if re.fullmatch(r"[-+]?\d+", text):
        return int(text)

    if re.fullmatch(r"[-+]?(?:\d*\.\d+|\d+\.\d*)", text):
        return float(text)

    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1].strip()
        if not inner:
            return {}

        result = {}
        for part in _split_top_level_commas(inner):
            key_text, value_text = _split_top_level_colon(part)
            if key_text is None:
                raise ValueError("Invalid dict item")

            key = _parse_loose_value(key_text)
            value = _parse_loose_value(value_text)

            if not isinstance(key, (str, int, float, bool)):
                key = str(key)

            result[key] = value

        return result

    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []

        return [_parse_loose_value(part) for part in _split_top_level_commas(inner)]

    if text.startswith("(") and text.endswith(")"):
        inner = text[1:-1].strip()
        if not inner:
            return ()

        return tuple(_parse_loose_value(part) for part in _split_top_level_commas(inner))

    # fallback: nequoted text ber ako string
    return text

def _build_input_bindings(input_data, code_text="", instruction=""):
    params = _extract_function_params(code_text)

    named_pairs = _split_named_input(input_data)
    if named_pairs:
        bindings = []
        for name, raw_value in named_pairs:
            parsed_value = _try_literal(raw_value)
            normalized_raw_value = raw_value

            if parsed_value is None:
                try:
                    parsed_value = _parse_loose_value(raw_value)
                    normalized_raw_value = repr(parsed_value)
                except Exception:
                    parsed_value = None

            bindings.append((name, normalized_raw_value, parsed_value))
        return bindings

    labelled_pairs = _split_labelled_literal_input(input_data)
    if labelled_pairs:
        bindings = []
        if params and len(params) == len(labelled_pairs):
            names = params
        else:
            names = [_sanitize_label_to_name(label, i) for i, (label, _, _) in enumerate(labelled_pairs)]

        for i, (_, raw_value, parsed_value) in enumerate(labelled_pairs):
            bindings.append((names[i], raw_value, parsed_value))
        return bindings

    text = str(input_data or "").strip()
    if not text:
        return []

    try:
        parsed = ast.literal_eval(text)
    except Exception:
        return []

    # dict nechávame raw podľa tvojej požiadavky
    if isinstance(parsed, dict):
        return []

    # čistý list = jeden parameter
    if isinstance(parsed, list):
        name = params[0] if params else "items"
        return [(name, repr(parsed), parsed)]

    # tuple / viac hodnôt, napr. 3, "Hello"
    if isinstance(parsed, tuple):
        if params and len(params) == len(parsed):
            return [(params[i], repr(value), value) for i, value in enumerate(parsed)]
        return []

    # jednoduchá hodnota
    if isinstance(parsed, (str, int, float, bool)):
        name = params[0] if params else "value"
        return [(name, repr(parsed), parsed)]

    return []

def _format_visible_binding(name, parsed_value):
    if isinstance(parsed_value, dict):
        if not parsed_value:
            return f"{name}: dict"

        parts = []
        for key, value in parsed_value.items():
            parts.append(f"{key}: {_infer_visible_type(value)}")

        return f"{name}: dict{{{', '.join(parts)}}}"

    return f"{name}: {_infer_visible_type(parsed_value)}"

def _build_visible_input(input_data, code_text="", instruction=""):
    if _should_keep_raw_visible(input_data, instruction, code_text):
        return input_data

    if _should_show_raw_format(input_data):
        return input_data

    bindings = _build_input_bindings(input_data, code_text, instruction)

    if not bindings:
        return input_data

    lines = []
    for name, _, parsed_value in bindings:
        if parsed_value is None:
            lines.append(f"{name}: value already defined")
        else:
            lines.append(_format_visible_binding(name, parsed_value))

    return "\n".join(lines)

def _build_llm_input_summary(input_data, code_text="", instruction=""):
    """Return only non-secret input metadata for the chat prompt."""
    bindings = _build_input_bindings(input_data, code_text, instruction)

    if not bindings:
        return "Hidden from the student."

    lines = []
    for name, _, parsed_value in bindings:
        if parsed_value is None:
            lines.append(f"{name}: hidden value")
        else:
            lines.append(_format_visible_binding(name, parsed_value))

    return "\n".join(lines)

def _build_hidden_setup(input_data, code_text="", instruction=""):
    bindings = _build_input_bindings(input_data, code_text, instruction)

    if not bindings:
        return ""

    lines = []
    for name, raw_value, _ in bindings:
        lines.append(f"{name} = {raw_value}")
        alias = name[:1].lower() + name[1:] if name else name
        if alias != name:
            lines.append(f"{alias} = {name}")

    return "\n".join(lines)


def _build_output_format_hint(question):
    # [pk680sh] Očakávaný tvar výstupu sa odvodí z referenčného riešenia bez prezradenia presnej odpovede.
    hidden_setup = _build_hidden_setup(question.input_data, question.output, question.instruction)

    full_expected_code = question.output
    if hidden_setup:
        full_expected_code = f"{hidden_setup}\n\n{question.output}"

    expected_output, expected_error = capture_output(full_expected_code)
    if expected_error:
        return None

    parsed = None
    try:
        parsed = ast.literal_eval(str(expected_output).strip())
    except Exception:
        parsed = None

    if isinstance(parsed, list):
        if all(isinstance(x, str) for x in parsed):
            return "Print the result as a Python list of strings."
        if all(isinstance(x, int) for x in parsed):
            return "Print the result as a Python list of integers."
        return "Print the result as a Python list."

    if isinstance(parsed, tuple):
        return "Print the result as a Python tuple."

    if isinstance(parsed, dict):
        return "Print the result as a Python dictionary."

    if isinstance(parsed, str):
        return "Print the result as a string."

    if isinstance(parsed, (int, float)):
        return "Print the result as a single value."

    if "\n" in str(expected_output).strip():
        return "Print the result line by line."

    return "Print the result in standard Python output format."

def _should_keep_raw_visible(input_data, instruction="", code_text=""):
    text = str(input_data or "").strip()
    if not text:
        return False

    instr = (instruction or "").lower()
    parsed = _try_literal(text)

    edit_words = [
        "edit", "modify", "update", "change", "replace",
        "fix", "debug", "rewrite", "optimize", "correct", "repair"
    ]

    object_words = ["json", "object", "dictionary", "dict"]

    # 1. object/json/dict mutation task -> raw nechaj
    if any(word in instr for word in edit_words):
        if any(word in instr for word in object_words):
            return True

    # 2. viacriadkový kód na úpravu -> raw nechaj
    if "\n" in text:
        code_markers = ["print(", "for ", "while ", "if ", "def ", "class ", "return ", "="]
        if any(marker in text for marker in code_markers):
            if any(word in instr for word in edit_words):
                return True

    # 3. čistý dict literal + zadanie na úpravu -> raw nechaj
    if isinstance(parsed, dict) and any(word in instr for word in edit_words):
        return True

    # 4. informačné texty/range nechávaj raw
    lowered = text.lower()
    if any(marker in lowered for marker in ["start from", "go to", "up to", "from 0 to", "from 1 to", "from 2 to"]):
        return True

    return False

### Kontrola API stavu ###
@api_bp.route("/", methods=["GET"])
def home():
    return jsonify({"message": "API is running!"}), 200

@api_bp.route("/validate-access", methods=["POST"])
def validate_access():
    data = request.get_json() or {}
    password = (data.get("password") or "").strip()
    expected = (current_app.config.get("APP_ACCESS_CODE") or "").strip()

    if not expected:
        return jsonify({"ok": True}), 200

    if password == expected:
        return jsonify({"ok": True}), 200

    return jsonify({"ok": False, "error": "Incorrect password"}), 401

### Registrácia nového študenta ###
@api_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json()

    name = data.get("name")
    surname = data.get("surname")
    login = data.get("login")
    password = data.get("password")

    python_experience = data.get("python_experience")
    python_frequency = data.get("python_frequency")
    python_projects = data.get("python_projects")
    theory_vs_practice = data.get("theory_vs_practice")
    ai_usage = data.get("ai_usage")

    if not all([name, surname, login, password,
            python_experience, python_frequency,
            python_projects, theory_vs_practice, ai_usage]): 
        return jsonify({"error": "All fields are required"}), 400
    
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", login):
        return jsonify({"error": "Login can contain only letters, numbers, underscore, dot and hyphen."}), 400

    existing = Student.query.filter_by(login=login).first()
    if existing:
        return jsonify({"error": "Login already exists"}), 400

    hashed_password = generate_password_hash(password)

    student = Student(
        name=name,
        surname=surname,
        login=login,
        password_hash=hashed_password
    )

    db.session.add(student)
    db.session.flush()

    assessment = StudentSelfAssessment(
        student_id=student.id,
        python_experience=python_experience,
        python_frequency=python_frequency,
        python_projects=python_projects,
        theory_vs_practice=theory_vs_practice,
        ai_usage=ai_usage
    )

    db.session.add(assessment)
    db.session.commit()

    return jsonify({"id": student.id})

    #return jsonify({"id": student.id, "name": student.name, "login": student.login, "message": "Registration successful!"}), 201

### Prihlásenie študenta ###
@api_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json()

    login = data.get("login")
    password = data.get("password")

    if not login or not password:
        return jsonify({"error": "Login and password are required"}), 400
    
    student = Student.query.filter_by(login=login).first()
    
    if not student:
        return jsonify({"error": "Wrong login"}), 404
    
    if not check_password_hash(student.password_hash, password):
        return jsonify({"error": "Wrong password"}), 401

    # --- zisti stav testov ---
    predtest = (Session.query
        .filter_by(student_id=student.id, test_type="predtest")
        .order_by(Session.id.desc())
        .first())

    main = (Session.query
        .filter_by(student_id=student.id, test_type="main")
        .order_by(Session.id.desc())
        .first())

    # PRIORITA FLOW
    if predtest and predtest.status == "in_progress":
        redirect_to = "predtest"

    elif predtest and predtest.status == "finished":
        if main and main.status == "in_progress":
            redirect_to = "main"
        elif main and main.status == "finished":
            redirect_to = "analysis"
        else:
            redirect_to = "main"

    else:
        redirect_to = "predtest"

    return jsonify({
        "id": student.id,
        "redirect_to": redirect_to
    }), 200

def _get_active_main_session(student_id: int):
    return (Session.query
            .filter_by(student_id=student_id, test_type="main", status="in_progress")
            .order_by(Session.id.desc())
            .first())

def _get_active_predtest_session(student_id: int):
    return (Session.query
            .filter_by(student_id=student_id, test_type="predtest", status="in_progress")
            .order_by(Session.id.desc())
            .first())

def _get_latest_session(student_id: int, test_type: str):
    return (Session.query
            .filter_by(student_id=student_id, test_type=test_type)
            .order_by(Session.id.desc())
            .first())

def _build_main_test_session_name(student_id: int):
    previous_sessions = (
        Session.query
        .filter_by(student_id=student_id, test_type="main")
        .count()
    )
    return f"main-{previous_sessions + 1}"

def _serialize_mcq(q: MCQQuestion):
    return {
        "id": q.id,
        "question_type": "mcq",
        "instruction": q.question,
        "category": q.category,
        "subcategory": q.subcategory,
        "mcq": {
            "A": q.opt_a,
            "B": q.opt_b,
            "C": q.opt_c,
            "D": q.opt_d,
            "E": "I don't know"
        },
    }

@api_bp.route("/test/start", methods=["POST"])
def start_test():
    data = request.get_json() or {}
    student_id = data.get("student_id")

    if not student_id:
        return jsonify({"error": "Missing student_id"}), 400

    student_id = int(student_id)

    # 1) RESUME: ak existuje in_progress predtest session
    s = _get_active_predtest_session(student_id)
    if s:
        state = s.state or {}
        queue = state.get("question_queue", [])
        current_index = int(state.get("current_index", 0))

        questions = []
        for item in queue:
            qid = item.get("id")
            q = MCQQuestion.query.get(qid)
            if q:
                questions.append(_serialize_mcq(q))

        s.last_seen_at = db.func.now()
        db.session.commit()

        return jsonify({
            "session_id": s.id,
            "current_index": current_index,
            "total": len(queue),
            "categories": state.get("categories", ACTIVE_CATEGORIES),
            "questions": questions
        }), 200
    
    # Ak už je predtest dokončený
    latest_pred = _get_latest_session(student_id, "predtest")
    if latest_pred and latest_pred.status == "finished":
        latest_main = _get_latest_session(student_id, "main")

        if latest_main and latest_main.status == "in_progress":
            return jsonify({"redirect_to": "main"}), 200

        if latest_main and latest_main.status == "finished":
            return jsonify({"redirect_to": "analysis"}), 200

        # main ešte nezačal
        return jsonify({"redirect_to": "main"}), 200

    # 2) NOVÝ PREDTEST
    selected_categories = ACTIVE_CATEGORIES

    questions_per_category = PREDTEST_QUESTIONS_PER_CATEGORY

    categories = selected_categories

    if len(categories) == 0:
        return jsonify({"error": "No categories selected for predtest"}), 400

    selected_questions = []
    for cat in categories:
        qs = (MCQQuestion.query
            .filter_by(category=cat)
            .order_by(db.func.random())
            .limit(questions_per_category)
            .all())

        if len(qs) < questions_per_category:
            return jsonify({
                "error": f"Not enough questions in category '{cat}' (need {questions_per_category})"
            }), 400

        selected_questions.extend(qs)

    queue = [{"t": "mcq", "id": q.id} for q in selected_questions]
    state = {
        "v": 1,
        "total": len(queue),
        "categories": categories,
        "question_queue": queue,
        "current_index": 0,
        "student_model": _build_student_model(categories, 0.5)
    }

    s = Session(
        student_id=student_id,
        test_type="predtest",
        status="in_progress",
        state=state
    )
    db.session.add(s)
    db.session.commit()

    return jsonify({
        "session_id": s.id,
        "current_index": 0,
        "total": len(selected_questions),
        "categories": categories,
        "questions": [_serialize_mcq(q) for q in selected_questions]
    }), 200
    


@api_bp.route("/main_test/start", methods=["POST"])
def start_main_test():
    data = request.get_json() or {}
    student_id = data.get("student_id")

    if not student_id:
        return jsonify({"error": "Missing student_id"}), 400

    sid = int(student_id)

    # 0) main test povolený až po dokončenom predteste
    latest_pred = _get_latest_session(sid, "predtest")
    if not latest_pred or latest_pred.status != "finished":
        return jsonify({"redirect_to": "predtest"}), 409
    
    pred_state = latest_pred.state or {}
    pred_categories = pred_state.get("categories") or ACTIVE_CATEGORIES
    pred_student_model = pred_state.get("student_model") or _build_student_model(pred_categories, 0.5)

    # 0.5) ak je main už finished, choď na analýzu
    latest_main = _get_latest_session(sid, "main")
    active_main = _get_active_main_session(sid)

    if latest_main and latest_main.status == "finished" and not active_main:
        return jsonify({"redirect_to": "analysis"}), 200
    
    # 1) RESUME: existujúca aktívna main session
    s = _get_active_main_session(sid)
    if s:
        state = s.state or {}
        categories = state.get("categories") or pred_categories
        test_session = state.get("test_session")

        # ak nemáme categories ani v session ani v requeste
        if not categories:
            return jsonify({"error": "Missing categories"}), 400

        # ak nemáme test_session, vytvor ho (fallback)
        if not test_session:
            test_session = _build_main_test_session_name(sid)
            state["test_session"] = test_session
            s.state = state
            flag_modified(s, "state")
            db.session.add(s)
            db.session.commit()

        current_qid = state.get("current_question_id")
        current_count = int(state.get("current_count", 0))
        qa_unlocked = int(state.get("current_question_attempts", 0)) >= 2

        # Ak je rozrobená otázka, vráť ju
        if current_qid:
            q = CodeQuestion.query.get(int(current_qid))
            if q:
                s.last_seen_at = db.func.now()
                db.session.add(s)
                db.session.commit()

                starter_code = extract_starter_code(q.output)
                            
                return jsonify({
                    "id": q.id,
                    "question_type": "code",
                    "instruction": q.instruction,
                    "input_data": _build_visible_input(q.input_data, starter_code, q.instruction),
                    "output_format_hint": _build_output_format_hint(q),
                    "category": q.category,
                    "starter_code": starter_code,
                    "test_session": test_session,
                    "current_count": current_count,
                    "total_questions": MAIN_TEST_TOTAL_QUESTIONS,
                    "qa_unlocked": qa_unlocked
                }), 200
            else:
                # Ak sa otázka nenašla (napr. zmazaná), odblokuj a pokračuj výberom novej
                state["current_question_id"] = None
                s.state = state
                flag_modified(s, "state")
                db.session.add(s)
                db.session.commit()

    # 2) Ak session neexistuje, vytvor novú
    if not s:
        categories = pred_categories

        test_session = _build_main_test_session_name(sid)

        state = {
            "v": 1,
            "categories": categories,
            "test_session": test_session,
            "current_count": 0,
            "used_question_ids": [],
            "current_question_id": None,
            "current_question_attempts": 0,
            "current_question_ai_used": False,
            "student_model": pred_student_model
        }
        s = Session(student_id=sid, 
                    test_type="main", 
                    algorithm=_pick_algorithm_for_student(sid), 
                    status="in_progress", 
                    state=state)
        db.session.add(s)
        db.session.commit()

    # 3) Vyber ďalšiu otázku podľa selectoru (excluded ids z DB session)
    state = s.state or {}
    categories = state.get("categories") or pred_categories
    test_session = state.get("test_session")
    used_ids = state.get("used_question_ids", [])

    current_count = int(state.get("current_count", 0))
    if current_count >= MAIN_TEST_TOTAL_QUESTIONS:
        s.status = "finished"
        state["current_question_id"] = None
        state["current_question_attempts"] = 0
        state["current_question_ai_used"] = False

        s.state = state
        flag_modified(s, "state")
        s.last_seen_at = db.func.now()

        db.session.add(s)
        db.session.commit()

        return jsonify({"redirect_to": "analysis"}), 200
    
    algorithm = (s.algorithm or "random").lower()
    if algorithm == "none":
        algorithm = _pick_algorithm_for_student(sid)
        s.algorithm = algorithm
        db.session.add(s)
        db.session.commit()

    cache_key = (sid, test_session)
    
    if algorithm == "random":
        selector = RandomQuestionSelector(categories, excluded_ids=used_ids)

    elif algorithm == "q_learning":
        if cache_key not in selector_cache:
            selector_cache[cache_key] = QLearningQuestionSelector(
                student_id=sid,
                categories=categories,
                test_session=test_session,
                excluded_ids=used_ids,
                student_model=state.get("student_model")
            )
        else:
            try:
                selector_cache[cache_key].excluded_ids = used_ids
            except Exception:
                pass
        selector = selector_cache[cache_key]

    elif algorithm == "pomdp":
        if cache_key not in selector_cache:
            selector_cache[cache_key] = POMDPQuestionSelector(
                student_id=sid,
                categories=categories,
                test_session=test_session,
                excluded_ids=used_ids,
                student_model=state.get("student_model")
            )
        else:
            try:
                selector_cache[cache_key].excluded_ids = used_ids
            except Exception:
                pass
        selector = selector_cache[cache_key]

    elif algorithm == "bkt":
        if cache_key not in selector_cache:
            selector_cache[cache_key] = BKTQuestionSelector(
                student_id=sid,
                categories=categories,
                test_session=test_session,
                excluded_ids=used_ids,
                student_model=state.get("student_model")
            )
        else:
            try:
                selector_cache[cache_key].excluded_ids = used_ids
            except Exception:
                pass
        selector = selector_cache[cache_key]

    else:
        return jsonify({"error": f"Unknown algorithm: {algorithm}"}), 500


    if hasattr(selector, "student_model"):
        selector.student_model = state.get("student_model") or {}

    if hasattr(selector, "refresh_from_student_model"):
        selector.refresh_from_student_model(state.get("student_model") or {})

    selected_question = selector.select()
    
    if not selected_question:
        return jsonify({"error": "Žiadne ďalšie otázky"}), 404

    # 4) Ulož aktuálnu otázku do session (kvôli refresh/relogin)
    state["current_question_id"] = selected_question.id
    state["current_question_ai_used"] = False
    s.state = state
    flag_modified(s, "state")
    s.last_seen_at = db.func.now()
    db.session.add(s)
    db.session.commit()

    starter_code = extract_starter_code(selected_question.output)
    qa_unlocked = int(state.get("current_question_attempts", 0)) >= 2

    return jsonify({
        "id": selected_question.id,
        "question_type": "code",
        "instruction": selected_question.instruction,
        "input_data": _build_visible_input(selected_question.input_data, starter_code, selected_question.instruction),
        "output_format_hint": _build_output_format_hint(selected_question),
        "category": selected_question.category,
        "starter_code": starter_code,
        "test_session": test_session,
        "current_count": current_count,
        "total_questions": MAIN_TEST_TOTAL_QUESTIONS,
        "qa_unlocked": qa_unlocked
    }), 200

def _update_selector_after_answer(student_id, test_session, question_id, category, outcome):
    if not test_session:
        return

    cache_key = (int(student_id), test_session)
    selector = selector_cache.get(cache_key)

    if selector and hasattr(selector, "update_after_answer"):
        try:
            if outcome == "correct":
                selector_outcome = True
            elif outcome in ("dont_know", "idk", "mcq_dont_know"):
                selector_outcome = "idk"
            else:
                selector_outcome = False

            selector.update_after_answer(question_id, category, selector_outcome)
        except Exception as e:
            print(f"[Selector update error] {e}")

def _student_data_dir():
    backend_dir = Path(__file__).resolve().parent
    app_dir = backend_dir.parent
    data_dir = app_dir / "student_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def _student_json_path(student_id):
    return _student_data_dir() / f"{int(student_id)}.json"


def _load_student_log(student_id):
    path = _student_json_path(student_id)

    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    data.setdefault("student_id", int(student_id))
                    data.setdefault("test_runs", [])
                    return data
        except Exception:
            pass

    return {
        "student_id": int(student_id),
        "test_runs": []
    }


def _save_student_log(student_id, payload):
    path = _student_json_path(student_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def _get_or_create_test_run(log_data, test_id, test_type, algorithm=None, categories=None):
    runs = log_data.setdefault("test_runs", [])

    for run in runs:
        existing_test_id = run.get("test_id")
        if existing_test_id is not None and int(existing_test_id) == int(test_id):
            run.setdefault("test_type", test_type)
            run.setdefault("answers", [])          # MCQ
            run.setdefault("code_questions", [])   # CODE
            if algorithm is not None:
                run.setdefault("algorithm", algorithm)
            if categories is not None:
                run.setdefault("categories", categories)
            return run

    new_run = {
        "test_id": int(test_id),
        "test_type": test_type,
        "algorithm": algorithm,
        "categories": categories or [],
        "answers": [],
        "code_questions": []
    }
    runs.append(new_run)
    return new_run

def _get_or_create_code_question_log(run, question_id, question_number, category):
    code_questions = run.setdefault("code_questions", [])

    for item in code_questions:
        existing_qid = item.get("question_id")
        if existing_qid is not None and int(existing_qid) == int(question_id):
            item.setdefault("question_number", question_number)
            item.setdefault("category", category)
            item.setdefault("final_result", None)
            item.setdefault("attempts", [])
            return item

    new_item = {
        "question_number": int(question_number),
        "question_id": int(question_id),
        "category": category,
        "final_result": None,
        "attempts": []
    }
    code_questions.append(new_item)
    return new_item


def _append_code_attempt_log(
    student_id,
    test_id,
    test_type,
    question_id,
    question_number,
    category,
    attempt_entry,
    final_result=None,
    algorithm=None,
    categories=None
):
    log_data = _load_student_log(student_id)
    run = _get_or_create_test_run(
        log_data,
        test_id,
        test_type,
        algorithm=algorithm,
        categories=categories
    )

    question_log = _get_or_create_code_question_log(
        run=run,
        question_id=question_id,
        question_number=question_number,
        category=category
    )

    question_log["attempts"].append(attempt_entry)

    if final_result is not None:
        question_log["final_result"] = final_result

    _save_student_log(student_id, log_data)


def _append_student_log(student_id, test_id, test_type, answer_entry):
    log_data = _load_student_log(student_id)
    run = _get_or_create_test_run(log_data, test_id, test_type)
    run["answers"].append(answer_entry)
    _save_student_log(student_id, log_data)

@api_bp.route("/test/answer", methods=["POST"])
def evaluate_answer():
    data = request.get_json()

    student_id = data.get("student_id")
    question_id = data.get("question_id")

    test_type = data.get("test_type", "main")
    test_session = data.get("test_session")
    action = (data.get("action") or "").strip().lower()

    question_type = data.get("question_type")
    if not question_type:
        question_type = "mcq" if test_type == "predtest" else "code"

    if not student_id or not question_id:
        return jsonify({"error": "Missing student or question ID"}), 400

    # ===================== MCQ =====================
    if question_type == "mcq":
        q = MCQQuestion.query.get(question_id)
        if not q:
            return jsonify({"error": "MCQ question not found"}), 404

        selected = (data.get("selected_option") or "").strip().upper()
        response_time_ms = data.get("response_time_ms")
        if selected not in ("A", "B", "C", "D", "E"):
            return jsonify({"correct": False, "message": "Select option A/B/C/D/E"}), 400

        if selected == "E":
            correct = False
        else:
            correct = selected == (q.correct or "").strip().upper()

        update_summary(student_id, test_type, test_session, q.category, correct)

        # --- predtest progress cez DB Session ---
        if test_type == "predtest":
            s = _get_active_predtest_session(int(student_id))
            if not s:
                return jsonify({"error": "No active predtest session"}), 409

            state = s.state or {}
            queue = state.get("question_queue", [])
            current_index = int(state.get("current_index", 0))

            if current_index >= len(queue):
                return jsonify({"error": "Predtest already finished"}), 409

            expected_id = queue[current_index].get("id")
            if int(question_id) != int(expected_id):
                return jsonify({"error": "Out of order answer"}), 409

            _update_mcq_student_model(state, q.category, correct, selected, response_time_ms)
            state["current_index"] = current_index + 1
            
            s.state = state
            flag_modified(s, "state")
            s.last_seen_at = db.func.now()

            if state["current_index"] >= len(queue):
                s.status = "finished"

            db.session.add(s)
            db.session.flush()

        if test_type == "predtest" and s:
            _append_student_log(
                student_id=student_id,
                test_id=s.id,
                test_type=test_type,
                answer_entry={
                    "question_id": q.id,
                    "question_text": q.question,
                    "student_answer": selected,
                    "evaluation": "dont_know" if selected == "E" else ("correct" if correct else "wrong"),
                    "response_time_ms": response_time_ms
                }
            )

        db.session.add(StudentAnswer(
            student_id=student_id,
            question_type="mcq",
            question_ref_id=q.id,
            answer_code=selected,
            category=q.category,
            subcategory=q.subcategory,
            is_correct=correct,
            test_type=test_type,
            test_session=test_session
        ))
        db.session.commit()

        return jsonify({
            "correct": correct,
            "correct_option": (q.correct or "").strip().upper()
        }), 200

    # ===================== CODE =====================
    code = data.get("code")
    q = CodeQuestion.query.get(question_id)
    if not q:
        return jsonify({"error": "Code question not found"}), 404

    starter_code = extract_starter_code(q.output)

    if test_type == "main" and not test_session:
        s_main = _get_active_main_session(int(student_id))
        if s_main and (s_main.state or {}).get("test_session"):
            test_session = (s_main.state or {}).get("test_session")

    s_main = _get_active_main_session(int(student_id)) if test_type == "main" else None
    st = s_main.state or {} if s_main else {}
    current_test_id = s_main.id if s_main else None

    current_attempts = int(st.get("current_question_attempts", 0))
    if test_type == "main":
        if not s_main:
            return jsonify({"error": "No active main test session"}), 409

        current_qid = st.get("current_question_id")
        current_session = st.get("test_session")

        if not current_qid or int(current_qid) != int(question_id):
            return jsonify({
                "error": "This question is not active in the current session."
            }), 409

        if test_session and current_session and test_session != current_session:
            return jsonify({
                "error": "Submitted answer belongs to a different test session."
            }), 409

    qa_unlocked = current_attempts >= 2
    ai_used = bool(st.get("current_question_ai_used", False))
    question_number = int(st.get("current_count", 0)) + 1 if test_type == "main" else 1
    current_algorithm = s_main.algorithm if s_main else None
    current_categories = st.get("categories", [])

    if action == "dont_know":
        attempt_number = current_attempts + 1

        update_summary(student_id, test_type, test_session, q.category, False)

        if test_type == "main" and s_main:
            used = st.get("used_question_ids", [])
            qid = int(question_id)

            if qid not in [int(x) for x in used]:
                used.append(qid)

            st["used_question_ids"] = used
            st["current_count"] = int(st.get("current_count", 0)) + 1
            st["current_question_id"] = None
            st["current_question_attempts"] = 0
            st["current_question_ai_used"] = False

            _update_code_student_model(
                st,
                q.category,
                "dont_know",
                attempt_number=attempt_number,
                ai_used=False
            )

            s_main.state = st
            flag_modified(s_main, "state")
            s_main.last_seen_at = db.func.now()

            if st["current_count"] >= MAIN_TEST_TOTAL_QUESTIONS:
                s_main.status = "finished"

            db.session.add(s_main)
            db.session.flush()

        if current_test_id is not None:
            _append_code_attempt_log(
                student_id=student_id,
                test_id=current_test_id,
                test_type=test_type,
                question_id=q.id,
                question_number=question_number,
                category=q.category,
                attempt_entry={
                    "attempt": attempt_number,
                    "action": "dont_know",
                    "submitted_code": "",
                    "outcome": "dont_know",
                    "error_type": None,
                    "ai_used": False
                },
                final_result="dont_know",
                algorithm=current_algorithm,
                categories=current_categories
    )

        db.session.add(StudentAnswer(
            student_id=student_id,
            question_type="code",
            question_ref_id=q.id,
            answer_code="",
            category=q.category,
            subcategory=q.subcategory,
            is_correct=False,
            test_type=test_type,
            test_session=test_session
        ))
        _update_selector_after_answer(student_id, test_session, question_id, q.category, "dont_know")
        db.session.commit()

        return jsonify({
            "correct": False,
            "show_solution": True,
            "solution_code": q.output,
            "qa_unlocked": False,
            "message": "Question was marked as 'I don't know'."
        })

    if not code or not code.strip() or code.strip() == starter_code.strip():
        return jsonify({
            "correct": False,
            "qa_unlocked": qa_unlocked,
            "message": "No code was submitted."
    })  

    hidden_setup = _build_hidden_setup(q.input_data, q.output, q.instruction)
    execution_input = hidden_setup.strip()

    full_student_code = code
    full_expected_code = q.output

    if hidden_setup:
        full_student_code = f"{hidden_setup}\n\n{code}"
        full_expected_code = f"{hidden_setup}\n\n{q.output}"

    student_output, student_error = capture_output(full_student_code)
    expected_output, expected_error = capture_output(full_expected_code)
    student_error_type = _classify_code_error(student_error)

    ai_feedback = ""
    ai_input_output = student_output
    if student_error:
        ai_input_output = f"Runtime error while executing code:\n{student_error}"

    try:
        # [pk680sh] AI spätná väzba je voliteľná; porovnanie výstupov v backende ostáva záložným zdrojom pravdy.
        ai_feedback = _evaluate_code_with_ai(q, code, ai_input_output)
    except Exception:
        ai_feedback = ""

    attempt_number = current_attempts + 1 if test_type == "main" else 1

    if expected_error:
        return jsonify({
            "error": "Reference solution failed to execute."
        }), 500

    backend_correct = (not student_error_type) and compare_outputs(student_output, expected_output)

    if ai_feedback:
        normalized_ai_feedback = ai_feedback.strip().lower()
        ai_correct = "everything is correct" in normalized_ai_feedback and "good job" in normalized_ai_feedback
        correct = backend_correct and ai_correct
    else:
        correct = backend_correct

    if correct:
        update_summary(student_id, test_type, test_session, q.category, True)

        if test_type == "main" and s_main:
            used = st.get("used_question_ids", [])
            qid = int(question_id)

            if qid not in [int(x) for x in used]:
                used.append(qid)

            st["used_question_ids"] = used
            st["current_count"] = int(st.get("current_count", 0)) + 1
            st["current_question_id"] = None
            st["current_question_attempts"] = 0
            st["current_question_ai_used"] = False

            _update_code_student_model(
                st,
                q.category,
                "correct",
                attempt_number=attempt_number,
                ai_used=ai_used
            )

            s_main.state = st
            flag_modified(s_main, "state")
            s_main.last_seen_at = db.func.now()

            if st["current_count"] >= MAIN_TEST_TOTAL_QUESTIONS:
                s_main.status = "finished"

            db.session.add(s_main)
            db.session.flush()

        if current_test_id is not None:
            _append_code_attempt_log(
                student_id=student_id,
                test_id=current_test_id,
                test_type=test_type,
                question_id=q.id,
                question_number=question_number,
                category=q.category,
                attempt_entry={
                    "attempt": attempt_number,
                    "action": "submit",
                    "submitted_code": code,
                    "outcome": "correct",
                    "error_type": None,
                    "ai_used": ai_used
                },
                final_result="correct",
                algorithm=current_algorithm,
                categories=current_categories
            )

        db.session.add(StudentAnswer(
            student_id=student_id,
            question_type="code",
            question_ref_id=q.id,
            answer_code=code,
            category=q.category,
            subcategory=q.subcategory,
            is_correct=True,
            test_type=test_type,
            test_session=test_session
        ))
        _update_selector_after_answer(student_id, test_session, question_id, q.category, "correct")
        db.session.commit()

        return jsonify({
            "correct": True,
            "student_output": student_output,
            "ai_feedback": ai_feedback,
            "execution_input": execution_input,
            "qa_unlocked": False
        })

    outcome = student_error_type if student_error_type else "wrong_output"

    if test_type == "main" and s_main:
        st["current_question_attempts"] = attempt_number

        _update_code_student_model(
            st,
            q.category,
            outcome,
            attempt_number=attempt_number,
            ai_used=ai_used
        )

        s_main.state = st
        flag_modified(s_main, "state")
        s_main.last_seen_at = db.func.now()
        db.session.add(s_main)
        db.session.commit()

    if current_test_id is not None:
        _append_code_attempt_log(
            student_id=student_id,
            test_id=current_test_id,
            test_type=test_type,
            question_id=q.id,
            question_number=question_number,
            category=q.category,
            attempt_entry={
                "attempt": attempt_number,
                "action": "submit",
                "submitted_code": code,
                "outcome": outcome,
                "error_type": student_error_type,
                "ai_used": ai_used
            },
            final_result=None,
            algorithm=current_algorithm,
            categories=current_categories
        )

    if student_error_type:
        response_message = ai_feedback or "The code has an execution error."
    else:
        if ai_feedback and not _ai_marks_solution_correct(ai_feedback):
            response_message = ai_feedback
        else:
            response_message = "Incorrect output."

    return jsonify({
        "correct": correct,
        "error_type": student_error_type,
        "student_error": student_error,
        "student_output": student_output,
        "ai_feedback": ai_feedback,
        "execution_input": execution_input,
        "qa_unlocked": attempt_number >= 2,
        "message": response_message
    })

def update_summary(student_id, test_type, test_session, category, is_correct):
    # predtest sa do summaries neráta
    if test_type == "predtest":
        return

    summary = TestSummary.query.filter_by(
        student_id=student_id,
        test_type=test_type,
        test_session=test_session,
        category=category
    ).first()

    if not summary:
        summary = TestSummary(
            student_id=student_id,
            test_type=test_type,
            test_session=test_session,
            category=category,
            total_answers=0,
            correct_answers=0,
            incorrect_answers=0
        )
        db.session.add(summary)

    summary.total_answers = (summary.total_answers or 0) + 1
    if is_correct:
        summary.correct_answers = (summary.correct_answers or 0) + 1
    else:
        summary.incorrect_answers = (summary.incorrect_answers or 0) + 1


@api_bp.route("/test/analysis", methods=["POST"])
def test_analysis():
    data = request.get_json() or {}
    student_id = data.get("student_id")
    test_session = data.get("test_session")

    if not student_id:
        return jsonify({"error": "Missing student_id"}), 400

    try:
        student_id = int(student_id)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid student_id"}), 400

    latest_main = None

    if not test_session:
        latest_main = (
            Session.query
            .filter_by(student_id=student_id, test_type="main", status="finished")
            .order_by(Session.id.desc())
            .first()
        )

        if not latest_main:
            return jsonify({"error": "No finished main test found"}), 404

        state = latest_main.state or {}
        test_session = state.get("test_session")

        if not test_session:
            return jsonify({"error": "Missing test_session in finished main session"}), 404
    else:
        latest_main = (
            Session.query
            .filter_by(student_id=student_id, test_type="main", status="finished")
            .filter(Session.state["test_session"].astext == test_session)
            .order_by(Session.id.desc())
            .first()
        )

        if not latest_main:
            return jsonify({"error": "No finished main test found"}), 404

        state = latest_main.state or {}
        test_session = state.get("test_session")

        if not test_session:
            return jsonify({"error": "Missing test_session in finished main session"}), 404

    answers = StudentAnswer.query.filter_by(
        student_id=student_id,
        test_type="main",
        test_session=test_session
    ).all()

    if not answers:
        return jsonify({"error": "No answers found"}), 404

    total_questions = len(answers)
    correct_answers = sum(1 for a in answers if a.is_correct)
    incorrect_answers = total_questions - correct_answers
    student_accuracy = round((correct_answers / total_questions) * 100, 1) if total_questions else 0.0

    # Percentil len medzi dokončenými main session
    student_scores = []
    finished_main_sessions = (
        Session.query
        .filter_by(test_type="main", status="finished")
        .all()
    )

    for sess in finished_main_sessions:
        sid = sess.student_id
        state = sess.state or {}
        sess_name = state.get("test_session")
        if not sess_name:
            continue

        sess_answers = StudentAnswer.query.filter_by(
            student_id=sid,
            test_type="main",
            test_session=sess_name
        ).all()

        if not sess_answers:
            continue

        sess_total = len(sess_answers)
        sess_correct = sum(1 for a in sess_answers if a.is_correct)
        if sess_total == 0:
            continue

        student_scores.append(sess_correct / sess_total)

    current_acc = (correct_answers / total_questions) if total_questions else 0.0
    num_below = sum(1 for acc in student_scores if acc < current_acc)
    percentile = round((num_below / len(student_scores)) * 100, 1) if student_scores else 0.0

    # Kategórie z TestSummary
    summaries = TestSummary.query.filter_by(
        student_id=student_id,
        test_type="main",
        test_session=test_session
    ).all()

    category_breakdown = []
    for s in summaries:
        total = s.total_answers or 0
        correct = s.correct_answers or 0
        incorrect = s.incorrect_answers or 0
        accuracy = round((correct / total) * 100, 1) if total else 0.0

        category_breakdown.append({
            "category": s.category,
            "correct_answers": correct,
            "incorrect_answers": incorrect,
            "total_answers": total,
            "accuracy": accuracy
        })

    category_breakdown.sort(key=lambda x: x["accuracy"], reverse=True)

    strongest_category = category_breakdown[0]["category"] if category_breakdown else None
    weakest_category = category_breakdown[-1]["category"] if category_breakdown else None

    recommendation = None
    if weakest_category and strongest_category:
        if weakest_category == strongest_category:
            recommendation = f"Tvoja výkonnosť bola vyrovnaná. Pokračuj v ďalšom teste pre presnejšie odporúčanie."
        else:
            recommendation = (
                f"Tvoja najslabšia oblasť je {weakest_category}. "
                f"Najsilenšia oblasť je {strongest_category}. "
                f"Odporúčame zamerať sa viac na {weakest_category}."
            )

    feedback_exists = False
    if latest_main:
        feedback_exists = (
            StudentFeedback.query
            .filter_by(student_id=student_id, session_id=latest_main.id)
            .first()
            is not None
        )

    return jsonify({
        "session_id": latest_main.id if latest_main else None,
        "test_session": test_session,
        "correct_answers": correct_answers,
        "incorrect_answers": incorrect_answers,
        "total_questions": total_questions,
        "student_accuracy": student_accuracy,
        "percentile_rank": percentile,
        "feedback_submitted": feedback_exists,
        "category_breakdown": category_breakdown,
        "strongest_category": strongest_category,
        "weakest_category": weakest_category,
        "recommendation": recommendation
    })


@api_bp.route("/feedback", methods=["POST"])
def feedback():
    data = request.get_json()
    student_id = data.get("student_id")
    session_id = data.get("session_id")

    if not student_id:
        return jsonify({"error": "Missing student_id"}), 400

    feedback = StudentFeedback(
        student_id=student_id,
        session_id=session_id,
        gender=data.get("gender"),
        age=data.get("age"),
        experience=data.get("experience"),
        field_of_study=data.get("field_of_study"),
        understand_questions=data.get("understand_questions"),
        easy_navigation=data.get("easy_navigation"),
        motivation_level=data.get("motivation_level"),
        helpful_feedback=data.get("helpful_feedback"),
        overall_usefulness=data.get("overall_usefulness"),
        difficulty_match=data.get("difficulty_match"),
        improved_skills=data.get("improved_skills"),
        time_spent=data.get("time_spent"),
        future_interest=data.get("future_interest"),
        ui_satisfaction=data.get("ui_satisfaction"),
        improvement_suggestion=data.get("improvement_suggestion"),
        hints_helpful=data.get("hints_helpful"),
        hints_clear=data.get("hints_clear"),
        chat_understanding=data.get("chat_understanding"),
        chat_relevance=data.get("chat_relevance"),
        preferred_support=data.get("preferred_support"),
        combined_support_effect=data.get("combined_support_effect"),
        hints_best_part=data.get("hints_best_part"),
        chat_best_or_problematic=data.get("chat_best_or_problematic")
    )

    db.session.add(feedback)
    db.session.commit()
    return jsonify({"message": "Thank you for completing the questionnaire!"})

@api_bp.route("/feedback/check", methods=["POST"])
def check_feedback_submitted():
    data = request.get_json() or {}
    student_id = data.get("student_id")
    session_id = data.get("session_id")

    if not student_id:
        return jsonify({"error": "Missing student_id"}), 400

    query = StudentFeedback.query.filter_by(student_id=student_id)

    if session_id is not None:
        query = query.filter_by(session_id=session_id)

    existing = query.first()
    return jsonify({"submitted": bool(existing)})

@api_bp.route("/ask_llm", methods=["POST"])
def ask_llm():
    # [pk680sh] Hlavný endpoint AI chatu prijíma správu študenta a voliteľný kontext aktuálnej úlohy.
    data = request.get_json(silent=True) or {}
    user_input = data.get("message")
    session_id = data.get("session_id", "default")
    question_id = data.get("question_id")
    student_code = data.get("student_code", "")
    student_output = data.get("student_output", "")
    student_id = data.get("student_id")
    test_session = data.get("test_session")

    if not user_input:
        return jsonify({"error": "Missing message"}), 400

    if session_id not in history_store:
        # [pk680sh] Samostatná história pre každú reláciu drží doplňujúce otázky v jednej konverzácii.
        history_store[session_id] = []

    history = history_store[session_id]

    current_task = "Help the student with programming task."

    if question_id:
        # [pk680sh] Pri chate ku konkrétnej úlohe sa pridá kód, výstup, kategória a bezpečné metadáta vstupu.
        question = db.session.get(CodeQuestion, question_id)
        if not question:
            return jsonify({"error": "Question not found"}), 404

        output_format_hint = _build_output_format_hint(question)

        current_task = build_task_context(
            question=question,
            student_code=student_code,
            student_output=student_output,
            output_format_hint=output_format_hint,
            visible_input=_build_llm_input_summary(question.input_data, question.output, question.instruction)
        )

    if student_id and test_session and question_id:
        # [pk680sh] Označí sa použitie AI pomoci, aby sa pri aktualizácii študentského modelu znížila odmena.
        s_main = _get_active_main_session(int(student_id))
        if s_main:
            st = s_main.state or {}
            current_qid = st.get("current_question_id")
            current_session = st.get("test_session")

            if current_qid and int(current_qid) == int(question_id) and current_session == test_session:
                st["current_question_ai_used"] = True
                s_main.state = st
                flag_modified(s_main, "state")
                db.session.add(s_main)
                db.session.commit()

    messages = build_messages(current_task, user_input, history)

    try:
        # [pk680sh] Pripravené správy sa odošlú do lokálneho modelu Ollama opísaného v README.
        response = query_ollama(MODEL, messages)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    history.append({"role": "user", "content": user_input})
    # [pk680sh] Uložia sa obe strany výmeny, aby doplňujúce otázky mali kontext konverzácie.
    history.append({"role": "assistant", "content": response})

    return jsonify({"response": response})


@api_bp.route("/main_test/new_attempt", methods=["POST"])
def new_main_attempt():
    data = request.get_json() or {}
    student_id = data.get("student_id")

    if not student_id:
        return jsonify({"error": "Missing student_id"}), 400

    sid = int(student_id)

    latest_pred = _get_latest_session(sid, "predtest")
    if not latest_pred or latest_pred.status != "finished":
        return jsonify({"error": "Predtest must be finished first"}), 409

    active_main = _get_active_main_session(sid)
    if active_main:
        return jsonify({"error": "There is already an active main test"}), 409

    pred_state = latest_pred.state or {}
    pred_categories = pred_state.get("categories") or ACTIVE_CATEGORIES
    pred_student_model = pred_state.get("student_model") or _build_student_model(pred_categories, 0.5)

    test_session = _build_main_test_session_name(sid)

    state = {
        "v": 1,
        "categories": pred_categories,
        "test_session": test_session,
        "current_count": 0,
        "used_question_ids": [],
        "current_question_id": None,
        "current_question_attempts": 0,
        "current_question_ai_used": False,
        "student_model": pred_student_model
    }

    s = Session(
        student_id=sid,
        test_type="main",
        algorithm=_pick_algorithm_for_student(sid),
        status="in_progress",
        state=state
    )

    db.session.add(s)
    db.session.commit()

    return jsonify({
        "message": "New attempt created",
        "session_id": s.id,
        "test_session": test_session
    }), 201
