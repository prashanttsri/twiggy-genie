import { node } from "../api.js";

export function renderConversationList(container, conversations, activeId, handlers) {
  container.replaceChildren();
  if (!conversations || !conversations.length) {
    node(container, "p", "Your chats will appear here.", "sidebar-empty");
    return;
  }
  for (const conv of conversations) {
    const row = node(container, "div", "", "conv-item" + (conv.id === activeId ? " active" : ""));
    const openBtn = node(row, "button", conv.title || "New conversation", "conv-open");
    openBtn.type = "button";
    openBtn.title = conv.title;
    openBtn.onclick = () => handlers.onOpen(conv.id);

    const actions = node(row, "div", "", "conv-actions");
    const renBtn = node(actions, "button", "✎", "conv-act");
    renBtn.type = "button";
    renBtn.title = "Rename conversation";
    renBtn.setAttribute("aria-label", "Rename conversation");
    renBtn.onclick = e => {
      e.stopPropagation();
      handlers.onRename(conv);
    };

    const delBtn = node(actions, "button", "×", "conv-act danger");
    delBtn.type = "button";
    delBtn.title = "Delete conversation";
    delBtn.setAttribute("aria-label", "Delete conversation");
    delBtn.onclick = e => {
      e.stopPropagation();
      handlers.onDelete(conv.id);
    };
  }
}

export function renderSidebarOrders(container, orders, onSelectOrder) {
  container.replaceChildren();
  if (!orders || !orders.length) {
    node(container, "p", "No past orders yet.", "sidebar-empty");
    return;
  }
  for (const order of orders) {
    const btn = node(container, "button", "", "sidebar-order");
    btn.type = "button";
    const first = order.items && order.items[0] ? order.items[0].name.split(" (")[0] : "Order";
    const top = node(btn, "div", "", "sidebar-order-top");
    node(top, "span", order.restaurantName || first, "sidebar-order-title");
    node(
      top,
      "span",
      order.status.replace(/_/g, " "),
      "badge " + (order.status === "DELIVERED" ? "badge-safe" : order.status === "CANCELLED" ? "badge-danger" : "badge-spice")
    );
    node(btn, "div", `${first} · ₹${order.total}`, "sidebar-order-sub");
    btn.onclick = () => onSelectOrder(order.orderId);
  }
}
