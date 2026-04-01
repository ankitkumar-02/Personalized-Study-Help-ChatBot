const analyzeBtn = document.getElementById("analyzeBtn");
const chatBtn = document.getElementById("chatBtn");
const sampleBtn = document.getElementById("sampleBtn");
const contentTypeInput = document.getElementById("contentType");
const sourceUrlInput = document.getElementById("sourceUrl");
const learningGoalInput = document.getElementById("learningGoal");
const statusEl = document.getElementById("status");
const resultsEl = document.getElementById("results");
const quizTemplate = document.getElementById("quizTemplate");
const fileInput = document.getElementById("fileInput");
const dropZone = document.getElementById("dropZone");
const selectedFileEl = document.getElementById("selectedFile");

let activeSessionId = "";
let selectedUpload = null;

const DEFAULT_PDF_PATH = "D:\\hackathon\\Untitled document.pdf";

const setStatus = (message, isError = false) => {
  statusEl.textContent = message;
  statusEl.classList.toggle("error", isError);
};

const escapeHtml = (value = "") =>
  value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

const setSelectedUpload = (file) => {
  selectedUpload = file;
  if (file) {
    selectedFileEl.textContent = `Selected upload: ${file.name} (${Math.max(1, Math.round(file.size / 1024))} KB)`;
    setStatus(`Ready to analyze ${file.name}.`);
  } else {
    selectedFileEl.textContent = "No file selected yet.";
  }
};

const fileToBase64 = (file) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || "");
      resolve(result.includes(",") ? result.split(",")[1] : result);
    };
    reader.onerror = () => reject(new Error("Could not read the selected file."));
    reader.readAsDataURL(file);
  });

const renderMeta = (source) => {
  const container = document.getElementById("sourceMeta");
  const chips = [
    `Detected: ${source.resolvedType}`,
    `${source.charactersExtracted} chars extracted`,
  ];
  if (source.metadata?.pageCount) {
    chips.push(`${source.metadata.pageCount} pages`);
  }
  if (source.metadata?.entryCount) {
    chips.push(`${source.metadata.entryCount} archive entries`);
  }
  container.innerHTML = chips.map((chip) => `<span class="meta-chip">${escapeHtml(chip)}</span>`).join("");
};

const renderNotes = (source) => {
  const notesEl = document.getElementById("sourceNotes");
  const notes = source.notes || [];
  notesEl.innerHTML = notes.length
    ? notes.map((note) => `<li>${escapeHtml(note)}</li>`).join("")
    : "<li>No special extraction notes for this source.</li>";
};

const renderTakeaways = (takeaways) => {
  document.getElementById("takeawayList").innerHTML = takeaways
    .map((item) => `<div class="stack-item">${escapeHtml(item)}</div>`)
    .join("");
};

const renderReviewPlan = (items) => {
  document.getElementById("reviewPlan").innerHTML = (items || [])
    .map((item) => `<div class="stack-item">${escapeHtml(item)}</div>`)
    .join("");
};

const renderTopics = (topics) => {
  document.getElementById("topicList").innerHTML = topics
    .map(
      (topic) => `
        <article class="topic-card">
          <h3>${escapeHtml(topic.topic)}</h3>
          <p>${escapeHtml(topic.reason)}</p>
          <span class="topic-confidence">${escapeHtml(topic.confidence)}</span>
        </article>
      `
    )
    .join("");
};

const renderResources = (resources) => {
  document.getElementById("resourceList").innerHTML = resources
    .map(
      (resource) => `
        <article class="resource-card">
          <span class="topic-chip">${escapeHtml(resource.type)}</span>
          <h3>${escapeHtml(resource.title)}</h3>
          <p>${escapeHtml(resource.reason)}</p>
          <a href="${escapeHtml(resource.url)}" target="_blank" rel="noreferrer">Open resource</a>
        </article>
      `
    )
    .join("");
};

const renderQuiz = (quiz) => {
  const quizList = document.getElementById("quizList");
  quizList.innerHTML = "";
  quiz.forEach((question) => {
    const fragment = quizTemplate.content.cloneNode(true);
    const card = fragment.querySelector(".quiz-card");
    card.dataset.questionId = question.id;
    fragment.querySelector(".quiz-prompt").textContent = question.prompt;
    const submitButton = fragment.querySelector(".quiz-submit");
    submitButton.addEventListener("click", () => submitQuizAnswer(card, question.id));
    quizList.appendChild(fragment);
  });
};

