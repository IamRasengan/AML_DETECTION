import React, { Component, ErrorInfo, ReactNode } from "react";
import { AlertOctagon, RotateCcw } from "lucide-react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export default class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    error: null,
  };

  public static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("ErrorBoundary caught an unhandled exception:", error, errorInfo);
  }

  private handleReload = () => {
    this.setState({ hasError: false, error: null });
    window.location.reload();
  };

  public render() {
    if (this.state.hasError) {
      return (
        <div className="flex h-full w-full items-center justify-center p-6 bg-slate-950">
          <div className="glass-panel max-w-md rounded-2xl p-6 text-center shadow-2xl border border-rose-500/30">
            <div className="mx-auto mb-4 grid h-12 w-12 place-items-center rounded-xl bg-rose-500/20 text-rose-400 border border-rose-500/30">
              <AlertOctagon className="h-6 w-6" />
            </div>
            <h2 className="font-display text-lg font-bold text-white">Application Exception</h2>
            <p className="mt-2 text-xs text-slate-400 leading-relaxed">
              An unexpected UI error occurred. The application state has been safely caught.
            </p>
            {this.state.error && (
              <pre className="mt-3 overflow-x-auto rounded-lg border border-white/5 bg-slate-900/80 p-3 font-mono text-[10px] text-rose-300 text-left">
                {this.state.error.message}
              </pre>
            )}
            <button
              type="button"
              onClick={this.handleReload}
              className="mt-5 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-rose-600 px-4 py-2 text-xs font-bold text-white shadow-lg transition hover:brightness-110"
            >
              <RotateCcw className="h-4 w-4" />
              <span>Reload Console</span>
            </button>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
