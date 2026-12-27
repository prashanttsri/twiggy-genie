import { api, getToken, node, setToken } from "./api.js";
import { createActivityPanel, renderDishCard, renderRestaurantCard } from "./components/cards.js";
import { renderLiveCart, renderOrderTracker, renderSafetyStatus } from "./components/cart.js";
import { renderSidebarOrders } from "./components/sidebar.js";

const el = id => document.getElementById(id);

let profile = null;
let currentCart = { items: [], total: 0, eta: 0 };
let busy = false;
let authMode = "signup";
let pendingPreview = false;
let speakReplies = false;
let trackController = null;
let trackedOrderId = null;

const trackerEls = {
  card: el("trackerCard"),
  badge: el("trackerBadge"),
  meta: el("trackerMeta"),
  steps: el("trackerSteps"),
  cancelBtn: el("cancelOrderBtn"),
};

function updateStage(stage) {
  const pill = el("stagePill");
  pill.textContent = stage;
  pill.hidden = false;
}

function updateCartUI(cart) {
  currentCart = cart || { items: [], total: 0, eta: 0 };
  renderSafetyStatus(el("safetyStatus"), profile, currentCart);
  renderLiveCart(el("cart"), currentCart, profile, {
    onChangeQty: async (line, nextQty) => {
      if (busy) return;
      try {
        const res =
          nextQty <= 0
            ? await api("cart/items", "POST", { dishId: line.dishId, quantity: 1, mode: "remove" })
            : await api("cart/items", "POST", { dishId: line.dishId, quantity: nextQty, mode: "set" });
        updateCartUI(await res.json());
        hidePreview();
      } catch (e) {
        appendNotice(e.message, true);
      }
    },
  });
  el("clearCartBtn").hidden = !currentCart.items.length;
  el("preview").hidden = pendingPreview || !currentCart.items.length;
}

function showPreview(p) {
  pendingPreview = true;
  el("previewBox").hidden = false;
  el("preview").hidden = true;
  if (p.challenge) {
    el("previewTitle").textContent = "Second confirmation (above ₹2,000)";
    el("previewCopy").textContent = `Your order total is ₹${p.total}. Please confirm a second time to place this order.`;
  } else {
    el("previewTitle").textContent = "Ready to place?";
    el("previewCopy").textContent = `Total ₹${p.total}${p.eta ? " · " + p.eta + " min ETA" : ""}. Confirm to place this order.`;
  }
}

function hidePreview() {
  pendingPreview = false;
  el("previewBox").hidden = true;
  el("preview").hidden = !currentCart.items.length;
}

function appendNotice(text, isError = false) {
  hideWelcome();
  const box = node(el("thread"), "article", "", "msg-assistant");
  node(box, "p", text, "msg-text" + (isError ? " msg-error" : ""));
  box.scrollIntoView({ block: "nearest" });
}

function hideWelcome() {
  const w = el("welcomeState");
  if (w) w.hidden = true;
}

async function addDishFromCard(dish, btn) {
  if (busy) return;
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = "Adding...";
  try {
    const res = await api("cart/items", "POST", { dishId: dish.id, quantity: 1, mode: "add" });
    updateCartUI(await res.json());
    updateStage("CART");
    btn.textContent = "Added ✓";
    setTimeout(() => {
      btn.textContent = orig;
      btn.disabled = false;
    }, 1200);
  } catch (e) {
    appendNotice(e.message, true);
    btn.textContent = orig;
    btn.disabled = false;
  }
}

async function openRestaurantMenu(rest, btn) {
  btn.disabled = true;
  try {
    const data = await (await api(`restaurants/${rest.id}/menu`)).json();
    hideWelcome();
    const box = node(el("thread"), "article", "", "msg-assistant");
    node(box, "p", `Eligible menu from ${rest.name} (${data.dishes.length} safe dishes):`, "msg-text");
    const grid = node(box, "div", "", "cards-grid");
    for (const d of data.dishes.slice(0, 6)) {
      renderDishCard(grid, d, addDishFromCard);
    }
    box.scrollIntoView({ block: "nearest" });
  } catch (e) {
    appendNotice(e.message, true);
  } finally {
    btn.disabled = false;
  }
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
    ? "Sign in with your saved delivery profile."
    : "Set your city and food preferences to start ordering.";
  el("primarySubmit").textContent = isLogin ? "Sign in" : "Create account";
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
  setAuthMode("signup");
  form.onsubmit = e => {
    e.preventDefault();
    auth(authMode === "login");
  };
}

