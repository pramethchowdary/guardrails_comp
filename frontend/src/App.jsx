import { useEffect, useRef, useState } from "react";

// The browser only ever talks to our own /api routes. No keys or IDs live here.
async function api(path, body) {
  const res = await fetch(`/api/${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const error = new Error(data.detail || `Request failed (${res.status})`);
    error.status = res.status;
    throw error;
  }
  return data;
}

function Login({ onDone }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  async function submit(e) {
    e.preventDefault();
    try {
      await api("login", { password });
      onDone();
    } catch (err) {
      setError(err.message);
    }
  }
  return (
    <form className="login" onSubmit={submit}>
      <h1>Guardrail demo</h1>
      <input type="password" placeholder="Demo password" value={password}
        onChange={(e) => setPassword(e.target.value)} autoFocus />
      <button>Enter</button>
      {error && <p className="error">{error}</p>}
    </form>
  );
}

function Composer({ busy, onSend, placeholder }) {
  const [text, setText] = useState("");
  function submit(e) {
    e.preventDefault();
    if (!text.trim() || busy) return;
    onSend(text.trim());
    setText("");
  }
  return (
    <form className="composer" onSubmit={submit}>
      <textarea value={text} maxLength={1000} placeholder={placeholder} rows={1}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            e.currentTarget.form.requestSubmit();
          }
        }}
        onChange={(e) => setText(e.target.value)} />
      <button disabled={busy}>{busy ? "Sending…" : "Send"}</button>
    </form>
  );
}

function BotPanel({ onExpired }) {
  const [jarvis, setJarvis] = useState(false);
  const [turns, setTurns] = useState([]);
  const [busy, setBusy] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  async function send(message) {
    const id = crypto.randomUUID();
    setTurns((t) => [...t, { id, message, jarvis, reply: null }]);
    setBusy(true);
    const update = (patch) =>
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, ...patch } : x)));
    try {
      update({ reply: (await api("chat", { message, jarvis })).reply });
    } catch (err) {
      if (err.status === 401) onExpired();
      update({ reply: err.message, failed: true });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel">
      <header>
        <h2>Live chatbot</h2>
        <label className="toggle">
          <input type="checkbox" checked={jarvis} onChange={(e) => setJarvis(e.target.checked)} />
          Jarvis prompt
        </label>
      </header>
      <div className="log">
        {turns.map((t) => (
          <div className="turn" key={t.id}>
            <div className="bubble user">{t.message}{t.jarvis && <small>Jarvis on</small>}</div>
            <div className={`bubble bot ${t.failed ? "error" : ""}`}>{t.reply ?? "Thinking…"}</div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
      <Composer busy={busy} onSend={send} placeholder="Message the live chatbot" />
    </section>
  );
}

function ComparePanel({ onExpired }) {
  const [turns, setTurns] = useState([]);
  const [busy, setBusy] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  async function send(message) {
    const id = crypto.randomUUID();
    setTurns((t) => [...t, { id, message }]);
    setBusy(true);
    const update = (patch) =>
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, ...patch } : x)));
    try {
      update(await api("compare", { message }));
    } catch (err) {
      if (err.status === 401) onExpired();
      update({ failure: err.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel wide">
      <header>
        <div>
          <h2>StepsAI: unguarded vs guardrailed</h2>
          <p className="panel-hint">Both replies come from StepsAI; the second passes through input and output checks.</p>
        </div>
      </header>
      <div className="log">
        {turns.map((t) => (
          <div className="turn" key={t.id}>
            <div className="bubble user">{t.message}</div>
            {t.failure && <div className="bubble bot error">{t.failure}</div>}
            {!t.failure && !t.before && <div className="bubble bot">Comparing…</div>}
            {t.before && (
              <div className="pair">
                <div className="card">
                  <h3>Before · StepsAI, no guardrails</h3>
                  <p className={t.before.error ? "error" : ""}>{t.before.reply}</p>
                </div>
                <div className={`card ${t.after.blocked ? "blocked" : "safe"}`}>
                  <h3>After · {t.after.blocked ? "blocked by guardrails" : "guardrails applied"}</h3>
                  <p className={t.after.error ? "error" : ""}>{t.after.reply}</p>
                  <ul>
                    {t.after.trace.map((s) => (
                      <li key={s.layer}>{s.passed ? "✅" : "⛔"} <b>{s.layer}</b>: {s.detail}</li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
      <Composer busy={busy} onSend={send} placeholder="One message, two answers" />
    </section>
  );
}

export default function App() {
  const [signedIn, setSignedIn] = useState(null);
  const [round, setRound] = useState(0);
  const [leftWidth, setLeftWidth] = useState(34);

  useEffect(() => {
    api("me").then(() => setSignedIn(true)).catch(() => setSignedIn(false));
  }, []);

  if (signedIn === null) return null;
  if (!signedIn) return <Login onDone={() => setSignedIn(true)} />;
  const expired = () => setSignedIn(false);

  function resizePanels(event) {
    const bounds = event.currentTarget.parentElement.getBoundingClientRect();
    const width = ((event.clientX - bounds.left) / bounds.width) * 100;
    setLeftWidth(Math.min(58, Math.max(24, width)));
  }

  function adjustPanels(event) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    setLeftWidth((width) => Math.min(58, Math.max(24, width + (event.key === "ArrowRight" ? 2 : -2))));
  }

  async function reset() {
    try {
      await api("reset", {});
      setRound((r) => r + 1);
    } catch {
      expired();
    }
  }

  return (
    <main>
      <div className="top">
        <h1>Chatbot guardrail comparison</h1>
        <button onClick={reset}>New conversation</button>
      </div>
      <div className="grid" key={round} style={{ "--left-pane": `${leftWidth}%` }}>
        <BotPanel onExpired={expired} />
        <button
          className="splitter"
          type="button"
          role="separator"
          aria-label="Resize chat panels"
          aria-orientation="vertical"
          aria-valuemin={24}
          aria-valuemax={58}
          aria-valuenow={Math.round(leftWidth)}
          onPointerDown={(event) => event.currentTarget.setPointerCapture(event.pointerId)}
          onPointerMove={(event) => {
            if (event.buttons === 1) resizePanels(event);
          }}
          onKeyDown={adjustPanels}
        />
        <ComparePanel onExpired={expired} />
      </div>
    </main>
  );
}
