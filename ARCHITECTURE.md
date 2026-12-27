# Architecture

```mermaid
flowchart LR
  B[React page] -- "message + toggle, HttpOnly cookie" --> A[FastAPI on Vercel]
  A -- "login, rate limit" --> R{Route}
  R -- /api/chat --> J[Optional Jarvis prefix] --> S[Founder's chatbot API]
  R -- /api/compare --> U[Gemini, no guardrails]
  R -- /api/compare --> G1[1 Input rules] --> G2[2 Attack patterns] --> G3[3 Topic classifier] --> G4[4 Locked prompt + Gemini] --> G5[5 Output check]
```

## Parts
| File | Job |
|---|---|
| `api/index.py` | Vercel entrypoint |
| `backend/main.py` | routes, request validation, security headers |
| `backend/security.py` | login, encrypted cookies, rate limit |
| `backend/steps.py` | calls the chatbot, reads its event stream |
| `backend/guardrails.py` | the five layers |
| `backend/llm.py` | Gemini calls |
| `frontend/src/App.jsx` | login and the two panels |

## Sessions
Vercel functions do not stay running, so nothing is held in server memory.
| Cookie | Holds |
|---|---|
| `demo_auth` | random visitor ID |
| `bot_state` | the chatbot's cookies, separately for normal and Jarvis |
| `compare_steps_state` | unguarded StepsAI session cookies |
| `compare_guarded_steps_state` | guardrailed StepsAI session cookies |
| `guarded_history` | recent turns used by the topic classifier |

All are compressed, encrypted, HttpOnly, SameSite=Strict and expire after 8 hours.

## What the Network tab shows
Visible to the signed-in user: their message, the toggle, replies, the guardrail
trace, and opaque encrypted cookies. Not visible: agent/chat/session IDs, the
Gemini key, the Jarvis text, system prompts, or the chatbot's address.

## Guardrail behaviour
- Input checks and the topic classifier run before the guarded StepsAI answer.
- The unguarded and guarded comparison lanes use separate deterministic StepsAI IDs;
  the upstream API must accept generated IDs.
- Output checks run on the guarded StepsAI answer. Layer 3 is itself a small model call.
- If the classifier fails, the message is blocked.
- Blocked messages are not saved to the guarded conversation.

## Limits
- Guardrails lower risk and do not remove it. Patterns are easy to rephrase and are
  English only. The classifier can be wrong in both directions.
- The rate limit counts per server instance. Use Vercel's firewall or Redis for real limits.
- The shared password is for a demo, not for real users.
- By default every visitor shares one upstream chat and session ID, so Jarvis turns
  may carry into normal replies. Set `STEPS_PER_VISITOR_SESSION=true` to separate
  them, if the chatbot API accepts new IDs.

## What the founder needs to change
Hiding IDs in this app does not protect the original chatbot. Anyone who reads the IDs
from the original widget can still call its API directly, and the `Origin` header
can be set by any script. So the fix belongs in that backend:
1. Issue short-lived, signed session tokens from the server and bind chats to them.
2. Rate limit and cap spend per visitor and per agent.
3. Run guardrails inside that API, where callers cannot go around them.
