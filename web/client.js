const el = id => document.getElementById(id);
let token = sessionStorage.getItem("twiggy") || "";
let busy = false;
let authMode = "signup";

async function api(path, method = "GET", data) {
  const response = await fetch("/api/" + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + token
    },
    body: data ? JSON.stringify(data) : undefined
  });
  if (!response.ok) throw Error((await response.json()).detail || "Request failed");
  return response;
}

function item(parent, tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  parent.append(node);
  return node;
}

function showCart(cart) {
  const panel = el("cart");
  panel.replaceChildren();
  if (!cart.items.length) {
    item(panel, "p", "Your cart is empty.", "cart-empty");
    return;
  }
  for (const line of cart.items) {
    const row = item(panel, "div", "", "cart-line");
    item(row, "span", line.quantity + " × " + line.name);
    item(row, "span", "₹" + line.quantity * line.price, "cart-line-price");
  }
  const footer = item(panel, "div", "", "cart-total");
  item(footer, "span", "Total ₹" + cart.total);
  item(footer, "span", cart.eta + " min", "cart-eta");
}

function setAuthMode(mode) {
  authMode = mode;
  const isLogin = mode === "login";
  el("tabSignup").classList.toggle("active", !isLogin);
  el("tabSignup").setAttribute("aria-selected", String(!isLogin));
  el("tabLogin").classList.toggle("active", isLogin);
  el("tabLogin").setAttribute("aria-selected", String(isLogin));
  el("prefs").hidden = isLogin;
  el("entryTitle").textContent = isLogin ? "Welcome back" : "Create your account";
  el("entrySubtitle").textContent = isLogin
    ? "Sign in to continue ordering with your saved preferences."
    : "Set your delivery city and food preferences to start ordering.";
  el("primarySubmit").textContent = isLogin ? "Sign in" : "Create account";
  el("login").hidden = isLogin;
  el("notice").textContent = "";
}

function restoreAuthForm() {
  const form = el("auth");
  for (const name of ["email", "password"]) {
    form.elements[name].disabled = false;
    form.elements[name].parentElement.hidden = false;
  }
  el("authTabs").hidden = false;
  el("cancelProfile").hidden = true;
  el("entry").classList.remove("editing-profile");
  setAuthMode("signup");
  form.onsubmit = e => {
    e.preventDefault();
    auth(authMode === "login");
  };
}

async function enter() {
  const p = await (await api("profile")).json();
  showCart(await (await api("cart")).json());
  const summaryText = [p.city, p.diet, "₹" + p.budget + " budget", ...p.allergens].join(" · ");
  el("summary").textContent = summaryText;
  el("locationPill").textContent = p.city + " · " + p.diet;
  el("locationPill").hidden = false;
  el("entry").hidden = true;
  el("desk").hidden = false;
  el("logout").hidden = false;
}

async function auth(login) {
  try {
    el("notice").textContent = "";
    const d = Object.fromEntries(new FormData(el("auth")));
    const body = { email: d.email, password: d.password };
    if (!login) {
      body.profile = {
        city: d.city,
        diet: d.diet,
        address: d.address,
        budget: +d.budget,
        allergens: d.allergens.split(",").map(x => x.trim()).filter(Boolean)
      };
    }
    token = (await (await api(login ? "login" : "signup", "POST", body)).json()).token;
    sessionStorage.setItem("twiggy", token);
    await enter();
  } catch (e) {
    el("notice").textContent = e.message;
  }
}

el("tabSignup").onclick = () => setAuthMode("signup");
el("tabLogin").onclick = () => setAuthMode("login");
el("auth").onsubmit = e => {
  e.preventDefault();
  auth(authMode === "login");
};
el("login").onclick = () => auth(true);
el("logout").onclick = () => {
  sessionStorage.removeItem("twiggy");
  location.reload();
};

async function send(text) {
  if (busy || !text.trim()) return;
  busy = true;
  const sendBtn = el("composer").querySelector("button");
  sendBtn.disabled = true;
  el("message").value = "";
  item(el("thread"), "article", text, "user").scrollIntoView({ block: "nearest" });
  const box = item(el("thread"), "article", "");
  const details = item(box, "details", "");
  item(details, "summary", "Tool activity");
  const answer = item(box, "p", "");
  try {
    const response = await api("chat", "POST", { message: text });
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buf = "";
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buf += chunk.value;
      const lines = buf.split("\n");
      buf = lines.pop();
      for (const line of lines) {
        const event = JSON.parse(line);
        if (event.tool) item(details, "div", event.tool);
        if (event.delta) answer.textContent += event.delta;
        if (event.cart) showCart(event.cart);
        if (event.error) answer.textContent = event.error;
      }
      box.scrollIntoView({ block: "nearest" });
    }
  } catch (e) {
    answer.textContent = e.message;
  } finally {
    busy = false;
    sendBtn.disabled = false;
  }
}

