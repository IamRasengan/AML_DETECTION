import { useCallback, useState } from "react";
import { parseQuery, runQuery, type QueryResult } from "./lib/api";
import type { ChatMessage } from "./lib/api-aux";
import Header from "./components/Header";
import Sidebar from "./components/Sidebar";
import ChatPanel from "./components/ChatPanel";
import ErrorBoundary from "./components/ErrorBoundary";

const VERSION = "1.0.0";

export default function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [busy, setBusy] = useState(false);

  const sendQuery = useCallback(async (text: string) => {
    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      text,
    };
    const agentId = `a-${Date.now()}`;
    const agentMsg: ChatMessage = {
      id: agentId,
      role: "agent",
      text: "",
      status: "parsing",
    };
    setMessages((prev) => [...prev, userMsg, agentMsg]);
    setBusy(true);

    try {
      const { parsed, plan } = await parseQuery(text);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === agentId ? { ...m, parsed, plan, status: "running" } : m
        )
      );
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === agentId
            ? {
                ...m,
                status: "error",
                text:
                  "I could not reach the backend /parse endpoint. Is the FastAPI server running on http://localhost:8000?",
                result: errorResultQuery(text, err),
              }
            : m
        )
      );
      setBusy(false);
      return;
    }

    try {
      const result = await runQuery(text);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === agentId
            ? {
                ...m,
                status: result.error ? "error" : "done",
                text: result.error
                  ? `Agent reported an error: ${result.error}`
                  : agentReply(text, result),
                result,
              }
            : m
        )
      );
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === agentId
            ? {
                ...m,
                status: "error",
                text:
                  "The /query endpoint failed. Check that the backend finished generating the dataset and started cleanly.",
                result: errorResultQuery(text, err),
              }
            : m
        )
      );
    } finally {
      setBusy(false);
    }
  }, []);

  const onPickExample = useCallback(
    (text: string) => {
      if (!busy) void sendQuery(text);
    },
    [busy, sendQuery]
  );

  const handleUploadSuccess = useCallback(
    (info: { filename: string; n_rows: number; n_accounts: number }) => {
      void sendQuery(`Analyse uploaded dataset ${info.filename} (${info.n_rows} rows) for suspicious activity and high-risk accounts`);
    },
    [sendQuery]
  );

  return (
    <div className="flex h-screen flex-col bg-[#f8fafc] text-slate-800 relative overflow-hidden font-sans select-none">
      {/* Background glowing spots */}
      <div className="absolute top-0 left-0 w-[500px] h-[500px] bg-cyan-300/25 rounded-full blur-[120px] pointer-events-none -translate-x-1/3 -translate-y-1/3" />
      <div className="absolute bottom-0 right-0 w-[600px] h-[600px] bg-sky-300/20 rounded-full blur-[140px] pointer-events-none translate-x-1/3 translate-y-1/3" />
      <div className="absolute top-1/3 right-1/4 w-[400px] h-[400px] bg-teal-200/25 rounded-full blur-[100px] pointer-events-none" />

      <div className="relative z-10 flex h-full flex-col overflow-hidden">
        <Header version={VERSION} onUploadSuccess={handleUploadSuccess} />
        <div className="flex flex-1 overflow-hidden">
          <Sidebar onPick={onPickExample} />
          <main className="flex flex-1 flex-col overflow-hidden">
            <ErrorBoundary>
              <ChatPanel
                messages={messages}
                setMessages={setMessages}
                onSend={sendQuery}
                busy={busy}
              />
            </ErrorBoundary>
          </main>
        </div>
      </div>
    </div>
  );
}

function agentReply(
  query: string,
  result: QueryResult
): string {
  if (result.warning) {
    return `The agent's filters reduced the dataset to zero rows. Try broadening your query (e.g. fewer typology or amount filters). Query was: "${query}".`;
  }
  const high = result.suspicious.filter((s) => s.risk_level === "high").length;
  const med = result.suspicious.filter((s) => s.risk_level === "medium").length;
  const low = result.suspicious.filter((s) => s.risk_level === "low").length;
  return (
    `Analysed ${result.n_total.toLocaleString()} transactions. ` +
    `I flagged ${result.n_flagged.toLocaleString()} suspicious rows — ` +
    `${high} high-risk, ${med} medium, ${low} low. ` +
    `Below is the execution plan I built for "${query}" and the results of each tool I called.`
  );
}

function errorResultQuery(text: string, err: unknown): QueryResult {
  return {
    query: text,
    parsed: null,
    plan: [],
    tool_outputs: { n_rows_after_filter: 0 },
    suspicious: [],
    n_flagged: 0,
    n_total: 0,
    error: err instanceof Error ? err.message : "unknown error",
  };
}
