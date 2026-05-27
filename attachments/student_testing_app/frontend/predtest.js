let questionQueue = [];
let currentIndex = 0;
let studentId = null;
let answeredCurrent = false;
let questionStartTime = null;

function decodeQuestionText(raw) {
    if (!raw) return "";
    return String(raw).replace(/#/g, "\n").replace(/~/g, "\t");
}

window.onload = async () => {
    studentId = localStorage.getItem("student_id");
    if (!studentId) {
        alert("Please log in first.");
        window.location.href = "/login.html";
        return;
    }
    await startTest(); // načítaj queue + index zo servera
};

async function startTest() {
    const response = await fetch("/api/test/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: studentId })
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        alert("Failed to load the test: " + (data.error || response.status));
        return;
    }

    if (data.redirect_to === "main") {
        window.location.href = "/hlavnytest.html";
        return;
    }

    if (data.redirect_to === "analysis") {
        window.location.href = "/analyza.html";
        return;
    }

    questionQueue = data.questions || [];
    currentIndex = Number.isInteger(data.current_index) ? data.current_index : 0;

    console.log("startTest -> currentIndex:", currentIndex, "len:", questionQueue.length);
    showQuestion();
}

function showQuestion() {
    console.log("showQuestion -> currentIndex:", currentIndex, "len:", questionQueue.length);

    if (currentIndex >= questionQueue.length) {
        // categories už máme uložené v startTest() pri redirect_to === "main"
        window.location.href = "/hlavnytest.html";
        return;
    }

    answeredCurrent = false;

    const question = questionQueue[currentIndex];
    questionStartTime = Date.now();

    const decoded = decodeQuestionText(question.instruction);
    const lines = decoded.split("\n");

    document.getElementById("question-text").innerText = lines[0] || "";

    const codeLines = lines.slice(1).join("\n").trim();
    const codeBlock = document.getElementById("question-code");
    const codeElement = codeBlock.querySelector("code");

    if (codeLines.length > 0) {
        codeElement.textContent = codeLines;
        Prism.highlightElement(codeElement);
        codeBlock.style.display = "block";
    } else {
        codeBlock.style.display = "none";
    }

    document.getElementById("category").innerHTML = `<strong>Category:</strong> ${question.category}`;
    document.getElementById("question_id").value = question.id;
    document.getElementById("result-message").innerText = "";
    document.getElementById("question-counter").innerText = `${currentIndex + 1}/${questionQueue.length}`;

    const container = document.getElementById("mcq-options");
    container.className = "mcq";
    container.innerHTML = "";

    const letters = ["A", "B", "C", "D", "E"];
    letters.forEach(letter => {
        const text = (letter === "E") ? "I don't know" : question.mcq[letter];
        if (!text) return;

        const label = document.createElement("label");
        label.className = "mcq-item";

        const input = document.createElement("input");
        input.type = "radio";
        input.name = "mcq";
        input.value = letter;

        const span = document.createElement("span");
        span.className = "mcq-text";
        span.textContent = `${letter}) ${text}`;

        label.appendChild(input);
        label.appendChild(span);
        container.appendChild(label);
    });

    const submitBtn = document.getElementById("submit-answer");
    const nextBtn = document.getElementById("next-question");

    submitBtn.style.display = "inline-block";
    submitBtn.disabled = false;
    nextBtn.style.display = "none";
}

// zafarbenie boxov po odpovedi
function colorOptions(userChoice, correctLetter) {
    const options = document.querySelectorAll(".mcq-item");

    options.forEach(opt => {
        const radio = opt.querySelector("input[type='radio']");
        const letter = radio.value;

        opt.classList.add("is-disabled");
        radio.disabled = true;

        if (letter === correctLetter) opt.classList.add("is-correct");
        if (letter === userChoice && userChoice !== correctLetter) opt.classList.add("is-wrong");
    });
}

// Odoslanie odpovede – jeden pokus
document.getElementById("submit-answer").addEventListener("click", async () => {
    if (answeredCurrent) return;

    const submitBtn = document.getElementById("submit-answer");
    const nextBtn = document.getElementById("next-question");
    const resultMsg = document.getElementById("result-message");

    const selected = document.querySelector("input[name='mcq']:checked");
    if (!selected) {
        alert("Please select an answer.");
        return;
    }

    submitBtn.disabled = true;

    const question_id = questionQueue[currentIndex].id;
    const userChoice = selected.value;
    const responseTimeMs = questionStartTime ? (Date.now() - questionStartTime) : null;

    console.log("response_time_ms", responseTimeMs);
    console.log("send answer for question_id", question_id, "index", currentIndex);

    const response = await fetch("/api/test/answer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            student_id: studentId,
            question_id,
            question_type: "mcq",
            test_type: "predtest",
            selected_option: userChoice,
            response_time_ms: responseTimeMs
        })
    });

    const result = await response.json();

    if (!response.ok) {
        resultMsg.innerText = `Error (${response.status}): ${result.error || result.message || "An error occurred while evaluating the answer."}`;
        submitBtn.disabled = false;
        return;
    }

    const correctLetter = (result.correct_option || "").trim().toUpperCase();

    if (result.correct === true) {
        resultMsg.innerText = "✔️ Correct!";
    } else if (result.correct === false) {
        resultMsg.innerText = (userChoice === "E") ? "🟡I don't know" : "❌ Incorrect!";
    } else if (result.message) {
        resultMsg.innerText = result.message;
    }

    colorOptions(userChoice, correctLetter);

    answeredCurrent = true;
    submitBtn.style.display = "none";
    nextBtn.style.display = "inline-block";
});

// Ďalšia otázka – nech rozhodne backend (žiadny lokálny ++)
document.getElementById("next-question").addEventListener("click", async () => {
    await startTest(); // backend už má zvýšený current_index v Session
});
