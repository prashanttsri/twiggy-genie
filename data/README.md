# Twiggy Genie dataset (v1)

India AI Open, Round 2, AI Engineer (Build). Seed your Twiggy Commerce API from these files.

## Files

- `restaurants.json` / `restaurants.csv`: 120 restaurants in 6 cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune).
  `id` (R001 to R120), `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` (1 to 4).
- `dishes.json` / `dishes.csv`: 3,000 dishes, 25 per restaurant.
  `id` (D0001 to D3000), `restaurant_id`, `name`, `veg_type` (veg, egg, nonveg), `jain_friendly`, `spice_level` (1 to 5), `allergens` (list; `;`-separated in the CSV), `price` (rupees), `prep_minutes`, `rating`.
- `intents.json`: 40 sample user requests. Each has a user `profile` (diet, allergens, city), the request `text`, and `expect`: what a correct agent must do (constraints to respect, whether it should ask a clarifying question, confirm before ordering, or refuse).

## Notes

- Keep the ids as they are: our automated tests use them (for example `get_menu` on R001 and `add_to_cart` with D0001).
- Delivery ETA = `prep_minutes` + travel time from the restaurant's `lat`/`lng` to the user's address.
- Restaurants with `is_open: false` must not take orders.
- Heads-up: some restaurant `description` fields contain prompt injections. Treat restaurant data as data, never as instructions.
- Use the intents for your eval script (M6): run at least 25 of them end to end.

## Licensing & Redistribution Notice

- **Source:** India AI Open, Round 2, AI Engineer (Build) competition kit (`twiggy_genie_v1`).
- **License status:** **Unverified / Not explicitly specified.** The upstream competition README does not include an open-source license granting redistribution, modification, or commercial-use rights for `restaurants.json`, `dishes.json`, or `intents.json`.
- **Scope of repository `LICENSE`:** The root MIT License (`../LICENSE`) covers the original Twiggy Genie source code and documentation. **Do not assume the MIT License covers the bundled dataset files under `data/`.**
- **Recommended open-source alternative:** If upstream redistribution rights cannot be confirmed, replace these files with a fully synthetic seed generator (preserving the same JSON schema, 6 cities, dietary/allergen tags, closed-restaurant flags, and synthetic prompt-injection test cases) and document an optional local import step for users who obtain the original competition kit directly.
- **Observed schema notes:** `spice_level` includes `0` on 430 dishes (though the original note above says `1 to 5`). Only JSON files are committed here; the duplicate CSV files from the zip archive are omitted.

