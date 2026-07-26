/**
 * Tailwind helpers.
 */
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { Action, RiskLevel } from "./api";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

const RISK_CLASSES: Record<RiskLevel, string> = {
  high: "bg-red-50 text-red-700 border-red-200 ring-red-100",
  medium: "bg-amber-50 text-amber-700 border-amber-200 ring-amber-100",
  low: "bg-emerald-50 text-emerald-700 border-emerald-200 ring-emerald-100",
};

export function riskColor(level: RiskLevel | string): string {
  return RISK_CLASSES[(level as RiskLevel) ?? "low"] ?? RISK_CLASSES.low;
}

const ACTION_CLASSES: Record<Action, string> = {
  report: "bg-rose-50 text-rose-700 border-rose-200",
  review: "bg-amber-50 text-amber-700 border-amber-200",
  monitor: "bg-slate-100 text-slate-700 border-slate-200",
};

export function actionColor(action: Action | string): string {
  return (
    ACTION_CLASSES[(action as Action) ?? "monitor"] ?? ACTION_CLASSES.monitor
  );
}

const TYPOLOGY_CLASSES: Record<string, string> = {
  structuring: "bg-fuchsia-50 text-fuchsia-700 border-fuchsia-200",
  smurfing: "bg-pink-50 text-pink-700 border-pink-200",
  layering: "bg-violet-50 text-violet-700 border-violet-200",
  fan_out: "bg-sky-50 text-sky-700 border-sky-200",
  fan_in: "bg-sky-50 text-sky-700 border-sky-200",
  cycle: "bg-cyan-50 text-cyan-700 border-cyan-200",
  rapid_cashout: "bg-orange-50 text-orange-700 border-orange-200",
  round_amounts: "bg-teal-50 text-teal-700 border-teal-200",
  velocity: "bg-yellow-50 text-yellow-700 border-yellow-200",
  off_hours: "bg-slate-100 text-slate-600 border-slate-200",
};

export function typologyColor(typology: string): string {
  return (
    TYPOLOGY_CLASSES[typology] ??
    "bg-slate-600/15 text-slate-300 border-slate-500/40"
  );
}

const TOOL_ICON_COLORS: Record<string, string> = {
  eda: "text-cyan-500",
  feature_engineer: "text-sky-400",
  anomaly_detection: "text-amber-400",
  risk_classification: "text-rose-400",
  explanation: "text-emerald-400",
  account_explanation: "text-fuchsia-400",
};

export function toolIconColor(tool: string): string {
  return TOOL_ICON_COLORS[tool] ?? "text-slate-300";
}

export function fmtUsd(amount: number, currency = "USD"): string {
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: currency,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `$${amount.toFixed(2)}`;
  }
}

export function fmtTime(iso: string): string {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function fmtPct(x: number | null | undefined, digits = 2): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return `${(x * 100).toFixed(digits)}%`;
}

export function fmtNum(x: number | null | undefined): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return new Intl.NumberFormat("en-US").format(x);
}
