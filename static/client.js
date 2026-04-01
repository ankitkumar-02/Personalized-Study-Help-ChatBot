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
const MAX_UPLOAD_BYTES = 8 * 1024 * 1024;

const setStatus = (message, isError = false) => {
  statusEl.textContent = message;
  statusEl.classList.toggle("error", isError);
};

const escapeHtml = (value = "") =>
  String(value)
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
  const chips = [`Detected: ${source.resolvedType}`, `${source.charactersExtracted} chars extracted`];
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
  const values = takeaways?.length ? takeaways : ["No key takeaways were detected. Try a text-richer source for better outputs."];
  document.getElementById("takeawayList").innerHTML = values
    .map((item) => `<div class="stack-item">${escapeHtml(item)}</div>`)
    .join("");
};

const renderReviewPlan = (items) => {
  const values = items?.length ? items : ["Review the summary first, then ask the chatbot for clarifications and examples."];
  document.getElementById("reviewPlan").innerHTML = values
    .map((item) => `<div class="stack-item">${escapeHtml(item)}</div>`)
    .join("");
};

const renderTopics = (topics) => {
  const values = topics?.length
    ? topics
    : [{ topic: "Topic extraction unavailable", reason: "The source had limited readable text.", confidence: "Low signal" }];
  document.getElementById("topicList").innerHTML = values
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
  const values = resources?.length
    ? resources
    : [{ type: "Web", title: "No recommendations yet", reason: "Try analyzing a richer source to unlock tailored recommendations.", url: "https://duckduckgo.com/" }];
  document.getElementById("resourceList").innerHTML = values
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
      <strong>${result.verdict.toUpperCase()}</strong> | Score ${result.score}/100<br />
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

const renderQuiz = (quiz) => {
  const quizList = document.getElementById("quizList");
  quizList.innerHTML = "";
  if (!quiz?.length) {
    quizList.innerHTML = '<div class="stack-item">Quiz generation needs more extracted content. Try another source or ask the chatbot for practice questions.</div>';
    return;
  }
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

const detectContentTypeFromFile = (fileName = "") => {
  const lower = fileName.toLowerCase();
  if (lower.endsWith(".pdf")) {
    return "pdf";
  }
  if (lower.endsWith(".zip")) {
    return "archive";
  }
  if (/\.(png|jpg|jpeg|gif|webp|bmp)$/i.test(lower)) {
    return "image";
  }
  if (/\.(mp3|wav|m4a|ogg|aac|flac)$/i.test(lower)) {
    return "audio";
  }
  if (/\.(mp4|mov|avi|mkv|webm)$/i.test(lower)) {
    return "video";
  }
  if (/\.(txt|md|json|csv)$/i.test(lower)) {
    return "text";
  }
  return "auto";
};

const renderResults = (payload) => {
  activeSessionId = payload.sessionId;
  document.getElementById("sourceTitle").textContent = payload.source.title || "Study source";
  document.getElementById("summaryText").textContent = payload.summary;
  renderMeta(payload.source);
  renderNotes(payload.source);
  renderTakeaways(payload.takeaways || []);
  renderReviewPlan(payload.reviewPlan || []);
  renderTopics(payload.topics || []);
  renderResources(payload.recommendations || []);
  renderQuiz(payload.quiz || []);
  document.getElementById("chatLog").innerHTML =
    '<div class="chat-bubble assistant">I am ready. Ask about the summary, test prep, topic comparisons, or key details from the source.</div>';
  resultsEl.classList.remove("hidden");
  resultsEl.scrollIntoView({ behavior: "smooth", block: "start" });
};

const buildAnalyzePayload = async () => {
  if (selectedUpload) {
    const base64 = await fileToBase64(selectedUpload);
    return {
      contentType: contentTypeInput.value,
      sourceUrl: sourceUrlInput.value.trim(),
      learningGoal: learningGoalInput.value.trim(),
      inlineFile: {
        name: selectedUpload.name,
        contentType: selectedUpload.type || "application/octet-stream",
        data: base64,
      },
    };
  }

  const sourceUrl = sourceUrlInput.value.trim();
  if (!sourceUrl) {
    throw new Error("Please add a source URL, local path, or upload a file first.");
  }

  return {
    contentType: contentTypeInput.value,
    sourceUrl,
    learningGoal: learningGoalInput.value.trim(),
  };
};

const analyzeSource = async () => {
  analyzeBtn.disabled = true;
  analyzeBtn.textContent = "Analyzing...";
  setStatus(selectedUpload ? "Uploading your file and building the study pack..." : "Fetching the source and building the study pack...");

  try {
    const requestBody = await buildAnalyzePayload();
    const response = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(requestBody),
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

const handleSelectedFiles = (files) => {
  const [file] = files || [];
  if (!file) {
    return;
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    setStatus("The selected file is too large for this demo. Please keep uploads below 8 MB.", true);
    fileInput.value = "";
    return;
  }
  setSelectedUpload(file);
  sourceUrlInput.value = "";
  contentTypeInput.value = detectContentTypeFromFile(file.name);
};

fileInput.addEventListener("change", (event) => handleSelectedFiles(event.target.files));

dropZone.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropZone.classList.add("dragover");
});

dropZone.addEventListener("dragleave", () => {
  dropZone.classList.remove("dragover");
});

dropZone.addEventListener("drop", (event) => {
  event.preventDefault();
  dropZone.classList.remove("dragover");
  handleSelectedFiles(event.dataTransfer.files);
});

dropZone.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    fileInput.click();
  }
});

sampleBtn.addEventListener("click", () => {
  sourceUrlInput.value = DEFAULT_PDF_PATH;
  setSelectedUpload(null);
  setStatus("Using the provided PDF path.");
});

sourceUrlInput.addEventListener("input", () => {
  if (sourceUrlInput.value.trim()) {
    setSelectedUpload(null);
  }
});

learningGoalInput.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    analyzeSource();
  }
});

document.getElementById("chatInput").addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    askChat();
  }
});

analyzeBtn.addEventListener("click", analyzeSource);
chatBtn.addEventListener("click", askChat);

sourceUrlInput.value = DEFAULT_PDF_PATH;
