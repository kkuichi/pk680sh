def build_task_context(
    question,
    student_code="",
    student_output="",
    output_format_hint=None,
    visible_input=None,
):
    # [pk680sh] Do promptu sa posielajú iba vstupy bezpečné pre študenta; skryté testovacie dáta ostávajú skryté.
    safe_input = visible_input if visible_input is not None else "Hidden from the student."

    return f"""
Current task:
{question.instruction}

Input information visible to the student:
{safe_input or "No public input information."}

Expected output format:
{output_format_hint or "None"}

Category:
{question.category or "Unknown"}

Current student code:
{student_code or "The student has not sent any code yet."}

Current student output:
{student_output or "No output yet."}
""".strip()
