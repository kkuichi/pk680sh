let studentId = null;
let codeMirrorEditor = null;

let currentCount = 0;
const totalQuestions = 30;

let testSession = null;
let latestStudentOutput = "";
let latestStudentError = "";
let qaCounter = 0;
let interactionBusy = false;

function setInteractionBusy(isBusy, options = {}) {
  // [pk680sh] Počas vyhodnocovania alebo AI odpovede sa zamknú hlavné ovládacie prvky.
  interactionBusy = isBusy;

  const submitBtn = document.getElementById("submit-answer");
  const idkBtn = document.getElementById("idk-answer");
  const sendBtn = document.getElementById("send-chat");

  if (submitBtn) {
    submitBtn.disabled = isBusy || Boolean(options.disableSubmit);
  }

  if (idkBtn) {
    idkBtn.disabled = isBusy || Boolean(options.disableIdk);
  }

  if (sendBtn) {
    sendBtn.disabled = isBusy || Boolean(options.disableSend);
  }
}

window.onload = async () => {
  studentId = localStorage.getItem("student_id");

  if (!studentId) {
    alert("Please log in first.");
    window.location.href = "/login.html";
    return;
  }

  const textarea = document.getElementById("student_code");
  codeMirrorEditor = CodeMirror.fromTextArea(textarea, {
    mode: "python",
    theme: "default",
    lineNumbers: true,
    indentUnit: 4,
    tabSize: 4,
    lineWrapping: true
  });

  const qaInput = document.getElementById("chat-input");
  const sendQaBtn = document.getElementById("send-chat");

  // [pk680sh] AI chat sa dá odoslať tlačidlom alebo klávesom Enter bez Shiftu.
  sendQaBtn.addEventListener("click", async () => {
    await sendQaQuestion();
  });

  qaInput.addEventListener("keydown", async (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      await sendQaQuestion();
    }
  });

  await fetchQuestionFromServer();
};

