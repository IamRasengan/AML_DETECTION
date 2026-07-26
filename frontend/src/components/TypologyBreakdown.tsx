import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtNum } from "../lib/utils";

const PALETTE = [
  "#6366f1", "#8b5cf6", "#ec4899", "#f43f5e",
  "#f59e0b", "#10b981", "#14b8a6", "#0ea5e9",
  "#64748b", "#a3a3a3",
];

interface Props {
  data: Record<string, number>;
}

export default function TypologyBreakdown({ data }: Props) {
  const entries = Object.entries(data)
    .sort(([, a], [, b]) => b - a)
    .slice(0, 10)
    .map(([name, value]) => ({ name: name.replace(/_/g, " "), value }));

  const total = entries.reduce((acc, d) => acc + d.value, 0);

  if (entries.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200/50 bg-white/80 p-4 text-center text-xs text-slate-400 font-semibold shadow-sm">
        No typology flags detected.
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-slate-200/50 bg-white/90 p-4 shadow-[0_4px_16px_rgba(0,0,0,0.02)]">
      <div className="mb-3 text-[11px] font-bold uppercase tracking-wider text-slate-400">
        Detected typologies · {fmtNum(total)} hits
      </div>
      <div className="h-44">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={entries}
            layout="vertical"
            margin={{ left: 4, right: 12, top: 4, bottom: 4 }}
          >
            <XAxis type="number" hide />
            <YAxis
              dataKey="name"
              type="category"
              width={110}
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
            <Bar dataKey="value" radius={[0, 4, 4, 0]}>
              {entries.map((_, i) => (
                <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
