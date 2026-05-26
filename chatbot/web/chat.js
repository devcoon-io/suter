// Point this at your Worker. For local dev: http://localhost:8787
const WORKER_URL = "http://localhost:8787";

const messagesEl = document.getElementById("messages");
const form = document.getElementById("form");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");
const resetBtn = document.getElementById("reset");

/** @type {{role: "user"|"assistant", content: string}[]} */
let history = [];

function addMessage(role, text, { thinking = false } = {}) {
  const el = document.createElement("div");
  el.className = `msg ${role === "user" ? "user" : "bot"}`;
  if (thinking) el.classList.add("thinking");
  el.textContent = text;
  messagesEl.appendChild(el);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return el;
}

function addError(text) {
  const el = document.createElement("div");
  el.className = "msg error";
  el.textContent = text;
  messagesEl.appendChild(el);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function autosize() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 160) + "px";
}
input.addEventListener("input", autosize);

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    form.requestSubmit();
  }
});

resetBtn.addEventListener("click", () => {
  history = [];
  messagesEl.innerHTML = "";
  input.focus();
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;

  input.value = "";
  autosize();
  sendBtn.disabled = true;

  addMessage("user", text);
  history.push({ role: "user", content: text });

  const botEl = addMessage("assistant", "", { thinking: true });

  try {
    const res = await fetch(WORKER_URL, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ messages: history }),
    });

    if (!res.ok || !res.body) {
      const err = await res.text().catch(() => "");
      botEl.remove();
      addError(`Error ${res.status}: ${err || "request failed"}`);
      sendBtn.disabled = false;
      return;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let acc = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      acc += decoder.decode(value, { stream: true });
      botEl.textContent = acc;
      messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    botEl.classList.remove("thinking");
    history.push({ role: "assistant", content: acc });
  } catch (err) {
    botEl.remove();
    addError(`Network error: ${err.message}`);
  } finally {
    sendBtn.disabled = false;
    input.focus();
  }
});

input.focus();