async function fetchQuestionFromServer() {
  const body = {
    student_id: studentId
  };

  const response = await fetch("/api/main_test/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });

  const data = await response.json().catch(() => ({}));

  if (data.redirect_to === "predtest") {
    window.location.href = "/predtest.html";
    return;
  }

  if (data.redirect_to === "analysis") {
    window.location.href = "/analyza.html";
    return;
  }

  if (!response.ok) {
    if (response.status === 404 || data.error?.includes("Žiadne ďalšie otázky")) {
      alert("✅ Main test completed!");
      window.location.href = "/analyza.html";
      return;
    }
    alert(data.error || data.message || "Failed to load the question.");
    return;
  }

  if (Number.isInteger(data.current_count)) currentCount = data.current_count;
  if (data.test_session) testSession = data.test_session;

  if (currentCount >= totalQuestions) {
    alert("✅ Main test completed!");
    window.location.href = "/analyza.html";
    return;
  }

  displayQuestion(data);
}

function displayQuestion(q) {
  setInteractionBusy(false);
  document.getElementById("instruction").innerText = q.instruction || "";
  document.getElementById("input").innerText = q.input_data || "";
  document.getElementById("category").innerText = "Category: " + (q.category || "");
  document.getElementById("question_id").value = q.id;
  document.getElementById("question-counter").innerText = `${currentCount + 1}/${totalQuestions}`;

  const outputFormatBox = document.getElementById("output-format-box");
  const outputFormatHint = document.getElementById("output-format-hint");

  if (q.output_format_hint && q.output_format_hint.trim() !== "") {
    outputFormatHint.innerText = q.output_format_hint;
    outputFormatBox.style.display = "block";
  } else {
    outputFormatHint.innerText = "";
    outputFormatBox.style.display = "none";
  }

  codeMirrorEditor.setValue(q.starter_code || "");

  document.getElementById("submit-answer").style.display = "inline-block";
  document.getElementById("submit-answer").disabled = false;

  document.getElementById("idk-answer").style.display = "inline-block";
  document.getElementById("idk-answer").disabled = false;

  document.getElementById("next-question").style.display = "none";
  document.getElementById("result-message").innerText = "";
  document.getElementById("output-box").innerText = "";
  document.getElementById("output-box").style.display = "none";
  document.getElementById("solution-box").style.display = "none";

  latestStudentOutput = "";
  latestStudentError = "";
  clearQaForNewQuestion();
  // [pk680sh] Viditeľnosť AI asistenta závisí od príznaku qa_unlocked z backendu.
  setQaVisibility(Boolean(q.qa_unlocked));
}

function clearQaForNewQuestion() {
  // [pk680sh] Pri novej otázke sa vymaže lokálny zoznam otázok a odpovedí AI chatu.
  const qaList = document.getElementById("chat-messages");
  if (!qaList) return;

  qaList.innerHTML = "";
  qaList.classList.add("hidden");
  qaCounter = 0;
}

function setQaVisibility(isUnlocked) {
  // [pk680sh] Prepína stav odznaku a panelu AI asistenta podľa dostupnosti chatu.
  const qaBlock = document.getElementById("llm-chat");
  const aiStatusBadge = document.getElementById("ai-status-badge");

  if (aiStatusBadge) {
    aiStatusBadge.classList.toggle("ai-on", isUnlocked);
    aiStatusBadge.classList.toggle("ai-off", !isUnlocked);
    aiStatusBadge.innerText = isUnlocked ? "AI Assistant: ON" : "AI Assistant: OFF";
  }

  if (!qaBlock) return;

  if (isUnlocked) {
    qaBlock.classList.remove("hidden");
  } else {
    qaBlock.classList.add("hidden");
  }
}

function createQaRow(questionText) {
  // [pk680sh] Každá otázka študenta vytvorí nový pár otázka-odpoveď v AI paneli.
  qaCounter += 1;

  const qaList = document.getElementById("chat-messages");
  if (!qaList) return null;

  qaList.classList.remove("hidden");

  const row = document.createElement("div");
  row.className = "qa-item";

  const qLabel = document.createElement("div");
  qLabel.className = "qa-label";
  qLabel.innerText = `Question ${qaCounter}`;

  const qText = document.createElement("div");
  qText.className = "qa-question";
  qText.innerText = questionText;

  const aLabel = document.createElement("div");
  aLabel.className = "qa-label";
  aLabel.innerText = "AI Answer";

  const aText = document.createElement("div");
  aText.className = "qa-answer";
  aText.innerText = "Generating answer...";

  row.appendChild(qLabel);
  row.appendChild(qText);
  row.appendChild(aLabel);
  row.appendChild(aText);
  qaList.appendChild(row);
  qaList.scrollTop = qaList.scrollHeight;

  return aText;
}

function getQaSessionId() {
  // [pk680sh] Session ID viaže históriu AI chatu na študenta, test a konkrétnu otázku.
  const questionId = document.getElementById("question_id").value || "none";
  const sessionPart = testSession || "no-session";
  return `main-${studentId}-${sessionPart}-q${questionId}`;
}

function formatAiAnswer(rawText) {
  // [pk680sh] Markdown odpoveď z AI sa pred vložením do stránky bezpečne vyčistí cez DOMPurify.
  const text = String(rawText || "").trim();
  if (!text) {
    return "<p>No answer.</p>";
  }

  const withCustomHeadings = text
    .replace(/\r\n/g, "\n")
    .split("\n")
    .map((line) => {
      const headingMatch = line.match(/^\s*\*\*(.+?)\*\*\s*$/);
      if (headingMatch) {
        return `### ${headingMatch[1]}`;
      }
      return line;
    })
    .join("\n");

  const rendered = marked.parse(withCustomHeadings, {
    breaks: true,
    gfm: true
  });

  return DOMPurify.sanitize(rendered);
}

async function sendQaQuestion() {
  // [pk680sh] Odošle otázku do AI endpointu spolu s aktuálnym kódom a posledným výstupom programu.
  const input = document.getElementById("chat-input");
  const sendBtn = document.getElementById("send-chat");
  const questionId = document.getElementById("question_id").value;
  const message = (input.value || "").trim();

  if (!message || interactionBusy) return;

  const answerBlock = createQaRow(message);
  if (!answerBlock) return;

  input.value = "";

  const originalText = sendBtn.innerText;
  setInteractionBusy(true);
  sendBtn.innerText = "Generating answer...";

  const code = codeMirrorEditor ? codeMirrorEditor.getValue() : "";
  // [pk680sh] Ak vznikla chyba, AI dostane chybový výpis; inak dostane posledný výstup programu.
  const studentOutput = latestStudentError || latestStudentOutput;

  try {
    const response = await fetch("/api/ask_llm", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: getQaSessionId(),
        question_id: questionId,
        student_code: code,
        student_output: studentOutput,
        student_id: studentId,
        test_session: testSession,
        message
      })
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      answerBlock.innerText = `Error (${response.status}): ${data.error || "Failed to get a response."}`;
      return;
    }

    answerBlock.innerHTML = formatAiAnswer(data.response || "No answer.");
  } catch (e) {
    answerBlock.innerText = "Network error while communicating with AI.";
  } finally {
    setInteractionBusy(false);
    sendBtn.innerText = originalText;
  }
}

