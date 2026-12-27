import { node } from "../api.js";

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
