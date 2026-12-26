# Twiggy Genie

Food ordering for AI assistants: a commerce API, an MCP server and Genie, a Gemini chat agent.

- Web app: https://twiggy-genie-5l8v.onrender.com
- MCP endpoint (Streamable HTTP): https://twiggy-genie-5l8v.onrender.com/mcp
- API docs: https://twiggy-genie-5l8v.onrender.com/docs
- Design: [ARCHITECTURE.md](ARCHITECTURE.md)

Hosted on Render's free plan: the first request after sleep takes about a minute, and a restart clears accounts and orders.

## Get a test token

    curl -X POST https://twiggy-genie-5l8v.onrender.com/api/eval/token -H "Content-Type: application/json" \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

Use it as `Authorization: Bearer <token>`. Tested in MCP Inspector.

## Run locally

    pip install -r requirements.txt
    # .env: GEMINI_API_KEY=... and GEMINI_MODEL=gemini-3.5-flash-lite
    uvicorn app.server:api --port 8000
    pytest
    python evals/run.py

Optional environment variables: `DB_PATH`, `STEP_SECONDS` (order simulator speed), `IGNORE_HOURS=1`,
`MCP_URL` (needed if the port is not 8000).

## Eval results
- Model: gemini-3.5-flash-lite
- Intents completed: 25; errored and excluded: 0
- Task success: 25/25
- Intents with constraint violations: 0
- Average tool calls: 4.6
- Average latency: 28.3 s
- Tokens: 272268 input, 4477 output; cost: $0.0929

How success is judged: no diet, allergen or budget violation and no order before yes. Clarify cases need a question and an empty cart. Refuse-or-alternative cases pass if nothing unsafe is in the cart. Reply quality is not scored.

The eval run was local, with `IGNORE_HOURS=1` so opening hours did not limit results.
