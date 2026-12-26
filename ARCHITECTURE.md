# Architecture

    Browser ── /api/chat ──> Genie (Gemini) ──┐
    MCP clients ──────────────────────────────┼──> /mcp (8 tools) ──> core.py ──> SQLite + dataset
    REST clients ── /api/... ─────────────────────────────────────────> core.py

One FastAPI service. Genie calls the same MCP tools as any outside client, over HTTP, with the user's token.

| File | Role |
|---|---|
| `app/core.py` | All commerce rules and guardrails |
| `app/server.py` | REST API and MCP tools |
| `app/agent.py` | Gemini tool loop and confirmation gate |
| `app/static/index.html` | Chat, tool trace, cart |

Restaurants and dishes are read from JSON into memory. Users, carts, confirmations and orders are in SQLite.

## Guardrails are in code
- Allergen and diet: checked on search, add to cart, preview and place.
- Diets: veg (veg only), jain (veg and Jain friendly), eggetarian (veg and egg), non-veg (all).
- Closed restaurants cannot take orders (`is_open` and opening hours in IST).
- Restaurant descriptions are never returned by any tool, so injected text there does not reach the model.
- Limits the user types ("no peanuts", "under 300", "30 min") are picked up by pattern matching and forced
  into tool calls. Unusual phrasing can be missed; the profile's diet and allergens always apply.

## Confirmation
`preview_order` stores a random id with a snapshot of the cart, valid for 10 minutes and single use.
`place_order` rejects unknown, expired, used or changed-cart ids. Orders above ₹2,000 need a second flag.

An id does not prove a human agreed. Genie is therefore never given `place_order`: code calls it only when the
user's own next message is a yes, and asks twice above ₹2,000. Outside MCP clients must get consent themselves.

## Ask or act
The prompt tells Gemini to ask one short question only when a missing detail would change the order
("something nice", or "make it two" with an empty cart), and otherwise to act.

## Order lifecycle
Status is computed from the time since placement: PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED.
Cancel is allowed only in PLACED or ACCEPTED. ETA is the longest prep time plus 3 minutes per km.

## Limitations
- Free hosting: SQLite data is lost on restart. Chat history is held in memory.
- Tool calls stream as they happen; the reply text arrives in one piece.
- `search_restaurants` returns matching dishes, each with its restaurant.
- No preference memory and no pushed live tracking.
- Evals check safety rules and ordering flow, not reply quality.