const appendChatBubble = (role, text) => {
  const log = document.getElementById("chatLog");
  const bubble = document.createElement("div");
  bubble.className = `chat-bubble ${role}`;
  bubble.textContent = text;
  log.appendChild(bubble);
  log.scrollTop = log.scrollHeight;
};

const submitQuizAnswer = async (card, questionId) => {
  const answerInput = card.querySelector(".quiz-answer");
  const feedback = card.querySelector(".quiz-feedback");
  const answer = answerInput.value.trim();
  if (!answer) {
    feedback.textContent = "Write your answer first so I can evaluate it.";
    feedback.classList.remove("hidden");
    feedback.classList.add("needs-work");
    return;
  }

  const button = card.querySelector(".quiz-submit");
  button.disabled = true;
  button.textContent = "Checking...";

  try {
    const response = await fetch("/api/quiz/answer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sessionId: activeSessionId, questionId, answer }),
    });
    const payload = await response.json();
    if (!response.ok || !payload.ok) {
      throw new Error(payload.error || "Could not evaluate the answer.");
    }
    const result = payload.result;
    feedback.classList.remove("hidden");
    feedback.classList.toggle("needs-work", !result.isCorrect);
    feedback.innerHTML = `
      <strong>${result.verdict.toUpperCase()}</strong> · Score ${result.score}/100<br />
      ${escapeHtml(result.reasoning)}<br />
      <em>${escapeHtml(result.answerGuide)}</em>
    `;
  } catch (error) {
    feedback.classList.remove("hidden");
    feedback.classList.add("needs-work");
    feedback.textContent = error.message;
  } finally {
    button.disabled = false;
    button.textContent = "Check Answer";
  }
};

const renderResults = (payload) => {
  activeSessionId = payload.sessionId;
  document.getElementById("sourceTitle").textContent = payload.source.title || "Study source";
  document.getElementById("summaryText").textContent = payload.summary;
  renderMeta(payload.source);
  renderNotes(payload.source);
  renderTakeaways(payload.takeaways || []);
  renderTopics(payload.topics || []);
  renderResources(payload.recommendations || []);
  renderQuiz(payload.quiz || []);
  document.getElementById("chatLog").innerHTML = `
    <div class="chat-bubble assistant">I’m ready. Ask about the summary, test prep, topic comparisons, or key details from the source.</div>
  `;
  resultsEl.classList.remove("hidden");
  resultsEl.scrollIntoView({ behavior: "smooth", block: "start" });
};

const analyzeSource = async () => {
  const sourceUrl = sourceUrlInput.value.trim();
  if (!sourceUrl) {
    setStatus("Please add a source URL or local file path first.", true);
    return;
  }

  analyzeBtn.disabled = true;
  analyzeBtn.textContent = "Analyzing...";
  setStatus("Fetching the source, extracting content, and building your study pack...");

  try {
    const response = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        contentType: contentTypeInput.value,
        sourceUrl,
        learningGoal: learningGoalInput.value.trim(),
      }),
    });
    const payload = await response.json();
    if (!response.ok || !payload.ok) {
      throw new Error(payload.error || "Analysis failed.");
    }
    renderResults(payload);
    setStatus("Study pack ready.");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    analyzeBtn.disabled = false;
    analyzeBtn.textContent = "Build My Study Pack";
  }
};

const askChat = async () => {
  const input = document.getElementById("chatInput");
  const question = input.value.trim();
  if (!activeSessionId) {
    setStatus("Analyze a source before using the chatbot.", true);
    return;
  }
  if (!question) {
    return;
  }

  chatBtn.disabled = true;
  chatBtn.textContent = "Thinking...";
  appendChatBubble("user", question);
  input.value = "";

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sessionId: activeSessionId, question }),
    });
    const payload = await response.json();
    if (!response.ok || !payload.ok) {
      throw new Error(payload.error || "Chat failed.");
    }
    appendChatBubble("assistant", payload.answer);
  } catch (error) {
    appendChatBubble("assistant", error.message);
  } finally {
    chatBtn.disabled = false;
    chatBtn.textContent = "Ask Study Atlas";
  }
};

analyzeBtn.addEventListener("click", analyzeSource);
chatBtn.addEventListener("click", askChat);

sourceUrlInput.value = "D:\\hackathon\\Untitled document.pdf";
