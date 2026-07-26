import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  ChevronRight,
  ChevronDown,
  HelpCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SuspiciousRow } from "../lib/api";
import {
  cn,
  fmtTime,
  fmtUsd,
  riskColor,
  actionColor,
  typologyColor,
} from "../lib/utils";

interface Props {
  rows: SuspiciousRow[];
  expandedRowId?: string | null;
  onExpand: (rowId: string) => void;
}

export default function ResultsTable({ rows, expandedRowId, onExpand }: Props) {
  const [sortKey, setSortKey] = useState<"score" | "amount" | "timestamp">("score");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const sorted = [...rows].sort((a, b) => {
    let cmp = 0;
    if (sortKey === "score") cmp = a.score - b.score;
    else if (sortKey === "amount") cmp = a.amount - b.amount;
    else cmp = a.timestamp.localeCompare(b.timestamp);
    return sortDir === "asc" ? cmp : -cmp;
  });

  const toggle = (k: typeof sortKey) => {
    if (sortKey === k) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortKey(k);
      setSortDir("desc");
    }
  };

  const SortIcon = ({ k }: { k: typeof sortKey }) =>
    sortKey === k ? (
      sortDir === "asc" ? (
        <ChevronDown className="inline h-3 w-3" />
      ) : (
        <ChevronRight className="inline h-3 w-3 rotate-90" />
      )
    ) : (
      <span className="inline-block w-3" />
    );

  return (
    <div className="overflow-hidden rounded-xl border border-slate-250 bg-white/90 shadow-[0_4px_16px_rgba(0,0,0,0.02)]">
      <table className="w-full text-left text-xs text-slate-700">
        <thead className="bg-slate-50 border-b border-slate-200/60 text-[10px] font-bold uppercase tracking-wider text-slate-400">
          <tr>
            <th className="px-3 py-2.5 font-bold">Txn</th>
            <th className="px-3 py-2.5 font-bold">Time</th>
            <th className="px-3 py-2.5 font-bold">Path</th>
            <th
              className="cursor-pointer select-none px-3 py-2.5 font-bold hover:text-indigo-600"
              onClick={() => toggle("amount")}
            >
              Amount <SortIcon k="amount" />
            </th>
            <th className="px-3 py-2.5 font-bold">Type</th>
            <th className="px-3 py-2.5 font-bold">Risk</th>
            <th
              className="cursor-pointer select-none px-3 py-2.5 font-bold hover:text-indigo-600"
              onClick={() => toggle("score")}
            >
              Score <SortIcon k="score" />
            </th>
            <th className="px-3 py-2.5 font-bold">Typologies</th>
            <th className="px-3 py-2.5 font-bold">Action</th>
            <th className="px-3 py-2.5 font-bold">Why?</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {sorted.map((r) => {
            const isOpen = expandedRowId === r.txn_id;
            return (
              <FragmentRow
                key={r.txn_id}
                row={r}
                isOpen={isOpen}
                onToggle={() => onExpand(r.txn_id)}
              />
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function FragmentRow({
  row,
  isOpen,
  onToggle,
}: {
  row: SuspiciousRow;
  isOpen: boolean;
  onToggle: () => void;
}) {
  return (
    <>
      <tr className="hover:bg-slate-50/50 transition-colors">
        <td className="px-3 py-2 font-mono text-[10px] text-slate-400">
          {row.txn_id}
        </td>
        <td className="px-3 py-2 font-mono text-[10px] text-slate-400">
          {fmtTime(row.timestamp)}
        </td>
        <td className="px-3 py-2 font-mono text-[10px] text-slate-650">
          <span className="rounded bg-slate-50 border border-slate-200/50 px-1.5 py-0.5 text-slate-600 font-medium">
            {row.from_account}
          </span>
          <span className="px-1 text-slate-400">→</span>
          <span className="rounded bg-slate-50 border border-slate-200/50 px-1.5 py-0.5 text-slate-600 font-medium">
            {row.to_account}
          </span>
        </td>
        <td className="px-3 py-2 font-mono text-[11px] font-semibold tabular-nums text-slate-800">
          {fmtUsd(row.amount, row.currency)}
        </td>
        <td className="px-3 py-2">
          <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-semibold font-mono text-slate-600">
            {row.payment_type}
          </span>
        </td>
        <td className="px-3 py-2">
          <span
            className={cn(
              "rounded border px-2 py-0.5 text-[10px] font-bold uppercase shadow-[0_1px_2px_rgba(0,0,0,0.01)]",
              riskColor(row.risk_level)
            )}
          >
            {row.risk_level}
          </span>
        </td>
        <td className="px-3 py-2">
          <div className="flex items-center gap-2">
            <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-100 border border-slate-200/30">
              <div
                className={cn(
                  "h-full rounded-full",
                  row.risk_level === "high"
                    ? "bg-rose-500"
                    : row.risk_level === "medium"
                    ? "bg-amber-500"
                    : "bg-emerald-500"
                )}
                style={{ width: `${Math.min(100, Math.max(0, row.score * 100))}%` }}
              />
            </div>
            <span className="font-mono text-[10px] font-semibold tabular-nums text-slate-700">
              {row.score.toFixed(2)}
            </span>
          </div>
        </td>
        <td className="px-3 py-2">
          <div className="flex flex-wrap gap-1">
            {row.detected_typologies.length === 0 && (
              <span className="text-[10px] text-slate-400">—</span>
            )}
            {row.detected_typologies.slice(0, 3).map((t) => (
              <span
                key={t}
                className={cn(
                  "rounded border px-1.5 py-0.5 font-mono text-[9px] font-bold lowercase shadow-[0_1px_2px_rgba(0,0,0,0.01)]",
                  typologyColor(t)
                )}
              >
                {t.replace(/_/g, " ")}
              </span>
            ))}
            {row.detected_typologies.length > 3 && (
              <span className="text-[10px] text-slate-450 font-bold">
                +{row.detected_typologies.length - 3}
              </span>
            )}
          </div>
        </td>
        <td className="px-3 py-2">
          <span
            className={cn(
              "rounded border px-2 py-0.5 text-[10px] font-bold uppercase shadow-[0_1px_2px_rgba(0,0,0,0.01)]",
              actionColor(row.action)
            )}
          >
            {row.action}
          </span>
        </td>
        <td className="px-3 py-2">
          <button
            type="button"
            onClick={onToggle}
            className={cn(
              "inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-0.5 text-[10px] text-slate-500 transition font-semibold shadow-sm bg-white",
              "hover:border-indigo-300 hover:bg-indigo-50/50 hover:text-indigo-600",
              isOpen && "border-indigo-400 bg-indigo-50/60 text-indigo-700 shadow-none"
            )}
          >
            <HelpCircle className="h-3 w-3 text-indigo-500" />
            {isOpen ? "Hide" : "Explain"}
          </button>
        </td>
      </tr>
      <tr>
        <td colSpan={10} className="p-0 border-none bg-slate-50/10">
          <AnimatePresence initial={false}>
            {isOpen && (
              <motion.div
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: "auto", opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.25, ease: "easeInOut" }}
                className="overflow-hidden px-4 py-3.5 border-b border-slate-200/60"
              >
                <ExplanationBlock row={row} />
              </motion.div>
            )}
          </AnimatePresence>
        </td>
      </tr>
    </>
  );
}

function ExplanationBlock({ row }: { row: SuspiciousRow }) {
  const shapEntries = Object.entries(row.shap_top ?? {})
    .sort(([, a], [, b]) => Math.abs(b) - Math.abs(a))
    .slice(0, 5);
  const shapData = shapEntries.map(([k, v]) => ({
    name: k.replace(/_/g, " "),
    value: v,
  }));

  return (
    <div className="flex flex-col gap-4 sm:flex-row">
      <div className="flex-1">
        <div className="mb-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
          Why the agent flagged this
        </div>
        {row.explanation ? (
          <p className="text-xs leading-relaxed text-slate-600 font-medium">
            {row.explanation}
          </p>
        ) : (
          <p className="text-xs text-slate-400 font-medium">
            No narrative explanation available.
          </p>
        )}
        <div className="mt-3 grid grid-cols-2 gap-2 text-[10px] sm:grid-cols-3">
          <KV label="ML score" value={row.ml_score?.toFixed(3) ?? "—"} />
          <KV label="Rule score" value={row.rule_score?.toFixed(3) ?? "—"} />
          <KV
            label="Ground truth typology"
            value={row.original_typology ?? "—"}
          />
        </div>
      </div>

      {shapData.length > 0 && (
        <div className="w-full sm:w-72">
          <div className="mb-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
            Top SHAP contributors
          </div>
          <div className="h-32">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={shapData}
                layout="vertical"
                margin={{ left: 10, right: 10, top: 0, bottom: 0 }}
              >
                <XAxis type="number" hide />
                <YAxis
                  dataKey="name"
                  type="category"
                  width={120}
                  tick={{ fill: "#64748b", fontSize: 10 }}
                />
                <Tooltip
                  cursor={{ fill: "rgba(148,163,184,0.06)" }}
                  contentStyle={{
                    background: "#ffffff",
                    border: "1px solid #e2e8f0",
                    borderRadius: 8,
                    fontSize: 11,
                    color: "#334155",
                    boxShadow: "0 4px 12px rgba(0,0,0,0.03)",
                  }}
                />
                <Bar dataKey="value" radius={2}>
                  {shapData.map((d, i) => (
                    <Cell
                      key={i}
                      fill={d.value >= 0 ? "#f43f5e" : "#10b981"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </div>
  );
}

function KV({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 shadow-[0_2px_4px_rgba(0,0,0,0.01)]">
      <div className="text-[9px] font-bold uppercase tracking-wider text-slate-400">
        {label}
      </div>
      <div className="font-mono text-[11px] font-semibold tabular-nums text-slate-800">
        {value}
      </div>
    </div>
  );
}
