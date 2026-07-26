import { useEffect, useState } from "react";
import {
  Database,
  Boxes,
  Coins,
  AlertTriangle,
  Sparkles,
  Zap,
} from "lucide-react";
import {
  fetchDatasetInfo,
  fetchMetrics,
  type DatasetInfo,
  type Metrics,
} from "../lib/api";
import { cn, fmtNum, fmtPct } from "../lib/utils";

export const EXAMPLE_QUERIES: string[] = [
  "Analyse this dataset for suspicious activity",
  "Flag high-risk customers in the last 30 days",
  "Show structuring patterns above $9,000",
  "Analyse C00042 for suspicious activity",
  "Who has cycle or round-trip patterns?",
  "Inspect customers using WIRE in USD over $25,000",
];

interface Props {
  onPick: (text: string) => void;
}

export default function Sidebar({ onPick }: Props) {
  const [info, setInfo] = useState<DatasetInfo | null>(null);
  const [m, setM] = useState<Metrics | null>(null);

  useEffect(() => {
    fetchDatasetInfo()
      .then(setInfo)
      .catch(() => setInfo(null));
    fetchMetrics()
      .then(setM)
      .catch(() => setM(null));
  }, []);

  return (
    <aside className="flex h-full w-80 shrink-0 flex-col gap-4 overflow-y-auto border-r border-slate-200/40 bg-white/30 p-4 backdrop-blur-lg">
      <section className="rounded-xl border border-slate-200/50 bg-white/70 p-4 shadow-[0_4px_16px_rgba(0,0,0,0.02)]">
        <h2 className="mb-3 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-400">
          <Database className="h-3.5 w-3.5 text-cyan-500" />
          Dataset
        </h2>
        <dl className="space-y-2 text-sm">
          <StatRow label="Transactions" value={fmtNum(info?.n_rows)} />
          <StatRow label="Columns" value={info ? String(info.n_columns) : "—"} />
          <StatRow label="Suspicious" value={fmtPct(info?.suspicious_pct, 3)} />
        </dl>
        {info?.typology_counts && (
          <div className="mt-4">
            <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Typology mix
            </div>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(info.typology_counts)
                .slice(0, 8)
                .map(([typology, count]) => (
                  <span
                    key={typology}
                    className={cn(
                      "rounded border px-2 py-0.5 font-mono text-[10px] text-slate-600 transition",
                      "border-slate-200 bg-slate-50/50"
                    )}
                    title={`${count} transactions`}
                  >
                    {typology} · {count}
                  </span>
                ))}
            </div>
          </div>
        )}
      </section>

      <section className="grid grid-cols-2 gap-3">
        <MetricCard
          icon={<Boxes className="h-3.5 w-3.5 text-sky-500" />}
          label="Accounts"
          value={fmtNum(m?.n_accounts)}
        />
        <MetricCard
          icon={<Coins className="h-3.5 w-3.5 text-amber-500" />}
          label="Currencies"
          value={m ? String(m.n_currencies) : "—"}
        />
        <MetricCard
          icon={<AlertTriangle className="h-3.5 w-3.5 text-rose-500" />}
          label="Suspicious"
          value={fmtPct(m?.suspicious_pct, 2)}
        />
        <MetricCard
          icon={<Sparkles className="h-3.5 w-3.5 text-cyan-500" />}
          label="Txns"
          value={fmtNum(m?.n_transactions)}
        />
      </section>

      <section className="rounded-xl border border-slate-200/50 bg-white/70 p-4 shadow-[0_4px_16px_rgba(0,0,0,0.02)]">
        <h2 className="mb-2 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-400">
          <Zap className="h-3.5 w-3.5 text-cyan-500" />
          Try a query
        </h2>
        <div className="space-y-1.5">
          {EXAMPLE_QUERIES.map((q, idx) => (
            <button
              key={q}
              type="button"
              onClick={() => onPick(q)}
              className={cn(
                "group flex w-full items-start gap-2 rounded-lg border border-transparent px-3 py-2 text-left text-xs text-slate-600 transition-all duration-200",
                "hover:border-cyan-200 hover:bg-cyan-50/40 hover:shadow-[0_2px_8px_rgba(6,182,212,0.06)]"
              )}
            >
              <span className="mt-0.5 font-mono text-[10px] text-slate-400 group-hover:text-cyan-500">
                {String(idx + 1).padStart(2, "0")}
              </span>
              <span className="leading-relaxed font-medium group-hover:text-cyan-700">{q}</span>
            </button>
          ))}
        </div>
      </section>

    </aside>
  );
}

function StatRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-2 border-b border-slate-100/80 pb-1.5 last:border-0 last:pb-0">
      <dt className="text-xs text-slate-400 font-medium">{label}</dt>
      <dd className="font-mono text-sm font-semibold tabular-nums text-slate-800">{value}</dd>
    </div>
  );
}

function MetricCard({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200/50 bg-white/70 p-3 shadow-[0_4px_16px_rgba(0,0,0,0.02)]">
      <div className="mb-1 flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
        {icon}
        {label}
      </div>
      <div className="font-mono text-lg font-bold tabular-nums text-slate-800">
        {value}
      </div>
    </div>
  );
}
