import { Cell, Pie, PieChart, Bar, BarChart as RBar, XAxis, YAxis, ResponsiveContainer, Tooltip } from "recharts";
import type { AnomalyDetectionOutput, RiskClassificationOutput } from "../lib/api";
import { fmtNum } from "../lib/utils";

interface Props {
  detection: AnomalyDetectionOutput;
  risk: RiskClassificationOutput;
}

const RISK_COLORS: Record<string, string> = {
  high: "#f43f5e",
  medium: "#f59e0b",
  low: "#10b981",
};

const ACTION_COLORS: Record<string, string> = {
  report: "#e11d48",
  review: "#f59e0b",
  monitor: "#64748b",
};

export default function RiskBreakdown({ detection, risk }: Props) {
  const riskData = [
    { name: "high", value: detection.n_flagged_high, key: "high" },
    { name: "medium", value: detection.n_flagged_medium, key: "medium" },
    { name: "low", value: detection.n_flagged_low, key: "low" },
  ].filter((d) => d.value > 0);

  const actionData = [
    { name: "report", value: risk.actions.report, key: "report" },
    { name: "review", value: risk.actions.review, key: "review" },
    { name: "monitor", value: risk.actions.monitor, key: "monitor" },
  ].filter((d) => d.value > 0);

  const total = detection.n_flagged_high + detection.n_flagged_medium + detection.n_flagged_low;

  return (
    <div className="rounded-xl border border-slate-200/50 bg-white/90 p-4 shadow-[0_4px_16px_rgba(0,0,0,0.02)]">
      <div className="mb-3 text-[11px] font-bold uppercase tracking-wider text-slate-400">
        Risk distribution · flagged {fmtNum(total)} transactions
      </div>
      <div className="flex flex-col gap-4 sm:flex-row">
        <div className="flex-1">
          <div className="mb-1.5 text-[9px] font-bold uppercase tracking-wider text-slate-400">By risk level</div>
          <div className="h-28">
            <ResponsiveContainer width="100%" height="100%">
              <RBar data={riskData} layout="vertical" margin={{ left: 4, right: 8, top: 4, bottom: 4 }}>
                <XAxis type="number" hide />
                <YAxis
                  dataKey="name"
                  type="category"
                  width={56}
                  tick={{ fill: "#64748b", fontSize: 10 }}
                />
                <Tooltip
                  cursor={{ fill: "rgba(148,163,184,0.06)" }}
                  contentStyle={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 8, fontSize: 11, color: "#334155", boxShadow: "0 4px 12px rgba(0,0,0,0.03)" }}
                />
                <Bar dataKey="value" radius={[0, 4, 4, 0]}>
                  {riskData.map((d, i) => (
                    <Cell key={i} fill={RISK_COLORS[d.key]} />
                  ))}
                </Bar>
              </RBar>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="flex-1">
          <div className="mb-1.5 text-[9px] font-bold uppercase tracking-wider text-slate-400">Recommended escalation</div>
          <div className="h-28">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={actionData}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={28}
                  outerRadius={48}
                  paddingAngle={2}
                >
                  {actionData.map((d, i) => (
                    <Cell key={i} fill={ACTION_COLORS[d.key]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 8, fontSize: 11, color: "#334155", boxShadow: "0 4px 12px rgba(0,0,0,0.03)" }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-1 flex flex-wrap justify-center gap-2 text-[10px]">
            {actionData.map((d) => (
              <span key={d.key} className="inline-flex items-center gap-1">
                <span
                  className="inline-block h-2 w-2 rounded-full"
                  style={{ background: ACTION_COLORS[d.key] }}
                />
                <span className="text-slate-400 font-semibold">{d.name}</span>
                <span className="font-mono text-slate-700 font-bold">{d.value}</span>
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