el("composer").onsubmit = e => {
  e.preventDefault();
  send(el("message").value);
};
el("preview").onclick = () => send("preview");

for (const chip of document.querySelectorAll(".chip[data-prompt]")) {
  chip.onclick = () => send(chip.dataset.prompt);
}

// Optional browser Voice Ordering (Web Speech API, zero extra dependencies)
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
let speakReplies = false;
let recognition = null;
const voiceBtn = el("voiceBtn");
const speakToggle = el("speakToggle");

function speakText(text) {
  if (!speakReplies || !("speechSynthesis" in window) || !text.trim()) return;
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = "en-IN";
  window.speechSynthesis.speak(utter);
}

if (!SpeechRec) {
  voiceBtn.disabled = true;
  voiceBtn.title = "Voice input not supported in this browser";
} else {
  recognition = new SpeechRec();
  recognition.lang = "en-IN";
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  recognition.onresult = event => {
    const transcript = event.results[0][0].transcript;
    el("message").value = transcript;
    voiceBtn.classList.remove("active");
    voiceBtn.textContent = "Mic";
    send(transcript);
  };
  recognition.onerror = () => {
    voiceBtn.classList.remove("active");
    voiceBtn.textContent = "Mic";
  };
  recognition.onend = () => {
    voiceBtn.classList.remove("active");
    voiceBtn.textContent = "Mic";
  };
  voiceBtn.onclick = () => {
    if (busy) return;
    if (voiceBtn.classList.contains("active")) {
      recognition.stop();
      return;
    }
    voiceBtn.classList.add("active");
    voiceBtn.textContent = "Stop";
    recognition.start();
  };
}

if (!("speechSynthesis" in window)) {
  speakToggle.disabled = true;
} else {
  speakToggle.onclick = () => {
    speakReplies = !speakReplies;
    speakToggle.classList.toggle("active", speakReplies);
    speakToggle.setAttribute("aria-pressed", String(speakReplies));
    if (!speakReplies) window.speechSynthesis.cancel();
  };
}

// Hook TTS into completed replies by observing new answer paragraphs
const origSend = send;
send = async text => {
  const before = el("thread").children.length;
  await origSend(text);
  if (!speakReplies) return;
  const articles = el("thread").children;
  if (articles.length > before) {
    const p = articles[articles.length - 1].querySelector("p");
    if (p) speakText(p.textContent);
  }
};

el("editProfile").onclick = async () => {
  if (busy) return;
  const form = el("auth");
  try {
    const profile = await (await api("profile")).json();
    for (const [name, value] of Object.entries(profile)) {
      if (form.elements[name]) {
        form.elements[name].value = Array.isArray(value) ? value.join(", ") : value;
      }
    }
    for (const name of ["email", "password"]) {
      form.elements[name].disabled = true;
      form.elements[name].parentElement.hidden = true;
    }
    el("authTabs").hidden = true;
    el("prefs").hidden = false;
    el("login").hidden = true;
    el("cancelProfile").hidden = false;
    el("notice").textContent = "";
    el("entryTitle").textContent = "Delivery profile";
    el("entrySubtitle").textContent = "Saving your preferences clears the current cart and preview.";
    el("primarySubmit").textContent = "Save and clear cart";
    el("desk").hidden = true;
    el("entry").hidden = false;
    form.onsubmit = async event => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(form));
      data.budget = Number(data.budget);
      data.allergens = data.allergens.split(",").map(x => x.trim()).filter(Boolean);
      try {
        await api("profile", "PUT", data);
        el("thread").replaceChildren();
        restoreAuthForm();
        await enter();
      } catch (error) {
        el("notice").textContent = error.message;
      }
    };
  } catch (error) {
    item(el("thread"), "article", error.message);
  }
};

el("cancelProfile").onclick = () => {
  restoreAuthForm();
  el("entry").hidden = true;
  el("desk").hidden = false;
};

if (token) enter().catch(() => sessionStorage.removeItem("twiggy"));
