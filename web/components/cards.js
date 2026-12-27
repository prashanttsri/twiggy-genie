import { node } from "../api.js";

const FRIENDLY_LABELS = {
  view_cart: "Checked cart",
  search_restaurants: "Searched restaurants",
  get_menu: "Validated menu & allergens",
  add_to_cart: "Updated cart",
  preview_order: "Created preview",
  place_order: "Placed order",
  track_order: "Tracked order",
  cancel_order: "Cancelled order",
};

function dishImageFor(name) {
  const n = (name || "").toLowerCase();
  if (/noodle|hakka|manchurian|fried rice|schezwan|kung pao/.test(n)) return "/assets/images/noodles.jpg";
  if (/biryani|pulao|jeera rice|lemon rice/.test(n)) return "/assets/images/biryani.jpg";
  if (/pani puri|bhel|vada pav|dabeli|pav bhaji|kathi roll|roll|chaat/.test(n) && !/sprouts/.test(n)) return "/assets/images/street_food.jpg";
  if (/dosa|idli|vada|upma|sambar/.test(n)) return "/assets/images/dosa.jpg";
  if (/prawn|fish|crab|chettinad/.test(n)) return "/assets/images/seafood.jpg";
  if (/gulab|rasmalai|custard|brownie|chikki|dessert|kheer|halwa/.test(n)) return "/assets/images/dessert.jpg";
  if (/salad|quinoa|sprouts|khichdi|grilled chicken bowl/.test(n)) return "/assets/images/healthy.jpg";
  return "/assets/images/north_indian.jpg";
}

export function createActivityPanel(parent) {
  const wrap = node(parent, "details", "", "activity-panel");
  const summary = node(wrap, "summary", "", "activity-summary");
  node(summary, "span", "Agent activity", "activity-title");
  const countBadge = node(summary, "span", "0 steps", "activity-count");
  const list = node(wrap, "div", "", "activity-compact");
  let count = 0;

  return {
    addTrace(t) {
      count += 1;
      countBadge.textContent = count + (count === 1 ? " step" : " steps");
      const item = node(list, "details", "", "step-row" + (t.status === "error" ? " step-err" : ""));
      const head = node(item, "summary", "", "step-summary");
      node(head, "span", t.status === "error" ? "!" : "✓", "step-icon");
      node(head, "span", FRIENDLY_LABELS[t.tool] || t.tool, "step-label");
      node(head, "span", `${t.count} · ${t.ms} ms`, "step-meta");

      const detail = node(item, "div", "", "step-detail");
      const badges = node(detail, "div", "", "trace-badges");
      node(badges, "code", t.tool, "trace-tool");
      node(badges, "span", t.status === "error" ? "ERR" : "OK", "badge " + (t.status === "error" ? "badge-danger" : "badge-safe"));
      node(badges, "span", "#" + t.id, "badge badge-muted");
      if (t.args && Object.keys(t.args).length) {
        node(detail, "pre", JSON.stringify(t.args), "trace-args");
      }
    },
    hasSteps() {
      return count > 0;
    },
    element: wrap,
  };
}

export function renderDishCard(parent, d, onAdd) {
  const card = node(parent, "div", "", "rec-card dish-card dish-card-media");
  const imgWrap = node(card, "div", "", "dish-thumb-wrap");
  const img = document.createElement("img");
  img.src = dishImageFor(d.name);
  img.alt = d.name + " illustration";
  img.className = "dish-thumb";
  img.loading = "lazy";
  imgWrap.append(img);

  const body = node(card, "div", "", "dish-card-body");
  const top = node(body, "div", "", "rec-head");
  const titleWrap = node(top, "div", "", "rec-title-wrap");
  const dotCls = d.veg_type === "veg" ? "diet-dot veg" : d.veg_type === "egg" ? "diet-dot egg" : "diet-dot nonveg";
  node(titleWrap, "span", "", dotCls);
  node(titleWrap, "strong", d.name, "rec-name");

  node(body, "div", `${d.restaurant} · ${d.eta} min · ★ ${d.rating}`, "rec-sub");

  const tags = node(body, "div", "", "tag-row");
  if (d.jain_friendly) node(tags, "span", "Jain-friendly", "badge badge-safe");
  if (d.spice_level > 0) node(tags, "span", "Spice " + d.spice_level + "/5", "badge badge-spice");
  if (d.allergens && d.allergens.length) {
    node(tags, "span", "Contains: " + d.allergens.join(", "), "badge badge-muted");
  } else {
    node(tags, "span", "No listed allergens", "badge badge-safe");
  }

  if (d.reason) {
    node(body, "p", d.reason, "rec-reason");
  }

  const side = node(card, "div", "", "dish-card-side");
  node(side, "span", "₹" + d.price, "rec-price");
  const btn = node(side, "button", "Add to cart", "btn btn-sm btn-primary nowrap");
  btn.type = "button";
  btn.onclick = () => onAdd(d, btn);
  return card;
}

export function renderRestaurantCard(parent, r, onMenu) {
  const card = node(parent, "div", "", "rec-card rest-card");
  const top = node(card, "div", "", "rec-head");
  node(top, "strong", r.name, "rec-name");
  node(top, "span", r.is_open ? "Open" : "Closed", "badge " + (r.is_open ? "badge-safe" : "badge-danger"));

  const meta = node(card, "div", "", "rec-sub");
  node(meta, "span", `${r.cuisine} · ★ ${r.rating} · ${r.eta} min · `);
  node(meta, "span", `From ₹${r.price}`, "nowrap");

  const actions = node(card, "div", "", "rec-actions");
  const btn = node(actions, "button", "View menu", "btn btn-sm btn-outline");
  btn.type = "button";
  btn.onclick = () => onMenu(r, btn);
  return card;
}