document.getElementById("submit-answer").addEventListener("click", async () => {
  if (interactionBusy) return;

  const code = codeMirrorEditor.getValue();
  const question_id = document.getElementById("question_id").value;
  const resultBox = document.getElementById("output-box");
  const resultMessage = document.getElementById("result-message");

  const submitBtn = document.getElementById("submit-answer");
  const originalSubmitText = submitBtn.innerText;
  let keepLocked = false;

  setInteractionBusy(true);
  submitBtn.innerText = "Evaluating...";

  resultMessage.innerText = "";
  resultBox.innerText = "";
  resultBox.style.display = "none";
  let dots = 0;
  const thinkingTimer = setInterval(() => {
    dots = (dots + 1) % 4;
    resultMessage.innerText = `Model is thinking${".".repeat(dots)}`;
  }, 350);

  const payload = {
    student_id: studentId,
    question_id,
    code,
    test_type: "main",
  };

  if (testSession) payload.test_session = testSession;

  try {
    const response = await fetch("/api/test/answer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    
    const result = await response.json().catch(() => ({}));

    if (!response.ok) {
      resultMessage.innerText = `Error (${response.status}): ${result.error || result.message || "Submission failed."}`;
      return;
    }

    const runtimeErrorText = (result.student_error || "").trim();
    const studentOutputText = String(result.student_output || "").trim();

    // [pk680sh] Posledný výstup alebo chyba sa uchová pre následné otázky v AI chate.
    latestStudentError = runtimeErrorText;
    latestStudentOutput = studentOutputText;

    const hasExecutionError = Boolean(result.error_type) || Boolean(result.student_error);
    const isCorrectByBackend = Boolean(result.correct) && !hasExecutionError;

    const inputText = String(result.execution_input || "").trim();

    const normalizeForCompare = (value) =>
      String(value || "")
        .replace(/\r\n/g, "\n")
        .trim();

    const normalizedInput = normalizeForCompare(inputText);
    const normalizedStudentOutput = normalizeForCompare(studentOutputText);

    const outputIsSameAsInput =
      normalizedInput &&
      normalizedStudentOutput &&
      (
        normalizedStudentOutput === normalizedInput ||
        normalizedInput.includes(`= ${normalizedStudentOutput}`)
      );

    let outputText = "";

    if (runtimeErrorText) {
      outputText = runtimeErrorText;
    } else if (!isCorrectByBackend && studentOutputText && outputIsSameAsInput) {
      outputText = "Your output is the same as the original hidden input. It looks like the input was printed without being transformed.";
    } else if (!isCorrectByBackend && studentOutputText) {
      outputText = studentOutputText;
    }

    resultBox.innerText = outputText;
    resultBox.style.display = outputText ? "block" : "none";

    if (isCorrectByBackend) {
      resultMessage.innerText = "✔️ Correct!";
    } else if (result.message) {
      resultMessage.innerText = result.message;
    } else if (hasExecutionError) {
      if (runtimeErrorText) {
        resultMessage.innerText = `❌ Incorrect! ${runtimeErrorText}`;
      } else {
        resultMessage.innerText = "❌ Incorrect! The code produced an execution error.";
      }
    } else {
      resultMessage.innerText = "❌ Incorrect!";
    }

    const shouldShowNext = Boolean(isCorrectByBackend) || Boolean(result.show_solution);

    if (result.show_solution && result.solution_code) {
      document.getElementById("solution-box").style.display = "block";
      document.getElementById("solution-code").innerText = result.solution_code;
    }

    if (shouldShowNext) {
      keepLocked = true;
      document.getElementById("submit-answer").style.display = "none";
      document.getElementById("idk-answer").style.display = "none";
      document.getElementById("next-question").style.display = "inline-block";
    }

    const qaUnlocked = Boolean(result.qa_unlocked);
    // [pk680sh] Backend odomkne AI chat až po splnení pravidiel pre aktuálnu otázku.
    setQaVisibility(qaUnlocked);
  } catch (e) {
    resultMessage.innerText = "Network or server error during evaluation.";
  } finally {
    clearInterval(thinkingTimer);
    submitBtn.innerText = originalSubmitText;
    setInteractionBusy(false);
  }
});

document.getElementById("idk-answer").addEventListener("click", async () => {
  if (interactionBusy) return;

  const question_id = document.getElementById("question_id").value;
  const resultMessage = document.getElementById("result-message");
  const resultBox = document.getElementById("output-box");
  const idkBtn = document.getElementById("idk-answer");

  const originalIdkText = idkBtn.innerText;
  let keepLocked = false;
  setInteractionBusy(true);
  idkBtn.innerText = "Submitting...";

  resultMessage.innerText = "";
  resultBox.innerText = "";
  resultBox.style.display = "none";

  const payload = {
    student_id: studentId,
    question_id,
    test_type: "main",
    question_type: "code",
    action: "dont_know"
  };

  if (testSession) payload.test_session = testSession;

  try {
    const response = await fetch("/api/test/answer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    const result = await response.json().catch(() => ({}));

    if (!response.ok) {
      resultMessage.innerText = `Error (${response.status}): ${result.error || result.message || "Submission failed."}`;
      return;
    }

    resultMessage.innerText = result.message || "Question was marked as 'I don't know'.";

    if (result.show_solution && result.solution_code) {
      document.getElementById("solution-box").style.display = "block";
      document.getElementById("solution-code").innerText = result.solution_code;
    }

    keepLocked = true;
    document.getElementById("submit-answer").style.display = "none";
    document.getElementById("idk-answer").style.display = "none";
    document.getElementById("next-question").style.display = "inline-block";
    setQaVisibility(false);
  } catch (e) {
    resultMessage.innerText = "Network or server error during submission.";
  } finally {
    idkBtn.innerText = originalIdkText;
    if (!keepLocked) {
      setInteractionBusy(false);
    }
  }
});

document.getElementById("next-question").addEventListener("click", async () => {
  await fetchQuestionFromServer();
});
