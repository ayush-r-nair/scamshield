import { Models, Result, Mode, readable, title } from "./api";

function excerpt(s: string) {
  return s
    .replaceAll("&lt;", "<")
    .replaceAll("&gt;", ">")
    .replaceAll("&quot;", '"')
    .replaceAll("&#x27;", "'")
    .replaceAll("&amp;", "&");
}
function score(s: Result["report"]["url"]) {
  return [s.score?.toFixed(3), s.status, s.reason]
    .filter(Boolean)
    .map((x) => readable(x!))
    .join(" · ");
}
export function Report({
  data,
  busy,
  scan,
}: {
  data: Result;
  busy: boolean;
  scan: (mode: Mode, data: FormData) => void;
}) {
  const {
    decision: d,
    category,
    text,
    url,
    behavior,
    ocr,
    source,
    evidence,
    links,
    advice,
  } = data.report;
  const value = data.status === "insufficient" ? null : d.index;
  return (
    <>
      <p>
        {title(data.input_type)} · {data.processing_ms.toFixed(0)} ms ·{" "}
        {title(data.status)} analysis
      </p>
      <section className="panel" aria-live="polite">
        <div className="kicker">RISK INDEX</div>
        <h2
          className="score"
          style={{
            color:
              value === null
                ? "inherit"
                : value >= 60
                  ? "#ff918a"
                  : value >= 30
                    ? "#ffce76"
                    : "var(--mint)",
          }}
        >
          {value === null ? "Unavailable" : value + " / 100 · " + d.band}
        </h2>
        <p>
          {d.coverage.join(" of ")} applicable signals available.{" "}
          {value === null
            ? "Insufficient evidence to assign risk."
            : "This index is not a probability of fraud."}
        </p>
        {data.status === "partial" && (
          <strong>
            Some evidence is missing. Review the unavailable signals below.
          </strong>
        )}
        {d.conflict && (
          <p className="warn">Detectors disagree. Verify independently.</p>
        )}
        {d.escalation && <p>Escalated · {readable(d.escalation)}</p>}
        {d.warnings.length > 0 && (
          <p className="warn">{d.warnings.map(readable).join(" · ")}</p>
        )}
        <b>Suspected category · {readable(category.name)}</b>
        <small>
          Method · {category.method} / Semantic matching ·{" "}
          {readable(category.semantic_status)}
        </small>
      </section>
      {ocr && (
        <form
          className="panel"
          autoComplete="off"
          onSubmit={(e) => {
            e.preventDefault();
            scan(source, new FormData(e.currentTarget));
          }}
        >
          <h3>Review screenshot text</h3>
          <p>
            OCR · {readable(ocr.status)} · Confidence{" "}
            {ocr.confidence === null
              ? "unavailable"
              : ocr.confidence.toFixed(1) + "%"}
          </p>
          <label>
            Corrected {source} text
            <textarea
              name="text"
              spellCheck={false}
              rows={6}
              required
              maxLength={source === "message" ? 10000 : 100000}
              defaultValue={ocr.text}
            />
          </label>
          <small>
            Findings refer to the original extraction until you rescan.
          </small>
          <button disabled={busy} className="primary">
            {busy ? "Analyzing…" : "Rescan as " + source}
          </button>
        </form>
      )}
      <section className="panel">
        <h3>Recommended actions</h3>
        <ol>
          {advice.map((a) => (
            <li key={a}>{a}</li>
          ))}
        </ol>
      </section>
      <section className="panel">
        <h3>Detector signals · 0 to 1</h3>
        <p>
          Text model {text.version} · {text.label} {score(text.signal)}
        </p>
        <p>Highest URL model score · {score(url)}</p>
        <p>Behavior rules · {score(behavior)}</p>
        <h3>Rule matches</h3>
        {evidence.length === 0 && <p>No matches reported.</p>}
        {evidence.map((e, i) => (
          <p key={i}>
            <mark>
              <bdi>{excerpt(e.excerpt)}</bdi>
            </mark>{" "}
            · {readable(e.family)} (+{e.points})<small>{e.explanation}</small>
          </p>
        ))}
        <h3>URL findings</h3>
        {!links.length && <p>No URLs reported.</p>}
        {links.map(({ excerpt: s, prediction: p, inferred_scheme }, i) => (
          <p key={i}>
            <code>
              <bdi>{excerpt(s)}</bdi>
            </code>
            <small>
              {p.version} · {p.label} {score(p.signal)}{" "}
              {inferred_scheme && "· Scheme inferred"}
            </small>
          </p>
        ))}
      </section>
      {data.limitations.map((l) => (
        <small key={l}>{l}</small>
      ))}
    </>
  );
}

// Version-specific training facts from artifacts/metrics/*-v1.md
const cards: Record<string, string> = {
  "sms-v1":
    "4,059 training messages · Character TF-IDF and linear SVM. Short or unfamiliar wording may be missed.",
  "email-v1":
    "13,840 training emails · Word TF-IDF and SVM. Archive source predicts the label. These results may not transfer to modern inboxes.",
  "url-v1":
    "162,257 training URLs · Hostname TF-IDF and logistic regression. Paths and page content are excluded. Many phishing URLs are missed.",
};
export function Insights({ models }: { models?: Models | null }) {
  if (!models)
    return (
      <p role="status">
        {models === null
          ? "Metrics unavailable. Refresh API status to retry."
          : "Loading model reports…"}
      </p>
    );
  return (
    <>
      <p>
        Historical held-out results for individual classifiers. The risk index
        combines applicable models and behavior rules. OCR extracts text for the
        message or email model.
      </p>
      {Object.entries(models).map(
        ([key, { version, test, threshold, status }]) => (
          <section key={key} className="panel">
            <h3>
              {title(key)} · {version}
            </h3>
            <small>
              {status} · Decision threshold {threshold}
            </small>
            <p>{cards[version] || "Training details unavailable"}</p>
            {!test ? (
              <p>Test metrics unavailable</p>
            ) : (
              <>
                <b>
                  Macro F1 {test.report["macro avg"]["f1-score"].toFixed(4)} ·{" "}
                  {test.records.toLocaleString("en-US")} test records
                </b>
                <div className="tables">
                  <table>
                    <caption>Per-class results</caption>
                    <thead>
                      <tr>
                        <th>Label</th>
                        <th>Precision</th>
                        <th>Recall</th>
                        <th>F1</th>
                      </tr>
                    </thead>
                    <tbody>
                      {test.labels.map((l) => {
                        const r = test.report[l];
                        return (
                          <tr key={l}>
                            <th>{l}</th>
                            {[r.precision, r.recall, r["f1-score"]].map(
                              (v, i) => (
                                <td key={i}>{v.toFixed(3)}</td>
                              ),
                            )}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                  <table>
                    <caption>Confusion matrix · actual ↓ predicted →</caption>
                    <thead>
                      <tr>
                        <th>Actual</th>
                        {test.labels.map((l) => (
                          <th key={l}>{l}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {test.confusion.map((row, i) => (
                        <tr key={i}>
                          <th>{test.labels[i]}</th>
                          {row.map((n, j) => (
                            <td className={i === j ? "online" : ""} key={j}>
                              {n}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </section>
        ),
      )}
    </>
  );
}
