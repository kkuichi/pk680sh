import io
import contextlib
import builtins
import re
import ast
import math
import multiprocessing as mp

NUMBER_RE = re.compile(r"[-+]?(?:\d*\.\d+|\d+)")
TOKEN_RE = re.compile(r"[-+]?(?:\d*\.\d+|\d+)|[A-Za-z_]+|[^\w\s]")

DEFAULT_TIMEOUT = 2


def _exec_code_worker(source_code, queue):
    buffer = io.StringIO()
    try:
        local_env = {
            "__builtins__": builtins.__dict__.copy()
        }
        with contextlib.redirect_stdout(buffer):
            exec(source_code, local_env, local_env)
        queue.put((buffer.getvalue().strip(), None))
    except Exception as e:
        queue.put(("", f"{type(e).__name__}: {e}"))


def capture_output(source_code, timeout=DEFAULT_TIMEOUT):
    queue = mp.Queue()
    process = mp.Process(target=_exec_code_worker, args=(source_code, queue))
    process.start()
    process.join(timeout)

    if process.is_alive():
        process.terminate()
        process.join()
        return "", "Execution timed out"

    if not queue.empty():
        return queue.get()

    return "", "Unknown execution error"


def normalize_output(output):
    text = str(output).replace("\r\n", "\n").replace("\r", "\n")
    lines = []

    for line in text.splitlines():
        cleaned = re.sub(r"[ \t]+", " ", line).strip().lower()
        if cleaned != "":
            lines.append(cleaned)

    return "\n".join(lines)


def extract_numbers(output):
    return [float(num) for num in NUMBER_RE.findall(str(output))]


def floats_close(a, b, tol=1e-2):
    return math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=tol)


def compare_number_sequences(student_output, expected_output, tol=1e-2):
    student_nums = extract_numbers(student_output)
    expected_nums = extract_numbers(expected_output)

    if not student_nums and not expected_nums:
        return False

    if len(student_nums) != len(expected_nums):
        return False

    return all(floats_close(s, e, tol) for s, e in zip(student_nums, expected_nums))


def _try_literal_eval(text):
    text = str(text).strip()
    if not text:
        return None

    try:
        return ast.literal_eval(text)
    except Exception:
        return None


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _compare_structures(a, b, tol=1e-2):
    if _is_number(a) and _is_number(b):
        return floats_close(a, b, tol)

    if isinstance(a, str) and isinstance(b, str):
        return normalize_output(a) == normalize_output(b)

    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        if len(a) != len(b):
            return False
        return all(_compare_structures(x, y, tol) for x, y in zip(a, b))

    if isinstance(a, dict) and isinstance(b, dict):
        if set(a.keys()) != set(b.keys()):
            return False
        return all(_compare_structures(a[k], b[k], tol) for k in a.keys())

    if isinstance(a, set) and isinstance(b, set):
        if len(a) != len(b):
            return False
        a_sorted = sorted(list(a), key=repr)
        b_sorted = sorted(list(b), key=repr)
        return all(_compare_structures(x, y, tol) for x, y in zip(a_sorted, b_sorted))

    return a == b


def _tokenize(text):
    return TOKEN_RE.findall(str(text))


def compare_tokenized_output(student_output, expected_output, tol=1e-2):
    student_tokens = _tokenize(normalize_output(student_output))
    expected_tokens = _tokenize(normalize_output(expected_output))

    if len(student_tokens) != len(expected_tokens):
        return False

    for s, e in zip(student_tokens, expected_tokens):
        s_is_num = bool(NUMBER_RE.fullmatch(s))
        e_is_num = bool(NUMBER_RE.fullmatch(e))

        if s_is_num and e_is_num:
            if not floats_close(float(s), float(e), tol):
                return False
        else:
            if s != e:
                return False

    return True


def compare_outputs(student_output, expected_output, tol=1e-2):
    student_norm = normalize_output(student_output)
    expected_norm = normalize_output(expected_output)

    if student_norm == expected_norm:
        return True

    student_literal = _try_literal_eval(student_output)
    expected_literal = _try_literal_eval(expected_output)

    if student_literal is not None and expected_literal is not None:
        if _compare_structures(student_literal, expected_literal, tol):
            return True

    student_lines = [
        line for line in str(student_output).replace("\r\n", "\n").split("\n")
        if line.strip() != ""
    ]
    expected_lines = [
        line for line in str(expected_output).replace("\r\n", "\n").split("\n")
        if line.strip() != ""
    ]

    if len(student_lines) == len(expected_lines) and len(student_lines) > 0:
        all_lines_match = True

        for s_line, e_line in zip(student_lines, expected_lines):
            s_val = _try_literal_eval(s_line)
            e_val = _try_literal_eval(e_line)

            if s_val is not None and e_val is not None:
                if not _compare_structures(s_val, e_val, tol):
                    all_lines_match = False
                    break
            else:
                if normalize_output(s_line) != normalize_output(e_line):
                    all_lines_match = False
                    break

        if all_lines_match:
            return True

    if compare_tokenized_output(student_output, expected_output, tol):
        return True

    if compare_number_sequences(student_output, expected_output, tol):
        return True

    return False