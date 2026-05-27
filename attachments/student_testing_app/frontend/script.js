function checkAccessCode() {
    const access = sessionStorage.getItem("access_granted");
    if (!access || access !== "true") {
      if (window.location.pathname !== "/index.html" && window.location.pathname !== "/") {
        // ❌ Ak nie je povolený prístup a nie sme na indexe, presmeruj späť
        window.location.href = "/index.html";
      } else {
        showPasswordPrompt();
      }
    }
  }
  
  function showPasswordPrompt() {
    const overlay = document.createElement("div");
    overlay.style.cssText = `
      position: fixed; top: 0; left: 0; width: 100%; height: 100%;
      background-color: rgba(0,0,0,0.5);
      display: flex; justify-content: center; align-items: center;
      z-index: 9999;
    `;
  
    overlay.innerHTML = `
      <div style="
        background: white;
        padding: 30px;
        border-radius: 10px;
        box-shadow: 0 0 20px rgba(0,0,0,0.3);
        text-align: center;
        width: 300px;
      ">
        <h2>Application Access</h2>
        <input type="password" id="popup-password" placeholder="Enter password" style="
          width: 93%;
          padding: 10px;
          margin: 15px 0;
          border: 1px solid #ccc;
          border-radius: 5px;
        " />
        <button onclick="validateAccess()" style="
          padding: 10px 20px;
          background: #1c3f60;
          color: white;
          border: none;
          border-radius: 5px;
          cursor: pointer;
        ">Unlock</button>
        <p id="popup-error" style="color: red; display: none; margin-top: 10px;">❌ Incorrect password</p>
      </div>
    `;
  
    document.body.appendChild(overlay);
  }
  
  async function validateAccess() {
    const password = document.getElementById("popup-password").value;

    try {
        const response = await fetch("/api/validate-access", {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({ password })
        });

        const data = await response.json();

        if (response.ok && data.ok) {
        sessionStorage.setItem("access_granted", "true");
        location.reload();
        } else {
        document.getElementById("popup-error").style.display = "block";
        }
    } catch (error) {
        document.getElementById("popup-error").style.display = "block";
    }
    }

// LOGIN funkcia 
async function login() {
    let loginInput = document.getElementById("login").value;
    let errorMessage = document.getElementById("error-message");
    let passwordInput = document.getElementById("password").value;

    try {
        let response = await fetch("/api/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({login: loginInput,password: passwordInput})
        });

        let data = await response.json();

        if (response.ok && data.id) {
            localStorage.setItem("student_id", data.id);
            localStorage.setItem("student_test_page", data.id);

            // redirect rozhoduje backend podľa DB sessions
            if (data.redirect_to === "predtest") {
                window.location.href = "/predtest.html";
            } else if (data.redirect_to === "main") {
                window.location.href = "/hlavnytest.html";
            } else {
                window.location.href = "/analyza.html";
            }
        } else {
            errorMessage.innerText = data.error || "Unknown error.";
            errorMessage.style.display = "block";
        }
    } catch (error) {
        errorMessage.innerText = "Server connection error.";
        errorMessage.style.display = "block";
    }
}

// REGISTRÁCIA funkcia
async function register() {
    let nameInput = document.getElementById("name").value;
    let surnameInput = document.getElementById("surname").value;
    let loginInput = document.getElementById("login").value;
    let passwordInput = document.getElementById("password").value;
    let password2Input = document.getElementById("password2").value;
    let errorMessage = document.getElementById("error-message");

    let pythonExperience = document.getElementById("python_experience").value;
    let pythonFrequency = document.getElementById("python_frequency").value;
    let pythonProjects = document.getElementById("python_projects").value;
    let theoryVsPractice = document.getElementById("theory_vs_practice").value;
    let aiUsage = document.getElementById("ai_usage").value;

    if (!/^[A-Za-z0-9_.-]+$/.test(loginInput)) {
        errorMessage.innerText = "Login may contain only letters, numbers, _, . and -";
        errorMessage.style.display = "block";
        return;
    }
    

    if (passwordInput !== password2Input) {
        errorMessage.innerText = "Passwords do not match.";
        errorMessage.style.display = "block";
        return;
    }

    try {
        let response = await fetch("/api/register", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                name: nameInput,
                surname: surnameInput,
                login: loginInput,
                password: passwordInput,
                python_experience: pythonExperience,
                python_frequency: pythonFrequency,
                python_projects: pythonProjects,
                theory_vs_practice: theoryVsPractice,
                ai_usage: aiUsage
            })
        });

        let data = await response.json();

        if (response.ok) {
            alert("Registration successful!");
            window.location.href = "login.html";
        } else {
            errorMessage.innerText = data.error;
            errorMessage.style.display = "block";
        }

    } catch {
        errorMessage.innerText = "Connection error.";
        errorMessage.style.display = "block";
    }
}

// Pridanie event listenerov pri načítaní stránky
window.addEventListener("DOMContentLoaded", () => {
    const loginForm = document.getElementById("login-form");
    if (loginForm) {
        loginForm.addEventListener("submit", (e) => {
            e.preventDefault();
            login();
        });
    }

    const registerForm = document.getElementById("register-form");
    if (registerForm) {
        registerForm.addEventListener("submit", (e) => {
            e.preventDefault();
            register();
        });
    }
});