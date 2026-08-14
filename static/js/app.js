const form = document.getElementById("radar-form");
const generateBtn = document.getElementById("generate-btn");
const btnLabel = generateBtn.querySelector(".btn-label");
const btnSpinner = generateBtn.querySelector(".btn-spinner");
const errorBanner = document.getElementById("error-banner");
const stepsSection = document.getElementById("steps");
const resultsSection = document.getElementById("results");
const formCard = document.getElementById("form-card");

let currentSource = null;
let currentBrief = null;
let currentFilename = null;

function setStep(step, status) {
  const el = document.querySelector(`.step[data-step="${step}"]`);
  if (!el) return;
  el.classList.remove("active", "done");
  if (status === "start") el.classList.add("active");
  if (status === "done") el.classList.add("done");
}

function resetSteps() {
  document.querySelectorAll(".step").forEach((el) => el.classList.remove("active", "done"));
}

function showError(message) {
  errorBanner.textContent = message;
  errorBanner.hidden = false;
}

function hideError() {
  errorBanner.hidden = true;
  errorBanner.textContent = "";
}

function setLoading(isLoading) {
  generateBtn.disabled = isLoading;
  btnLabel.textContent = isLoading ? "Generating…" : "Generate brief";
  btnSpinner.hidden = !isLoading;
}

function fillList(id, items) {
  const ul = document.getElementById(id);
  ul.innerHTML = "";
  (items || []).forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    ul.appendChild(li);
  });
}

function renderBrief(brief) {
  document.getElementById("result-competitor").textContent = brief.competitor || "";
  document.getElementById("result-segment").textContent = (brief.market_segment || "").toUpperCase();
  document.getElementById("result-positioning").textContent = brief.positioning || "";
  document.getElementById("result-target-market").textContent = brief.target_market || "";
  document.getElementById("result-pricing").textContent = brief.pricing || "";

  const ts = brief.generated_at ? new Date(brief.generated_at) : new Date();
  document.getElementById("result-timestamp").textContent = "Generated " + ts.toLocaleString();

  fillList("result-features", brief.features);
  fillList("result-strengths", brief.strengths);
  fillList("result-weaknesses", brief.weaknesses);
  fillList("result-gaps", brief.market_gaps);
  fillList("result-recommendations", brief.recommendations);

  resultsSection.hidden = false;
  resultsSection.scrollIntoView({ behavior: "smooth", block: "start" });
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  hideError();

  const competitor = document.getElementById("competitor").value.trim();
  const segment = document.getElementById("segment").value.trim();
  if (!competitor || !segment) return;

  if (currentSource) currentSource.close();

  resultsSection.hidden = true;
  stepsSection.hidden = false;
  resetSteps();
  setLoading(true);

  const url = `/api/generate?competitor=${encodeURIComponent(competitor)}&segment=${encodeURIComponent(segment)}`;
  const source = new EventSource(url);
  currentSource = source;

  source.addEventListener("step", (e) => {
    const data = JSON.parse(e.data);
    setStep(data.step, data.status);
  });

  source.addEventListener("complete", (e) => {
    const data = JSON.parse(e.data);
    currentBrief = data.brief;
    currentFilename = data.filename;
    renderBrief(data.brief);
    setLoading(false);
    source.close();
  });

  source.addEventListener("error", (e) => {
    let message = "Something went wrong. Check your connection and try again.";
    if (e.data) {
      try {
        message = JSON.parse(e.data).message || message;
      } catch (_) {}
    }
    showError(message);
    setLoading(false);
    stepsSection.hidden = true;
    source.close();
  });
});

document.getElementById("download-btn").addEventListener("click", () => {
  if (!currentBrief) return;
  const blob = new Blob([JSON.stringify(currentBrief, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = currentFilename || "radar_brief.json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
});

document.getElementById("reset-btn").addEventListener("click", () => {
  resultsSection.hidden = true;
  stepsSection.hidden = true;
  form.reset();
  formCard.scrollIntoView({ behavior: "smooth", block: "start" });
});
