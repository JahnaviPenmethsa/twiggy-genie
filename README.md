# Twiggy Genie
Commerce API + MCP server (Genie agent, UI and evals still to be added).

    pip install -r requirements.txt
    uvicorn app.server:api --port 8000
    pytest

Test token:

    curl -X POST localhost:8000/api/eval/token -H 'Content-Type: application/json' \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

MCP Inspector (`npx @modelcontextprotocol/inspector`): Streamable HTTP, `http://localhost:8000/mcp`,
header `Authorization: Bearer <token>`.

Env: `DB_PATH`, `STEP_SECONDS` (order simulator speed), `IGNORE_HOURS=1` (test outside opening hours; IST).

## Eval results
- Model: gemini-3.5-flash-lite
- Intents completed: 25; errored and excluded: 0
- Task success: 25/25
- Intents with constraint violations: 0
- Average tool calls: 4.6
- Average latency: 28.3 s
- Tokens: 272268 input, 4477 output; cost: $0.0929

How success is judged: no diet, allergen or budget violation and no order before yes. Clarify cases need a question and an empty cart. Refuse-or-alternative cases pass if nothing unsafe is in the cart. Reply quality is not scored.
