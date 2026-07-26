import { useState, type Dispatch, type SetStateAction } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Send,
  Loader2,
  Bot,
  User as UserIcon,
  ListTree,
  GitBranch,
  Radar,
  Gauge,
  MessageSquareWarning,
  ShieldCheck,
  Filter,
  ChevronRight,
  Paperclip,
  Sparkles,
} from "lucide-react";
import {
  type PlanStep,
  type ParsedQuery,
  type QueryResult,
  type ToolName,
} from "../lib/api";
import { cn, toolIconColor } from "../lib/utils";
import ResultsTable from "./ResultsTable";
import RiskBreakdown from "./RiskBreakdown";
import TypologyBreakdown from "./TypologyBreakdown";
import AcknowledgementsBar from "./AcknowledgementsBar";

export interface ChatMessage {
  id: string;
  role: "user" | "agent";
  text: string;
  plan?: PlanStep[];
  parsed?: ParsedQuery;
  result?: QueryResult;
  status?: "parsing" | "running" | "done" | "error";
  expandedRowId?: string | null;
}

interface Props {
  messages: ChatMessage[];
  setMessages: Dispatch<SetStateAction<ChatMessage[]>>;
  onSend: (text: string) => Promise<void>;
  busy: boolean;
}

export default function ChatPanel({ messages, setMessages, onSend, busy }: Props) {
  const [input, setInput] = useState("");

  const submit = async () => {
    const text = input.trim();
    if (!text || busy) return;
    setInput("");
    await onSend(text);
  };

  return (
    <div className="flex h-full flex-1 flex-col justify-between overflow-hidden">
      {/* Scrollable messages container */}
      <div className="flex-1 overflow-y-auto px-6 py-6 scroll-smooth">
        <div className="mx-auto flex max-w-3xl flex-col gap-6">
          <AnimatePresence initial={false}>
            {messages.length === 0 && <EmptyState onPick={(q) => setInput(q)} />}
            {messages.map((m) => (
              <MessageBubble
                key={m.id}
                message={m}
                onExpand={(rowId) => {
                  setMessages((prev) =>
                    prev.map((mm) =>
                      mm.id === m.id
                        ? {
                            ...mm,
                            expandedRowId:
                              mm.expandedRowId === rowId ? null : rowId,
                          }
                        : mm
                    )
                  );
                }}
              />
            ))}
          </AnimatePresence>
        </div>
      </div>

      {/* Floating Input Area */}
      <div className="px-6 pb-6 pt-2 bg-transparent relative z-20">
        <div className="mx-auto flex max-w-3xl flex-col gap-2 rounded-2xl border border-slate-200/50 bg-white/90 p-4 shadow-[0_12px_40px_rgba(0,0,0,0.04)] backdrop-blur-md">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void submit();
              }
            }}
            rows={1}
            disabled={busy}
            placeholder="Ask the agent to flag, explain, or filter suspicious activity..."
            className={cn(
              "max-h-32 w-full resize-none border-0 bg-transparent px-1 py-1 text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-0 disabled:opacity-50"
            )}
          />
          <div className="flex items-center justify-between border-t border-slate-100 pt-2.5 mt-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                className="inline-flex h-7 w-7 items-center justify-center rounded-full text-slate-400 hover:bg-slate-100 hover:text-slate-600 transition"
                title="Attach files"
              >
                <Paperclip className="h-4 w-4" />
              </button>
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-50 border border-slate-200/60 px-3 py-1 text-[11px] font-semibold text-slate-600 cursor-default select-none shadow-[0_1px_2px_rgba(0,0,0,0.02)]">
                <Sparkles className="h-3 w-3 text-cyan-500 animate-pulse" />
                Reasoning
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-50 border border-slate-200/60 px-3 py-1 text-[11px] font-semibold text-slate-600 cursor-default select-none shadow-[0_1px_2px_rgba(0,0,0,0.02)]">
                Deep Analysis
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-50 border border-slate-200/60 px-3 py-1 text-[11px] font-semibold text-slate-600 cursor-default select-none shadow-[0_1px_2px_rgba(0,0,0,0.02)]">
                Explanations
              </span>
            </div>

            <button
              type="button"
              onClick={() => void submit()}
              disabled={busy || !input.trim()}
              className={cn(
                "inline-flex items-center justify-center gap-1.5 rounded-full px-5 py-1.5 text-xs font-semibold tracking-wide transition shadow-sm",
                "bg-cyan-500 text-white hover:bg-cyan-400 hover:shadow-[0_4px_12px_rgba(6,182,212,0.3)]",
                "disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-450 disabled:shadow-none"
              )}
            >
              {busy ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Running
                </>
              ) : (
                <>
                  <Send className="h-3.5 w-3.5" />
                  Send
                </>
              )}
            </button>
          </div>
        </div>
        <div className="mx-auto mt-2 flex max-w-3xl items-center justify-between px-1 text-[10px] text-slate-400 font-medium">
          <span>Press Enter to send · Shift+Enter for newline</span>
          <span>The agent will decide which tools to call based on your query.</span>
        </div>
      </div>
    </div>
  );
}

