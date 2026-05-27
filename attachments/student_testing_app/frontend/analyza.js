document.addEventListener("DOMContentLoaded", () => {
  const backButton = document.querySelector(".btn[href='/']");
  if (backButton) {
    backButton.addEventListener("click", () => {
      localStorage.removeItem("main_test_session");
    });
  }

  const studentId = localStorage.getItem("student_id");

  if (!studentId) {
    document.getElementById("analysis-content").innerHTML = `
      <p>❌ Missing student data</p>
      <p>Prosím, prihlás sa znova.</p>
    `;
    return;
  }

  fetch("/api/test/analysis", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      student_id: studentId,
    }),
  })
    .then(async (res) => {
      const data = await res.json();
      return { ok: res.ok, data };
    })
    .then(({ ok, data }) => {
      if (!ok || data.error) {
        document.getElementById("analysis-content").innerHTML = `
          <p>❌ ${data.error || "Failed to load analysis."}</p>
          <p>Prosím, absolvuj najprv test.</p>
        `;
        return;
      }

      if (data.test_session) {
        localStorage.setItem("main_test_session", data.test_session);
      }

      const {
        session_id,
        correct_answers,
        incorrect_answers,
        total_questions,
        student_accuracy,
        percentile_rank,
        feedback_submitted,
        category_breakdown,
        strongest_category,
        weakest_category,
        recommendation
      } = data;

      document.getElementById("analysis-content").innerHTML = `
        <div class="analysis-grid">
          <div class="analysis-card">
            <h3>Celkový výsledok</h3>
            <div class="result-block">
              <div class="text-info">
                <p>Správne odpovede: <strong>${correct_answers} z ${total_questions}</strong></p>
                <p>Chybné odpovede: <strong>${incorrect_answers}</strong></p>
                <p>Správnosť: <strong>${student_accuracy}%</strong></p>
                <p>Percentil: <strong>${percentile_rank}%</strong></p>
              </div>
              <div class="chart-wrapper">
                <canvas id="circleChart"></canvas>
              </div>
            </div>
          </div>

          <div class="analysis-card">
            <h3>Zhrnutie výkonu</h3>
            <div class="strength-box">
              <p>${buildPerformanceSummary(strongest_category, weakest_category, recommendation)}</p>
            </div>
          </div>
        </div>

        <div class="analysis-card full-width-card">
          <h3>Výkonnosť podľa kategórií</h3>
          <div class="category-chart-wrapper">
            <canvas id="categoryBarChart"></canvas>
          </div>
          <div class="category-table-wrapper">
            ${renderCategoryTable(category_breakdown)}
          </div>
        </div>

        <div class="analysis-card full-width-card">
          <div class="analysis-actions">
            ${
              feedback_submitted
                ? `<p class="feedback-info"><strong>Feedback už bol odoslaný. Ďakujeme.</strong></p>`
                : `<a href="/feedback.html" class="btn action-btn">Feedback</a>`
            }
            <button id="reset-test-btn" class="btn action-btn">Start New Attempt</button>
          </div>
        </div>
      `;

      try {
        renderCircleChart(correct_answers, incorrect_answers);
        renderCategoryBarChart(category_breakdown);
      } catch (chartError) {
        console.error("Chart rendering error:", chartError);
      }

      const resetBtn = document.getElementById("reset-test-btn");
      if (resetBtn) {
        resetBtn.addEventListener("click", async () => {
          try {
            const res = await fetch("/api/main_test/new_attempt", {
              method: "POST",
              headers: {
                "Content-Type": "application/json",
              },
              body: JSON.stringify({
                student_id: studentId
              }),
            });

            const result = await res.json();

            if (!res.ok || result.error) {
              alert(result.error || "Failed to start new attempt.");
              return;
            }

            if (result.test_session) {
              localStorage.setItem("main_test_session", result.test_session);
            }

            window.location.href = "/hlavnytest.html";
          } catch (err) {
            alert("Server connection error.");
          }
        });
      }
    })
    .catch(() => {
      document.getElementById("analysis-content").innerHTML = `
        <p>❌ Server connection error.</p>
      `;
    });
});

function renderCircleChart(correct, incorrect) {
  const canvas = document.getElementById("circleChart");
  if (!canvas) return;

  if (typeof Chart === "undefined") {
    console.warn("Chart.js is not loaded. Skipping circle chart.");
    return;
  }

  const ctx = canvas.getContext("2d");

  new Chart(ctx, {
    type: "doughnut",
    data: {
      labels: ["Správne", "Chybné"],
      datasets: [{
        data: [correct, incorrect],
        backgroundColor: ["#4caf50", "#e57373"],
        borderWidth: 1
      }]
    },
    options: {
      responsive: true,
      plugins: {
        legend: { position: "bottom" },
        tooltip: {
          callbacks: {
            label: function (context) {
              return `${context.label}: ${context.raw}`;
            }
          }
        }
      }
    }
  });
}

function renderCategoryBarChart(categoryBreakdown) {
  const canvas = document.getElementById("categoryBarChart");
  if (!canvas || !categoryBreakdown || !categoryBreakdown.length) return;
  
  if (typeof Chart === "undefined") {
    console.warn("Chart.js is not loaded. Skipping circle chart.");
    return;
  }
  
  const ctx = canvas.getContext("2d");

  new Chart(ctx, {
    type: "bar",
    data: {
      labels: categoryBreakdown.map(item => item.category),
      datasets: [{
        label: "Úspešnosť v kategórii (%)",
        data: categoryBreakdown.map(item => item.accuracy),
        backgroundColor: "#2196f3",
        borderRadius: 6
      }]
    },
    options: {
      responsive: true,
      plugins: {
        legend: { display: false }
      },
      scales: {
        y: {
          beginAtZero: true,
          max: 100
        }
      }
    }
  });
}

function renderCategoryTable(categoryBreakdown) {
  if (!categoryBreakdown || !categoryBreakdown.length) {
    return `<p>Rozpis kategórií zatiaľ nie je dostupný.</p>`;
  }

  return `
    <table class="category-table">
      <thead>
        <tr>
          <th>Kategória</th>
          <th>Správne</th>
          <th>Chybné</th>
          <th>Spolu</th>
          <th>Úspešnosť</th>
        </tr>
      </thead>
      <tbody>
        ${categoryBreakdown.map(item => `
          <tr>
            <td>${item.category}</td>
            <td>${item.correct_answers}</td>
            <td>${item.incorrect_answers}</td>
            <td>${item.total_answers}</td>
            <td>${item.accuracy}%</td>
          </tr>
        `).join("")}
      </tbody>
    </table>
  `;
}

function buildPerformanceSummary(strongestCategory, weakestCategory, recommendation) {
  if (!strongestCategory && !weakestCategory) {
    return "Zatiaľ nie je dostupné dostatočné množstvo údajov na textové zhrnutie výsledku.";
  }

  if (strongestCategory && weakestCategory && strongestCategory !== weakestCategory) {
    return `
      Najväčšie rezervy sa ukázali v oblasti <strong>${weakestCategory}</strong>.<br>
      Relatívne lepšie výsledky si dosiahol v oblasti <strong>${strongestCategory}</strong>.<br>
      ${recommendation || `Odporúčame zamerať sa najmä na precvičovanie oblasti ${weakestCategory}.`}
    `;
  }

  return `
    Tvoje výsledky boli naprieč kategóriami pomerne vyrovnané.<br>
    Pokračuj v ďalšom teste pre presnejšie odporúčanie.
  `;
}