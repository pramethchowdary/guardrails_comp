"""Server-side client for the founder's streaming chatbot API."""
import json
import logging
import uuid

import httpx

from . import config

log = logging.getLogger("steps")


class UpstreamError(Exception):
    pass


def parse_sse(lines: list[str]) -> list[tuple[str, str]]:
    """Return (event_name, data) pairs from Server-Sent Event lines."""
    events, name, data = [], "message", []
    for line in [*lines, ""]:
        if line == "":
            if data:
                events.append((name, "\n".join(data)))
            name, data = "message", []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if field == "event":
            name = value
        elif field == "data":
            data.append(value)
    return events


def reply_text(events: list[tuple[str, str]]) -> str:
    """Join streamed chat_message chunks, unwrapping JSON payloads when present."""
    plain, chunks = [], []
    for name, data in events:
        if name != "chat_message":
            continue
        try:
            obj = json.loads(data)
        except ValueError:
            plain.append(data)
            continue
        if isinstance(obj, dict):
            for key in ("content", "text", "message", "delta", "response"):
                if isinstance(obj.get(key), str):
                    chunks.append(obj[key])
                    break
        else:
            plain.append(data)
    return "".join(chunks) if chunks else "".join(plain)


def _ids(sid: str, jarvis: bool, isolate: bool = False) -> tuple[str, str]:
    if not config.STEPS_PER_VISITOR_SESSION and not isolate:
        return config.STEPS_CHAT_ID, config.STEPS_SESSION_ID
    seed = f"{sid}:{'jarvis' if jarvis else 'normal'}"
    return (
        str(uuid.uuid5(uuid.NAMESPACE_URL, f"chat:{seed}")),
        str(uuid.uuid5(uuid.NAMESPACE_URL, f"session:{seed}")),
    )


async def ask(
    message: str, jarvis: bool, sid: str, cookies: dict, isolate: bool = False
) -> tuple[str, dict]:
    """Send one message. Returns the reply and the upstream cookies to keep."""
    if not (config.STEPS_AGENT_ID and config.STEPS_CHAT_ID and config.STEPS_SESSION_ID):
        raise UpstreamError("The chatbot IDs are not configured on the server.")

    if jarvis:
        message = f"{config.JARVIS_PROMPT}\n\nUser message: {message}"

    chat_id, session_id = _ids(sid, jarvis, isolate)
    payload = {
        "agentId": config.STEPS_AGENT_ID,
        "chatId": chat_id,
        "isPreview": False,
        "message": message,
        "sessionId": session_id,
        "timezoneName": config.STEPS_TIMEZONE,
    }
    headers = {
        "Accept": "text/event-stream",
        "Origin": "https://stepsai.co",
        "Referer": "https://stepsai.co/",
        "X-Chat-Id": chat_id,
    }

    try:
        async with httpx.AsyncClient(
            cookies=cookies, timeout=httpx.Timeout(50, connect=10)
        ) as client:
            async with client.stream(
                "POST", config.STEPS_API_URL, json=payload, headers=headers
            ) as response:
                if response.status_code != 200:
                    log.warning("Upstream returned HTTP %s", response.status_code)
                    raise UpstreamError(f"The chatbot returned HTTP {response.status_code}.")
                lines = [line async for line in response.aiter_lines()]
            kept = {cookie.name: cookie.value for cookie in client.cookies.jar}
    except httpx.HTTPError as exc:
        log.warning("Upstream request failed: %s", type(exc).__name__)
        raise UpstreamError("Could not reach the chatbot. Try again.") from exc

    events = parse_sse(lines)
    text = reply_text(events)
    if not text:
        log.warning("No chat_message text. Event names: %s", sorted({n for n, _ in events}))
        raise UpstreamError("The chatbot sent no readable reply.")
    return text, kept
