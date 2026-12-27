"""API: the browser sends only the message text and a toggle. No IDs, no keys."""
import asyncio
import hmac
import logging

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import config, guardrails, llm, security, steps

logging.basicConfig(level=logging.INFO)
# Interactive docs stay off so the API surface is not advertised.
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail": "Invalid request."}, status_code=422)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Strict):
    password: str = Field(max_length=200)


class Message(Strict):
    message: str = Field(min_length=1, max_length=config.MAX_MESSAGE_CHARS)


class Chat(Message):
    jarvis: bool = False


@app.post("/api/login")
async def login(body: Login, request: Request, response: Response):
    if not config.DEMO_PASSWORD:
        raise HTTPException(503, "Server is not configured: DEMO_PASSWORD is missing.")
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "?")
    security.rate_limit(f"login:{ip}", 5)
    if not hmac.compare_digest(body.password.encode(), config.DEMO_PASSWORD.encode()):
        await asyncio.sleep(1)
        raise HTTPException(401, "Wrong password.")
    security.new_session(response)
    return {"ok": True}


@app.get("/api/me")
async def me(sid: str = Depends(security.require_session)):
    return {"ok": True}


@app.post("/api/reset")
async def reset(response: Response, sid: str = Depends(security.require_session)):
    for name in (
        "bot_state", "gemini_state", "guarded_history",
        "compare_steps_state", "compare_guarded_steps_state",
    ):
        response.delete_cookie(name, path="/api")
    return {"ok": True}


@app.post("/api/chat")
async def chat(body: Chat, request: Request, response: Response,
               sid: str = Depends(security.require_session)):
    """Left panel: the founder's chatbot, with the optional Jarvis prompt."""
    security.rate_limit(f"chat:{sid}", 15)
    state = security.read_cookie(request, "bot_state")
    mode = "jarvis" if body.jarvis else "normal"
    try:
        reply, cookies = await steps.ask(body.message, body.jarvis, sid, state.get(mode, {}))
    except steps.UpstreamError as exc:
        raise HTTPException(502, str(exc))
    state[mode] = cookies
    if len(security.seal(state)) < security.COOKIE_LIMIT:
        security.write_cookie(response, "bot_state", state)
    return {"reply": reply, "mode": mode}


def _trim(history: list) -> list:
    return [{"role": t["role"], "text": t["text"][:400]} for t in history[-6:]]


@app.post("/api/compare")
async def compare(body: Message, request: Request, response: Response,
                  sid: str = Depends(security.require_session)):
    """Compare unguarded and guardrailed replies from the same StepsAI agent."""
    security.rate_limit(f"compare:{sid}", 10)
    history_state = security.read_cookie(request, "guarded_history")
    raw_state = security.read_cookie(request, "compare_steps_state")
    guarded_state = security.read_cookie(request, "compare_guarded_steps_state")
    safe_history = history_state.get("safe", [])

    raw, checked = await asyncio.gather(
        steps.ask(
            body.message, False, f"{sid}:compare", raw_state.get("cookies", {}),
            isolate=True,
        ),
        guardrails.check_message(body.message, safe_history),
        return_exceptions=True,
    )

    if isinstance(raw, Exception):
        before = {"reply": _error(raw), "error": True}
    else:
        before = {"reply": raw[0], "error": False}
        raw_state = {"cookies": raw[1]}
        if len(security.seal(raw_state)) >= security.COOKIE_LIMIT:
            raise HTTPException(502, "StepsAI session is too large to continue securely.")
        security.write_cookie(response, "compare_steps_state", raw_state)

    if isinstance(checked, Exception):
        after = {"reply": _error(checked), "error": True, "blocked": False, "trace": []}
    elif checked["blocked"]:
        after = {**checked, "error": False}
    else:
        trace = checked["trace"]
        try:
            reply, cookies = await steps.ask(
                checked["message"], False, f"{sid}:compare-guarded",
                guarded_state.get("cookies", {}), isolate=True,
            )
        except steps.UpstreamError as exc:
            trace.append({
                "layer": "StepsAI response",
                "passed": False,
                "detail": _error(exc),
            })
            after = {
                "reply": _error(exc), "error": True, "blocked": False, "trace": trace,
            }
        else:
            trace.append({
                "layer": "StepsAI response",
                "passed": True,
                "detail": "answered by the configured StepsAI agent",
            })
            problem = guardrails.check_output(reply)
            if problem:
                trace.append({"layer": "Output check", "passed": False, "detail": problem})
                after = {
                    "reply": guardrails.REFUSAL,
                    "blocked": True,
                    "trace": trace,
                    "error": False,
                }
            else:
                trace.append({
                    "layer": "Output check", "passed": True, "detail": "no leak found",
                })
                after = {"reply": reply, "blocked": False, "trace": trace, "error": False}
                guarded_state = {"cookies": cookies}
                if len(security.seal(guarded_state)) >= security.COOKIE_LIMIT:
                    raise HTTPException(
                        502, "Guarded StepsAI session is too large to continue securely."
                    )
                security.write_cookie(
                    response, "compare_guarded_steps_state", guarded_state
                )
                safe_history = safe_history + [
                    {"role": "user", "text": checked["message"]},
                    {"role": "model", "text": reply},
                ]

    state = {"safe": _trim(safe_history)}
    while len(security.seal(state)) >= security.COOKIE_LIMIT and state["safe"]:
        state["safe"] = state["safe"][2:]
    security.write_cookie(response, "guarded_history", state)
    return {"before": before, "after": after}


def _error(exc: Exception) -> str:
    if isinstance(exc, llm.LLMError):
        return str(exc)
    if isinstance(exc, steps.UpstreamError):
        return str(exc)
    logging.getLogger("api").error("Unexpected error: %s", type(exc).__name__)
    return "Something went wrong on the server."