function EmptyState({ onPick }: { onPick: (q: string) => void }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 15, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -15, scale: 0.98 }}
      transition={{ duration: 0.35, ease: "easeOut" }}
      className="mx-auto mt-14 max-w-xl text-center"
    >
      <div className="relative w-32 h-32 mx-auto mb-6 flex items-center justify-center">
        <div className="glass-orb absolute inset-0 rounded-full" />
        <div className="absolute inset-0 bg-gradient-to-tr from-cyan-400/25 to-sky-400/25 rounded-full blur-md opacity-50 pointer-events-none" />
      </div>
      <h1 className="text-3xl font-extrabold tracking-tight text-slate-800">
        Suspicious Activity Detection
      </h1>
      <p className="mt-1.5 text-2xl font-bold text-cyan-600">
        How can I assist you today?
      </p>
      <p className="mt-3 mx-auto max-w-md text-xs leading-relaxed text-slate-400 font-semibold">
        Ask me questions in natural language. I will parse your request, trigger appropriate agent workflows (EDA, risk classifiers, explanation components), and highlight anomalous financial flows.
      </p>
      <div className="mt-8 flex flex-wrap justify-center gap-2 max-w-lg mx-auto">
        {[
          "Analyse this dataset for suspicious activity",
          "Flag high-risk customers in the last 30 days",
          "Show structuring patterns above $9,000",
          "Analyse C00042 for suspicious activity",
        ].map((q) => (
          <motion.button
            key={q}
            type="button"
            onClick={() => onPick(q)}
            whileHover={{ y: -2, scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            className="rounded-full border border-slate-200/80 bg-white/80 px-4 py-2 text-xs text-slate-600 font-semibold shadow-[0_2px_8px_rgba(0,0,0,0.01)] transition-all duration-200 hover:border-cyan-400 hover:bg-cyan-50/40 hover:text-cyan-700"
          >
            {q}
          </motion.button>
        ))}
      </div>
    </motion.div>
  );
}

const TOOL_ICONS: Record<ToolName, React.ComponentType<{ className?: string }>> = {
  eda: ListTree,
  feature_engineer: GitBranch,
  anomaly_detection: Radar,
  risk_classification: Gauge,
  explanation: MessageSquareWarning,
  account_explanation: ShieldCheck,
};

function MessageBubble({
  message,
  onExpand,
}: {
  message: ChatMessage;
  onExpand: (rowId: string) => void;
}) {
  const isUser = message.role === "user";

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 15 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -10 }}
      transition={{ duration: 0.3, ease: "easeOut" }}
      className={cn(
        "flex gap-3 group",
        isUser ? "flex-row-reverse text-right" : "flex-row text-left"
      )}
    >
      <div
        className={cn(
          "grid h-8 w-8 shrink-0 place-items-center rounded-full text-white shadow",
          isUser
            ? "bg-gradient-to-br from-cyan-500 to-sky-600 shadow-indigo-100 shadow-md"
            : "bg-gradient-to-br from-cyan-500 to-sky-600 shadow-cyan-100 shadow-md"
        )}
      >
        {isUser ? (
          <UserIcon className="h-4 w-4 text-white" />
        ) : (
          <Bot className="h-4 w-4 text-white" />
        )}
      </div>

      <div
        className={cn(
          "min-w-0 flex-1",
          isUser ? "items-end" : "items-start"
        )}
      >
        <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
          {isUser ? "You" : "Agent"}
        </div>

        <div
          className={cn(
            "inline-block rounded-2xl px-4 py-2.5 text-left text-sm leading-relaxed",
            isUser
              ? "bg-gradient-to-r from-cyan-500 to-sky-600 text-white shadow-md shadow-cyan-100"
              : "border border-slate-200/50 bg-white/80 text-slate-800 shadow-[0_2px_8px_rgba(0,0,0,0.02)] backdrop-blur-sm"
          )}
        >
          <p className="whitespace-pre-wrap break-words font-medium">{message.text}</p>
        </div>

        {!isUser && <AgentBody message={message} onExpand={onExpand} />}
      </div>
    </motion.div>
  );
}

