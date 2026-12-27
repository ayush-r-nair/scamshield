"use client";
import { useState, useEffect, useRef } from "react";
import {
  ShieldCheck,
  LayoutDashboard,
  ScanLine,
  ChartNoAxesCombined,
  FileText,
  MessageSquareText,
  Mail,
  Link2,
  Image as Picture,
  ArrowUpRight,
  ArrowRight,
  LockKeyhole,
  Activity,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { Health, Models, Result, Mode, modes, request, title } from "./api";
import { Insights, Report } from "./reports";
const icons = [MessageSquareText, Mail, Link2, Picture];
const descriptions = [
  "SMS or chat text",
  "Subject and body",
  "Website address",
  "Text from an image",
];
const pages = ["Overview", "New scan", "Results", "Model insights"];
const nav = [LayoutDashboard, ScanLine, FileText, ChartNoAxesCombined];

function Radar() {
  return (
    <div className="radar" aria-hidden>
      <svg viewBox="0 0 360 360" fill="none" stroke="currentColor">
        {[62, 90, 120, 148, 176].map((r) => (
          <circle
            key={r}
            cx="180"
            cy="180"
            r={r}
            strokeDasharray={r === 148 ? "2 5" : undefined}
          />
        ))}
        {[0, 45, 90, 135].map((a) => (
          <path
            key={a}
            d="M0 180H360"
            transform={"rotate(" + a + " 180 180)"}
          />
        ))}
        <circle
          cx="180"
          cy="180"
          r="104"
          strokeWidth="3"
          strokeDasharray="1 8"
        />
        {[
          [78, 117],
          [285, 239],
          [243, 76],
          [102, 225],
        ].map(([x, y]) => (
          <g key={x}>
            <circle cx={x} cy={y} r="9" fill="currentColor" />
            <circle cx={x} cy={y} r="3" fill="var(--mint)" />
          </g>
        ))}
      </svg>
      <ShieldCheck size={80} strokeWidth={1.35} />
    </div>
  );
}

export default function Home() {
  const [page, setPage] = useState(0),
    [mode, setMode] = useState<Mode>("message"),
    [health, setHealth] = useState<Health | null>(),
    [models, setModels] = useState<Models | null>(),
    [result, setResult] = useState<Result>(),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  function refresh() {
    setHealth(undefined);
    setModels(undefined);
    request<Health>("/health")
      .then(setHealth)
      .catch(() => setHealth(null));
    request<Models>("/v1/models")
      .then(setModels)
      .catch(() => setModels(null));
  }
  useEffect(refresh, []);
  function go(n: number, m: Mode = "message") {
    setError("");
    setPage(n);
    setMode(m);
    requestAnimationFrame(() => heading.current?.focus());
  }
  async function scan(m: Mode, form: FormData) {
    setError("");
    const text = String(form.get("text") || ""),
      subject = String(form.get("subject") || ""),
      sender = String(form.get("sender") || "");
    if (m === "screenshot") {
      const file = form.get("image") as File;
      if (
        !file?.size ||
        file.size > 5000000 ||
        !["image/png", "image/jpeg"].includes(file.type)
      )
        return setError("Choose a PNG or JPEG up to 5 MB.");
    } else if (!text.trim() && !subject.trim())
      return setError("Enter some text first.");
    if (m === "email" && subject.length + text.length > 100000)
      return setError("Limit subject and body to 100,000 characters combined.");
    setBusy(true);
    try {
      const payload: FormData | Record<string, string> =
        m === "screenshot"
          ? form
          : m === "email"
            ? { subject, body: text, sender }
            : m === "url"
              ? { url: text.trim() }
              : { text };
      const response = await request<Result>("/v1/analyze/" + m, payload);
      setResult(response);
      go(2);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scan failed. Please retry.");
    } finally {
      setBusy(false);
    }
  }
  const status =
    health === undefined
      ? "Connecting"
      : !health
        ? "API offline"
        : health.ocr &&
            Object.values(health.models).every((x) => x.status === "available")
          ? "API connected"
          : "Limited availability";
  return (
    <div className="shell">
      <aside>
        <div className="brand">
          <ShieldCheck size={32} />
          Scam<span>Shield</span>
        </div>
        <nav aria-label="Workspace">
          {pages.map((p, i) => {
            const Icon = nav[i];
            return (
              <button
                key={p}
                aria-current={page === i ? "page" : undefined}
                disabled={busy || (i === 2 && !result)}
                onClick={() => go(i)}
              >
                <Icon size={19} />
                {p}
              </button>
            );
          })}
        </nav>
        <div className="local">
          <LockKeyhole size={17} /> Local processing
          <br />
          <small>No scan history saved</small>
        </div>
      </aside>
      <main>
        <header>
          <div>
            Workspace <span>/</span> <strong>{pages[page]}</strong>
          </div>
          <button
            aria-label="Refresh API status"
            onClick={refresh}
            className={status === "API connected" ? "online" : ""}
          >
            <i />
            {status}
            <RefreshCw size={14} />
          </button>
        </header>
        <article aria-busy={busy}>
          {page === 0 ? (
            <>
              <section className="hero">
                <Radar />
                <div className="kicker">
                  <ScanLine size={17} /> FRAUD RISK ASSESSMENT
                </div>
                <h1 ref={heading} tabIndex={-1}>
                  Check before you <em>trust.</em>
                </h1>
                <p>
                  Inspect suspicious content for warning signs and get clear
                  steps to verify it.
                </p>
                <button className="primary" onClick={() => go(1)}>
                  New scan <ArrowRight size={18} />
                </button>
              </section>
              <h2>What would you like to scan?</h2>
              <div className="cards">
                {modes.map((m, i) => {
                  const Icon = icons[i];
                  return (
                    <button key={m} onClick={() => go(1, m)}>
                      <span className="tile">
                        <Icon />
                      </span>
                      <ArrowUpRight className="arrow" size={18} />
                      <b>{title(m)}</b>
                      <small>{descriptions[i]}</small>
                    </button>
                  );
                })}
              </div>
              <section className="panel">
                <div className="row">
                  <h3>
                    <Activity size={19} />
                    Detector status
                  </h3>
                  <button className="link" onClick={() => go(3)}>
                    Model insights <ArrowRight size={15} />
                  </button>
                </div>
                <div className="detectors">
                  {["Message", "Email", "URL", "OCR", "Semantic"].map(
                    (label, i) => {
                      const active =
                        health &&
                        (i === 4
                          ? health.semantic_revision
                          : i === 3
                            ? health.ocr
                            : health.models[modes[i]]?.status === "available");
                      return (
                        <div key={label}>
                          {label}
                          <small className={active ? "online" : ""}>
                            <i />
                            {active
                              ? "Available"
                              : health
                                ? "Unavailable"
                                : "Unknown"}
                          </small>
                        </div>
                      );
                    },
                  )}
                </div>
              </section>
            </>
          ) : (
            <>
              <div className="row">
                <h1 tabIndex={-1} ref={heading}>
                  {pages[page]}
                </h1>
                {page === 2 && (
                  <button
                    disabled={busy}
                    onClick={() => {
                      setResult(undefined);
                      go(1);
                    }}
                  >
                    <Trash2 size={17} />
                    Clear & start over
                  </button>
                )}
              </div>
              {page === 1 && (
                <>
                  <p>
                    Processed on this device. Remove private details where
                    possible.
                  </p>
                  <div className="tabs">
                    {modes.map((m, i) => {
                      const Icon = icons[i];
                      return (
                        <button
                          key={m}
                          disabled={busy}
                          aria-pressed={mode === m}
                          onClick={() => {
                            setMode(m);
                            setError("");
                          }}
                        >
                          <Icon size={18} />
                          {title(m)}
                        </button>
                      );
                    })}
                  </div>
                  <form
                    key={mode}
                    className="panel"
                    autoComplete="off"
                    onSubmit={(e) => {
                      e.preventDefault();
                      scan(mode, new FormData(e.currentTarget));
                    }}
                  >
                    <fieldset disabled={busy}>
                      {mode === "email" && (
                        <>
                          <label>
                            Sender (optional)
                            <input
                              name="sender"
                              maxLength={320}
                              placeholder="team@example.org"
                            />
                          </label>
                          <label>
                            Subject
                            <input name="subject" maxLength={1000} />
                          </label>
                        </>
                      )}
                      {mode === "screenshot" ? (
                        <>
                          <label>
                            Screenshot source
                            <select name="source_type">
                              <option value="message">Message</option>
                              <option value="email">Email</option>
                            </select>
                          </label>
                          <label>
                            Upload screenshot
                            <input
                              type="file"
                              name="image"
                              accept="image/png,image/jpeg"
                              required
                            />
                          </label>
                          <small>
                            PNG or JPEG · 5 MB · 8 megapixels · up to 6,000 px
                            per side. Review extracted text in Results.
                          </small>
                        </>
                      ) : mode === "url" ? (
                        <label>
                          Website address
                          <input
                            name="text"
                            required
                            maxLength={8192}
                            placeholder="https://example.org"
                            spellCheck={false}
                          />
                          <small>
                            Offline analysis only. The site will never be
                            opened.
                          </small>
                        </label>
                      ) : (
                        <label>
                          {mode === "email" ? "Email body" : "Message text"}
                          <textarea
                            name="text"
                            rows={9}
                            spellCheck={false}
                            required={mode === "message"}
                            maxLength={mode === "email" ? 100000 : 10000}
                            placeholder="Paste text here…"
                          />
                          <small>
                            {mode === "email"
                              ? "Subject or body required · 100,000 characters combined"
                              : "Up to 10,000 characters"}
                          </small>
                        </label>
                      )}
                      <button className="primary">
                        <ScanLine size={18} />
                        {busy ? "Analyzing…" : "Analyze " + title(mode)}
                      </button>
                    </fieldset>
                  </form>
                </>
              )}
              {page === 2 && result && (
                <Report
                  key={result.processing_ms}
                  data={result}
                  busy={busy}
                  scan={scan}
                />
              )}
              {page === 3 && <Insights models={models} />}
            </>
          )}
          {error && <p role="alert">{error}</p>}
          <footer>
            <LockKeyhole size={15} /> Local analysis only · A low risk score
            cannot guarantee safety.
          </footer>
        </article>
      </main>
    </div>
  );
}
