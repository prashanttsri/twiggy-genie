import { node } from "../api.js";

const ORDER_FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

export function renderSafetyStatus(container, profile, cart) {
  container.replaceChildren();
  if (!profile) return;
  const dietLabel =
    profile.diet === "veg"
      ? "Veg safe"
      : profile.diet === "jain"
      ? "Jain safe"
      : profile.diet === "eggetarian"
      ? "Egg OK"
      : "Non-veg";
  node(container, "span", "✓ " + dietLabel, "badge badge-safe");
  if (profile.allergens && profile.allergens.length) {
    node(container, "span", "✓ No " + profile.allergens.join(", "), "badge badge-safe");
  }
  const total = cart ? cart.total : 0;
  const over = total > profile.budget;
  node(
    container,
    "span",
    `₹${total} / ₹${profile.budget}`,
    "badge " + (over ? "badge-danger" : "badge-muted")
  );
}

export function renderLiveCart(container, cart, profile, handlers) {
  container.replaceChildren();
  if (!cart || !cart.items.length) {
    const empty = node(container, "div", "", "empty-state");
    node(empty, "p", "Your cart is empty.", "empty-title");
    node(empty, "p", "Ask Genie for a dish or tap Add to cart on a recommendation.", "empty-sub");
    return;
  }

  const meta = node(container, "div", "", "cart-restaurant-meta");
  node(meta, "strong", cart.restaurantName || "Selected restaurant", "cart-rest-name");
  if (profile && profile.address) {
    node(meta, "span", "Deliver to: " + profile.address, "cart-address");
  } else if (profile) {
    node(meta, "span", "City: " + profile.city, "cart-address");
  }

  for (const line of cart.items) {
    const row = node(container, "div", "", "cart-line");
    const info = node(row, "div", "", "cart-line-info");
    node(info, "span", line.name, "cart-line-name");
    node(info, "span", `₹${line.price} each`, "cart-line-unit");

    const controls = node(row, "div", "", "qty-stepper");
    const dec = node(controls, "button", "−", "qty-btn");
    dec.type = "button";
    dec.setAttribute("aria-label", "Decrease quantity");
    dec.onclick = () => handlers.onChangeQty(line, line.quantity - 1);

    node(controls, "span", String(line.quantity), "qty-val");

    const inc = node(controls, "button", "+", "qty-btn");
    inc.type = "button";
    inc.setAttribute("aria-label", "Increase quantity");
    inc.onclick = () => handlers.onChangeQty(line, line.quantity + 1);

    node(row, "span", "₹" + line.quantity * line.price, "cart-line-price");
  }

  const breakdown = node(container, "div", "", "cart-total");
  node(breakdown, "span", "Total ₹" + cart.total, "cart-total-amount");
  node(breakdown, "span", cart.eta + " min ETA", "cart-eta");

  if (cart.total > 2000) {
    node(container, "p", "Orders above ₹2,000 require a second confirmation before placing.", "high-value-note");
  }
}

export function renderOrderTracker(els, order) {
  els.card.hidden = false;
  els.badge.textContent = order.status;
  els.badge.className =
    "tracker-badge" +
    (order.status === "DELIVERED"
      ? " delivered"
      : order.status === "CANCELLED"
      ? " cancelled"
      : "");
  els.meta.textContent =
    "#" + order.orderId.slice(0, 8) + " · ₹" + order.total + " · " + order.eta + " min";
  const idx = ORDER_FLOW.indexOf(order.status);
  for (const li of els.steps.querySelectorAll("li")) {
    const stepIdx = ORDER_FLOW.indexOf(li.dataset.step);
    li.classList.toggle("done", idx >= 0 && stepIdx < idx);
    li.classList.toggle("current", stepIdx === idx && order.status !== "CANCELLED");
  }
  els.cancelBtn.hidden = order.status !== "PLACED";
}