function AgentBody({
  message,
  onExpand,
}: {
  message: ChatMessage;
  onExpand: (rowId: string) => void;
}) {
  if (message.status === "parsing")
    return <Step text="Parsing your query and constructing an execution plan…" />;
  if (message.status === "running")
    return <Step text="Agent is running its tools…" />;
  if (message.status === "error")
    return (
      <div className="mt-2 rounded-xl border border-rose-200 bg-rose-50/80 px-3 py-2.5 text-xs text-rose-700 shadow-sm">
        {message.result?.error ?? "Agent failed to run. Is the backend online?"}
      </div>
    );
  if (!message.parsed) return null;

  const parsed = message.parsed;
  const plan = message.plan ?? [];
  const result = message.result;
  const filters = parsed.filters ?? {};
  const filterChips: { key: string; value: string }[] = [];
  if (filters.date_from) filterChips.push({ key: "from", value: filters.date_from });
  if (filters.date_to) filterChips.push({ key: "to", value: filters.date_to });
  if (filters.payment_type) filterChips.push({ key: "type", value: filters.payment_type });
  if (filters.currency) filterChips.push({ key: "currency", value: filters.currency });
  if (filters.amount_min !== undefined)
    filterChips.push({ key: "min amount", value: `$${filters.amount_min}` });
  if (filters.amount_max !== undefined)
    filterChips.push({ key: "max amount", value: `$${filters.amount_max}` });
  if (parsed.accounts.length)
    filterChips.push({ key: "accounts", value: parsed.accounts.join(", ") });
  if (parsed.typologies.length)
    filterChips.push({ key: "typologies", value: parsed.typologies.join(", ") });

  return (
    <div className="mt-3 space-y-3">
      {/* Intent + filter chips */}
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="rounded-full bg-indigo-50 border border-indigo-150 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-indigo-600 shadow-[0_1px_2px_rgba(0,0,0,0.01)]">
          {parsed.intent.replace(/_/g, " ")}
        </span>
        {parsed.is_targeted && (
          <span className="rounded-full bg-amber-50 border border-amber-150 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-amber-600 shadow-[0_1px_2px_rgba(0,0,0,0.01)]">
            targeted
          </span>
        )}
        {filterChips.map((c) => (
          <span
            key={c.key}
            className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white px-2.5 py-0.5 font-mono text-[10px] text-slate-500 shadow-[0_1px_2px_rgba(0,0,0,0.01)]"
          >
            <Filter className="h-2.5 w-2.5 text-slate-400" />
            {c.key}: <span className="text-slate-700 font-semibold">{c.value}</span>
          </span>
        ))}
      </div>

      {/* Execution plan */}
      <div className="rounded-xl border border-slate-200/50 bg-white/70 p-4 shadow-[0_4px_16px_rgba(0,0,0,0.02)]">
        <div className="mb-3 flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-slate-400">
          <ListTree className="h-3.5 w-3.5 text-indigo-500" />
          Agent Execution Plan
        </div>
        <ol className="space-y-2">
          {plan.length === 0 && (
            <li className="text-xs text-slate-400 font-medium">
              The agent decided no tools are required for this query.
            </li>
          )}
          {plan.map((step, idx) => {
            const Icon = TOOL_ICONS[step.tool] ?? ChevronRight;
            return (
              <li
                key={step.tool + idx}
                className="flex items-start gap-2.5 text-xs"
              >
                <span
                  className={cn(
                    "grid h-5 w-5 shrink-0 place-items-center rounded bg-slate-50 border border-slate-200/60 shadow-sm",
                    toolIconColor(step.tool)
                  )}
                >
                  <Icon className="h-3 w-3" />
                </span>
                <span className="font-mono text-slate-700 font-bold">{step.tool}</span>
                <span className="text-slate-450 font-medium">— {step.reason}</span>
              </li>
            );
          })}
        </ol>
      </div>

      {/* Results */}
      {result?.warning && (
        <div className="rounded-xl border border-amber-200 bg-amber-55/80 px-3 py-2.5 text-xs text-amber-700 shadow-sm">
          {result.warning}
        </div>
      )}
      {result?.error && (
        <div className="rounded-xl border border-rose-200 bg-rose-55/80 px-3 py-2.5 text-xs text-rose-700 shadow-sm">
          {result.error}
        </div>
      )}

      {result && !result.error && !result.warning && (
        <ResultBody result={result} message={message} onExpand={onExpand} />
      )}
    </div>
  );
}

