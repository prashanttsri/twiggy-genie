import { node } from "../api.js";

const FRIENDLY_LABELS = {
  view_cart: "Checking your cart",
  search_restaurants: "Searching open restaurants",
  get_menu: "Validating menu & allergens",
  add_to_cart: "Updating your cart",
  preview_order: "Generating secure preview",
  place_order: "Submitting confirmed order",
  track_order: "Reading live order status",
  cancel_order: "Cancelling order",
};

export function createActivityPanel(parent) {
  const wrap = node(parent, "details", "", "activity-panel");
  const summary = node(wrap, "summary", "", "activity-summary");
  node(summary, "span", "Agent activity", "activity-title");
  const countBadge = node(summary, "span", "0 steps", "activity-count");

  const steps = node(wrap, "ul", "", "activity-steps");
  const techWrap = node(wrap, "div", "", "trace-list");
  let count = 0;

  return {
    addTrace(t) {
      count += 1;
      countBadge.textContent = count + (count === 1 ? " step" : " steps");
      const li = node(steps, "li", "", t.status === "error" ? "step-err" : "step-ok");
      node(li, "span", t.status === "error" ? "!" : "✓", "step-icon");
      node(li, "span", FRIENDLY_LABELS[t.tool] || t.tool, "step-label");
      node(li, "span", t.ms + " ms", "step-meta");

      const row = node(techWrap, "div", "", "trace-row");
      const head = node(row, "div", "", "trace-head");
      node(head, "code", t.tool, "trace-tool");
      const badges = node(head, "div", "", "trace-badges");
      node(badges, "span", t.status === "error" ? "ERR" : "OK", "badge " + (t.status === "error" ? "badge-danger" : "badge-safe"));
      node(badges, "span", t.count + " res", "badge badge-muted");
      node(badges, "span", t.ms + " ms", "badge badge-muted");
      node(badges, "span", "#" + t.id, "badge badge-muted");
      if (t.args && Object.keys(t.args).length) {
        node(row, "pre", JSON.stringify(t.args), "trace-args");
      }
    },
    hasSteps() {
      return count > 0;
    },
    element: wrap,
  };
}

export function renderDishCard(parent, d, onAdd) {
  const card = node(parent, "div", "", "rec-card dish-card");
  const top = node(card, "div", "", "rec-head");
  const titleWrap = node(top, "div", "", "rec-title-wrap");
  const dotCls = d.veg_type === "veg" ? "diet-dot veg" : d.veg_type === "egg" ? "diet-dot egg" : "diet-dot nonveg";
  node(titleWrap, "span", "", dotCls);
  node(titleWrap, "strong", d.name, "rec-name");
  node(top, "span", "₹" + d.price, "rec-price");

  node(card, "div", d.restaurant + " · " + d.eta + " min · ★ " + d.rating, "rec-sub");

  const tags = node(card, "div", "", "tag-row");
  if (d.jain_friendly) node(tags, "span", "Jain", "badge badge-safe");
  if (d.spice_level > 0) node(tags, "span", "Spice " + d.spice_level + "/5", "badge badge-spice");
  if (d.allergens && d.allergens.length) {
    node(tags, "span", "Contains: " + d.allergens.join(", "), "badge badge-muted");
  } else {
    node(tags, "span", "No listed allergens", "badge badge-safe");
  }

  if (d.reason) {
    node(card, "p", d.reason, "rec-reason");
  }

  const actions = node(card, "div", "", "rec-actions");
  const btn = node(actions, "button", "Add to cart", "btn btn-sm btn-primary");
  btn.type = "button";
  btn.onclick = () => onAdd(d, btn);
  return card;
}

export function renderRestaurantCard(parent, r, onMenu) {
  const card = node(parent, "div", "", "rec-card rest-card");
  const top = node(card, "div", "", "rec-head");
  node(top, "strong", r.name, "rec-name");
  node(top, "span", r.is_open ? "Open" : "Closed", "badge " + (r.is_open ? "badge-safe" : "badge-danger"));
  node(card, "div", `${r.cuisine} · ${r.city} · ★ ${r.rating} · ${r.eta} min · From ₹${r.price}`, "rec-sub");
  const actions = node(card, "div", "", "rec-actions");
  const btn = node(actions, "button", "View menu", "btn btn-sm btn-outline");
  btn.type = "button";
  btn.onclick = () => onMenu(r, btn);
  return card;
}
