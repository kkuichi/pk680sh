function getAdminToken() {
  let adminToken = sessionStorage.getItem("admin_token");

  if (!adminToken) {
    adminToken = prompt("Enter admin token:");
    if (adminToken) {
      sessionStorage.setItem("admin_token", adminToken);
    }
  }

  return adminToken;
}

document.addEventListener("DOMContentLoaded", () => {
  loadSummaryCharts();
});

async function loadSummaryCharts() {
  const summaryContainer = document.getElementById("feedback-summary");
  const chartContainer = document.getElementById("charts-section");
  const openAnswersContainer = document.getElementById("open-answers-section");
  const adminToken = getAdminToken();

  chartContainer.innerHTML = "";
  openAnswersContainer.innerHTML = "";

  if (!adminToken) {
    summaryContainer.innerHTML = "<p>Admin token was not provided.</p>";
    return;
  }

  const res = await fetch("/admin/feedback/summary", {
    headers: {
      "X-Admin-Token": adminToken
    }
  });

  if (res.status === 401) {
    sessionStorage.removeItem("admin_token");
    summaryContainer.innerHTML = "<p>Invalid admin token.</p>";
    return;
  }

  if (!res.ok) {
    let errorMessage = "Failed to load questionnaire results.";
    try {
      const errorData = await res.json();
      if (errorData.error) {
        errorMessage = errorData.error;
      }
    } catch (error) {
      console.error("Failed to parse error response:", error);
    }
    summaryContainer.innerHTML = `<p>${errorMessage}</p>`;
    return;
  }

  const { summary, open_answers, total_responses } = await res.json();

  Object.entries(summary).forEach(([question, answers]) => {
    renderChart(chartContainer, question, answers);
  });

  renderSummaryInsights(summary, total_responses);
  renderOpenAnswers(open_answers);
}

function renderChart(container, question, answers) {
  const canvasId = `chart-${question}`;

  const wrapper = document.createElement("div");
  wrapper.style.marginBottom = "30px";
  wrapper.style.background = "#fafafa";
  wrapper.style.border = "1px solid #e0e0e0";
  wrapper.style.borderRadius = "8px";
  wrapper.style.padding = "15px";
  wrapper.style.boxShadow = "0 2px 6px rgba(0,0,0,0.05)";

  const heading = document.createElement("h3");
  heading.textContent = formatQuestionLabel(question);
  heading.style.marginBottom = "10px";
  heading.style.fontSize = "1.1em";
  heading.style.color = "#333";

  const canvas = document.createElement("canvas");
  canvas.id = canvasId;
  canvas.classList.add("feedback-chart");
  canvas.style.maxHeight = "200px";
  canvas.style.width = "100%";

  wrapper.appendChild(heading);
  wrapper.appendChild(canvas);
  container.appendChild(wrapper);

  const ctx = canvas.getContext("2d");

  new Chart(ctx, {
    type: "bar",
    data: {
      labels: Object.keys(answers),
      datasets: [{
        label: "Answers (%)",
        data: Object.values(answers),
        backgroundColor: "#4caf50",
        borderRadius: 4,
        barThickness: 22
      }]
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (context) => `${context.label}: ${context.raw}%`
          }
        }
      },
      scales: {
        x: {
          ticks: { callback: (val) => `${val}%` },
          max: 100,
          grid: { display: false }
        },
        y: {
          ticks: {
            font: { size: 13 }
          },
          grid: { display: false }
        }
      }
    }
  });
}

function formatQuestionLabel(key) {
  return {
    gender: "What is your gender?",
    age: "How old are you?",
    experience: "What is your programming experience?",
    field_of_study: "What is your field of study?",
    understand_questions: "Did you understand the tasks?",
    easy_navigation: "Was the application intuitive for you to use?",
    motivation_level: "How would you rate your motivation during the test?",
    helpful_feedback: "Did the feedback on your answers help you?",
    overall_usefulness: "Was the test useful for you?",
    difficulty_match: "Do you think the tasks matched your level appropriately?",
    improved_skills: "Do you think your programming skills improved?",
    time_spent: "Approximately how much time did you spend completing the test?",
    future_interest: "Would you like to solve more tasks like these in the future?",
    ui_satisfaction: "Were you satisfied with the visual style and design of the application?",
    hints_helpful: "Did the hints help you move closer to the correct solution?",
    hints_clear: "Were the hints clear and understandable?",
    // [pk680sh] Tieto polia patria k vyhodnoteniu AI chatu a adaptívnych nápovedí.
    chat_understanding: "Did the AI question-answer chat help you better understand your mistake?",
    chat_relevance: "Were the answers from the AI chat relevant to your question and task?",
    preferred_support: "Which support feature was more useful for you?",
    combined_support_effect: "Did the combination of hints and AI chat improve your overall learning experience?",
    hints_best_part: "What was the most useful aspect of the hints?",
    chat_best_or_problematic: "What was the most useful or problematic aspect of the AI question-answer chat?",
    improvement_suggestion: "Do you have any suggestions for improvement?"
  }[key] || key;
}