async function loadOrders() {
  const existing = el("usualChip");
  if (existing) existing.remove();
  try {
    const { orders } = await (await api("orders")).json();
    renderSidebarOrders(el("sidebarOrders"), orders, oid => {
      watchOrder(oid);
      el("desk").dataset.tab = "cart";
      syncMobileTabs("cart");
    });
    if (!orders || !orders.length || !orders[0].items.length) return;
    const dish = orders[0].items[0].name.split(" (")[0];
    const chip = document.createElement("button");
    chip.type = "button";
    chip.id = "usualChip";
    chip.className = "chip chip-usual";
    chip.textContent = "Your usual: " + dish;
    chip.onclick = () => send("order " + dish);
    el("quickChips").prepend(chip);
    if (orders[0].status !== "DELIVERED" && orders[0].status !== "CANCELLED") {
      watchOrder(orders[0].orderId);
    }
  } catch (e) {
    console.warn("Could not load orders:", e.message);
  }
}

async function enter() {
  profile = await (await api("profile")).json();
  const cart = await (await api("cart")).json();
  el("summary").textContent = [
    profile.city,
    profile.diet,
    "₹" + profile.budget + " budget",
    ...(profile.allergens || []),
  ].join(" · ");
  el("locationPill").textContent = profile.city + " · " + profile.diet;
  el("locationPill").hidden = false;
  el("entry").hidden = true;
  el("desk").hidden = false;
  el("logout").hidden = false;
  updateStage("DISCOVERY");
  updateCartUI(cart);
  loadOrders();
}

async function auth(isLogin) {
  try {
    el("notice").textContent = "";
    const d = Object.fromEntries(new FormData(el("auth")));
    const body = { email: d.email, password: d.password };
    if (!isLogin) {
      body.profile = {
        city: d.city,
        diet: d.diet,
        address: d.address,
        budget: +d.budget,
        allergens: d.allergens
          .split(",")
          .map(x => x.trim())
          .filter(Boolean),
      };
    }
    const res = await (await api(isLogin ? "login" : "signup", "POST", body)).json();
    setToken(res.token);
    await enter();
  } catch (e) {
    el("notice").textContent = e.message;
  }
}

function speakText(text) {
  if (!speakReplies || !("speechSynthesis" in window) || !text.trim()) return;
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = "en-IN";
  window.speechSynthesis.speak(utter);
}

const ORDER_ID_RE = /\bOrder ([a-f0-9]{20}) is (PLACED|ACCEPTED|PREPARING|OUT_FOR_DELIVERY|DELIVERED|CANCELLED)/;

async function watchOrder(orderId) {
  if (trackedOrderId === orderId && trackController) return;
  if (trackController) trackController.abort();
  trackedOrderId = orderId;
  const controller = new AbortController();
  trackController = controller;
  let lastStatus = null;
  try {
    const response = await fetch("/api/orders/" + orderId + "/stream", {
      headers: { Authorization: "Bearer " + getToken() },
      signal: controller.signal,
    });
    if (!response.ok || !response.body) return;
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buf = "";
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buf += chunk.value;
      const events = buf.split("\n\n");
      buf = events.pop();
      for (const raw of events) {
        if (!raw.startsWith("data: ")) continue;
        const order = JSON.parse(raw.slice(6));
        renderOrderTracker(trackerEls, order);
        updateStage("TRACKING");
        if (lastStatus && order.status !== lastStatus) {
          appendNotice(`Live update: Order ${order.orderId} is now ${order.status}.`);
          loadOrders();
        }
        lastStatus = order.status;
      }
    }
  } catch (e) {
    if (e.name !== "AbortError") console.warn("Tracking stream ended:", e.message);
  } finally {
    if (trackController === controller) trackController = null;
  }
}

async function send(text) {
  if (busy || !text.trim()) return;
  busy = true;
  el("sendBtn").disabled = true;
  el("message").value = "";
  hideWelcome();
  node(el("thread"), "article", text, "msg-user").scrollIntoView({ block: "nearest" });

  const box = node(el("thread"), "article", "", "msg-assistant");
  const activity = createActivityPanel(box);
  const answer = node(box, "p", "", "msg-text");
  const cardsHost = node(box, "div", "", "cards-section");

  let sawPreview = false;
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
        if (!line.trim()) continue;
        const event = JSON.parse(line);
        if (event.trace) activity.addTrace(event.trace);
        if (event.state) updateStage(event.state);
        if (event.cards) {
          if (event.cards.dishes && event.cards.dishes.length) {
            const dGrid = node(cardsHost, "div", "", "cards-grid");
            for (const d of event.cards.dishes) renderDishCard(dGrid, d, addDishFromCard);
          }
          if (event.cards.restaurants && event.cards.restaurants.length) {
            const rGrid = node(cardsHost, "div", "", "cards-grid");
            for (const r of event.cards.restaurants) renderRestaurantCard(rGrid, r, openRestaurantMenu);
          }
        }
        if (event.preview) {
          sawPreview = true;
          showPreview(event.preview);
        }
        if (event.delta) answer.textContent += event.delta;
        if (event.cart) updateCartUI(event.cart);
        if (event.error) {
          answer.textContent = event.error;
          answer.classList.add("msg-error");
        }
      }
      box.scrollIntoView({ block: "nearest" });
    }
    if (!activity.hasSteps()) activity.element.remove();
    if (!cardsHost.children.length) cardsHost.remove();
    if (!sawPreview && pendingPreview) hidePreview();
    if (speakReplies) speakText(answer.textContent);
    const match = ORDER_ID_RE.exec(answer.textContent);
    if (match) {
      hidePreview();
      watchOrder(match[1]);
      loadOrders();
    }
  } catch (e) {
    answer.textContent = e.message;
    answer.classList.add("msg-error");
  } finally {
    busy = false;
    el("sendBtn").disabled = false;
  }
}

