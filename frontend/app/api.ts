export const modes = ["message", "email", "url", "screenshot"] as const;
export type Mode = (typeof modes)[number];
type Signal = { status: string; score: number | null; reason: string | null };
type Prediction = { signal: Signal; label: string | null; version: string };
export type Result = {
  status: "complete" | "partial" | "insufficient";
  input_type: Mode;
  processing_ms: number;
  limitations: string[];
  report: {
    source: "email" | "message" | "url";
    text: Prediction;
    url: Signal;
    behavior: Signal;
    decision: {
      index: number | null;
      band: string | null;
      coverage: number[];
      conflict: boolean;
      warnings: string[];
      escalation: string | null;
    };
    category: { name: string; method: string; semantic_status: string };
    advice: string[];
    ocr: { text: string; confidence: number | null; status: string } | null;
    evidence: {
      family: string;
      excerpt: string;
      explanation: string;
      points: number;
    }[];
    links: {
      excerpt: string;
      prediction: Prediction;
      inferred_scheme: boolean;
    }[];
  };
};
export type Health = {
  models: Record<string, { status: string; version: string }>;
  ocr: boolean;
  semantic_revision: string | null;
};
type Scores = { precision: number; recall: number; "f1-score": number };
export type Models = Record<
  string,
  {
    version: string;
    threshold: number;
    status: string;
    test: null | {
      records: number;
      labels: string[];
      confusion: number[][];
      report: Record<string, Scores>;
    };
  }
>;

const messages: Record<number, string> = {
  413: "Input too large. Reduce the text or image size.",
  415: "Use a PNG or JPEG file.",
  422: "Check the address, text or image dimensions and try again.",
  503: "Scanner busy or unavailable. Try again shortly.",
  504: "Scan timed out. Try a smaller input.",
};
export async function request<T>(
  path: string,
  data?: FormData | Record<string, string>,
): Promise<T> {
  const form = data instanceof FormData;
  const response = await fetch("http://127.0.0.1:8000" + path, {
    method: data ? "POST" : "GET",
    body: form ? data : JSON.stringify(data),
    headers: data && !form ? { "Content-Type": "application/json" } : {},
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(32000),
  }).catch(() => {
    throw Error("Cannot reach the local API. Check the backend and retry.");
  });
  if (!response.ok)
    throw Error(
      messages[response.status] ||
        "Request failed. Check your input and retry.",
    );
  return response.json();
}
export const readable = (s: string) => s.replaceAll("_", " ");
export const title = (s: string) =>
  s === "url" ? "URL" : s[0].toUpperCase() + s.slice(1);