function renderSummaryInsights(summary, total) {
  const container = document.getElementById("feedback-summary");

  const helper = (key, label, all = false) => {
    const obj = summary[key];
    if (!obj) {
      return "";
    }

    if (all) {
      return `<li><strong>${label}:</strong><ul style="margin-top: 4px;">${Object.entries(obj)
        .map(([k, v]) => `<li>${k}: ${v}%</li>`)
        .join("")}</ul></li>`;
    }

    const maxEntry = Object.entries(obj).sort((a, b) => b[1] - a[1])[0];
    if (maxEntry) {
      return `<li><strong>${label}:</strong> ${maxEntry[0]} (${maxEntry[1]}%)</li>`;
    }

    return "";
  };

  let avgAge = "N/A";
  if (summary.age) {
    let totalAgeSum = 0;

    for (const [ageStr, percent] of Object.entries(summary.age)) {
      const age = parseInt(ageStr, 10);
      if (!Number.isNaN(age)) {
        totalAgeSum += age * (percent / 100);
      }
    }

    avgAge = Math.round(totalAgeSum);
  }

  // [pk680sh] V prehľade sa zobrazujú aj metriky pre AI chat a kombinovanú podporu.
  container.innerHTML = `
    <ul>
      ${helper("gender", "Gender distribution", true)}
      <li><strong>Average age:</strong> ${avgAge}</li>
      ${helper("experience", "Experience level")}
      ${helper("understand_questions", "Understanding of the tasks")}
      ${helper("easy_navigation", "Ease of using the application")}
      ${helper("motivation_level", "Motivation level")}
      ${helper("helpful_feedback", "Usefulness of answer feedback")}
      ${helper("overall_usefulness", "Overall usefulness of the application")}
      ${helper("improved_skills", "Improvement in programming")}
      ${helper("time_spent", "Time spent on the test")}
      ${helper("future_interest", "Interest in using the application again")}
      ${helper("hints_helpful", "Hints helped")}
      ${helper("hints_clear", "Hints were clear")}
      ${helper("chat_understanding", "AI chat improved understanding")}
      ${helper("chat_relevance", "AI chat relevance")}
      ${helper("preferred_support", "Preferred support feature")}
      ${helper("combined_support_effect", "Combined effect of hints and AI chat")}
    </ul>
    <p><strong>Total respondents:</strong> ${total}</p>
  `;
}

function renderOpenAnswers(openAnswers) {
  const container = document.getElementById("open-answers-section");

  if (!openAnswers) {
    container.innerHTML = "<p>No open answers available.</p>";
    return;
  }

  const sections = Object.entries(openAnswers)
    .filter(([, answers]) => Array.isArray(answers) && answers.length > 0)
    .map(([key, answers]) => {
      const items = answers
        .map((answer) => `
          <div style="background: #fafafa; border: 1px solid #e0e0e0; border-radius: 8px; padding: 12px; margin-bottom: 10px; box-shadow: 0 2px 6px rgba(0,0,0,0.05);">
            ${escapeHtml(answer)}
          </div>
        `)
        .join("");

      return `
        <section style="margin-bottom: 30px;">
          <h3 style="margin-bottom: 12px; color: #333;">${formatQuestionLabel(key)}</h3>
          ${items}
        </section>
      `;
    });

  container.innerHTML = sections.length > 0
    ? sections.join("")
    : "<p>No open answers available.</p>";
}

function escapeHtml(value) {
  const div = document.createElement("div");
  div.textContent = value;
  return div.innerHTML;
}