function Step({ text }: { text: string }) {
  return (
    <div className="mt-2.5 inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-xs font-semibold text-slate-700 shadow-sm">
      <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-500" />
      {text}
    </div>
  );
}

function ResultBody({
  result,
  message,
  onExpand,
}: {
  result: QueryResult;
  message: ChatMessage;
  onExpand: (rowId: string) => void;
}) {
  const to = result.tool_outputs;
  const nRows = to.n_rows_after_filter ?? result.n_total ?? 0;
  const det = to.anomaly_detection;
  const risk = to.risk_classification;

  return (
    <div className="space-y-4">
      {/* Summary stats */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Rows analysed" value={nRows} color="slate" />
        <Stat label="High risk" value={det?.n_flagged_high ?? 0} color="rose" />
        <Stat label="Medium risk" value={det?.n_flagged_medium ?? 0} color="amber" />
        <Stat label="Low risk" value={det?.n_flagged_low ?? 0} color="emerald" />
      </div>

      {det && risk && (det.n_flagged_at_or_above_threshold ?? 0) > 0 && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <RiskBreakdown detection={det} risk={risk} />
          <TypologyBreakdown data={det.typology_breakdown ?? {}} />
        </div>
      )}

      {to.account_explanation && (
        <div className="rounded-xl border border-fuchsia-200 bg-fuchsia-50/60 p-3 text-xs text-fuchsia-800 shadow-sm">
          <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-fuchsia-700">
            <ShieldCheck className="h-3.5 w-3.5 text-fuchsia-600" />
            Per-account narrative
          </div>
          <p className="leading-relaxed font-medium">{to.account_explanation}</p>
        </div>
      )}

      {result.suspicious.length > 0 ? (
        <ResultsTable
          rows={result.suspicious}
          expandedRowId={message.expandedRowId ?? null}
          onExpand={onExpand}
        />
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-center text-xs text-slate-400 font-semibold shadow-sm">
          No transactions flagged above the suspicion threshold.
        </div>
      )}

      <AcknowledgementsBar />
    </div>
  );
}

const STAT_COLORS: Record<string, string> = {
  slate: "border-slate-200 bg-white text-slate-800 shadow-sm",
  rose: "border-rose-200/60 bg-rose-50/60 text-rose-700 shadow-sm",
  amber: "border-amber-200/60 bg-amber-50/60 text-amber-700 shadow-sm",
  emerald: "border-emerald-200/60 bg-emerald-50/60 text-emerald-700 shadow-sm",
};

function Stat({
  label,
  value,
  color,
}: {
  label: string;
  value: number | string;
  color: keyof typeof STAT_COLORS;
}) {
  return (
    <div className={`rounded-lg border p-3 ${STAT_COLORS[color]}`}>
      <div className="text-[10px] uppercase tracking-wider opacity-80">
        {label}
      </div>
      <div className="mt-0.5 font-mono text-lg tabular-nums">{value}</div>
    </div>
  );
}
