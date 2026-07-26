import { Sparkles } from "lucide-react";

export default function AcknowledgementsBar() {
  return (
    <div className="flex items-center justify-between gap-2 rounded-xl border border-slate-200/50 bg-white/70 px-3 py-2 text-[10px] text-slate-400 font-semibold shadow-sm">
      <span className="inline-flex items-center gap-1.5">
        <Sparkles className="h-3 w-3 text-cyan-500" />
        Suspicious Activity Detection System · Problem Statement 1
      </span>
      <span className="font-mono text-slate-400">
        Dynamic AML agent · LightGBM + Rules + SHAP
      </span>
    </div>
  );
}