function syncMobileTabs(tab) {
  for (const b of document.querySelectorAll(".mobile-tab")) {
    b.classList.toggle("active", b.dataset.tab === tab);
  }
}

// Event Wiring
el("tabSignup").onclick = () => setAuthMode("signup");
el("tabLogin").onclick = () => setAuthMode("login");
el("auth").onsubmit = e => {
  e.preventDefault();
  auth(authMode === "login");
};
el("logout").onclick = () => {
  setToken("");
  location.reload();
};
el("composer").onsubmit = e => {
  e.preventDefault();
  send(el("message").value);
};
el("preview").onclick = () => send("preview");
el("confirmOrderBtn").onclick = () => send("yes");
el("cancelPreviewBtn").onclick = () => {
  hidePreview();
  send("no");
};
el("clearCartBtn").onclick = async () => {
  try {
    const res = await api("cart", "DELETE");
    updateCartUI(await res.json());
    hidePreview();
  } catch (e) {
    appendNotice(e.message, true);
  }
};
el("newChatBtn").onclick = async () => {
  try {
    await api("chat/reset", "POST");
    el("thread").replaceChildren();
    const w = node(el("thread"), "div", "", "welcome-state");
    w.id = "welcomeState";
    node(w, "p", "Tell Genie what you're craving", "welcome-title");
    node(w, "p", "Start a fresh request — your cart and safety profile stay intact.", "welcome-sub");
    hidePreview();
    updateStage("DISCOVERY");
  } catch (e) {
    appendNotice(e.message, true);
  }
};
el("cancelOrderBtn").onclick = () => {
  if (trackedOrderId) send("cancel " + trackedOrderId);
};
for (const chip of document.querySelectorAll(".chip[data-prompt]")) {
  chip.onclick = () => send(chip.dataset.prompt);
}
for (const tabBtn of document.querySelectorAll(".mobile-tab")) {
  tabBtn.onclick = () => {
    const tab = tabBtn.dataset.tab;
    el("desk").dataset.tab = tab;
    syncMobileTabs(tab);
  };
}

// Edit Profile
el("editProfile").onclick = async () => {
  if (busy) return;
  const form = el("auth");
  try {
    const p = await (await api("profile")).json();
    for (const [name, value] of Object.entries(p)) {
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
    el("cancelProfile").hidden = false;
    el("notice").textContent = "";
    el("entryTitle").textContent = "Delivery & dietary profile";
    el("entrySubtitle").textContent = "Saving preferences clears the current cart and preview.";
    el("primarySubmit").textContent = "Save preferences";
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
        hidePreview();
        restoreAuthForm();
        await enter();
      } catch (err) {
        el("notice").textContent = err.message;
      }
    };
  } catch (err) {
    appendNotice(err.message, true);
  }
};
el("cancelProfile").onclick = () => {
  restoreAuthForm();
  el("entry").hidden = true;
  el("desk").hidden = false;
};

// Voice Ordering (Web Speech API)
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
const voiceBtn = el("voiceBtn");
const speakToggle = el("speakToggle");

if (!SpeechRec) {
  voiceBtn.disabled = true;
  voiceBtn.title = "Voice input not supported in this browser";
} else {
  const recognition = new SpeechRec();
  recognition.lang = "en-IN";
  recognition.interimResults = false;
  recognition.onresult = event => {
    const transcript = event.results[0][0].transcript;
    voiceBtn.classList.remove("active");
    send(transcript);
  };
  recognition.onerror = () => voiceBtn.classList.remove("active");
  recognition.onend = () => voiceBtn.classList.remove("active");
  voiceBtn.onclick = () => {
    if (busy) return;
    if (voiceBtn.classList.contains("active")) recognition.stop();
    else {
      voiceBtn.classList.add("active");
      recognition.start();
    }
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

if (getToken()) enter().catch(() => setToken(""));
