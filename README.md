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
