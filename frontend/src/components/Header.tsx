import { useEffect, useState, useRef } from "react";
import { Shield, Upload, CheckCircle2, AlertCircle, Loader2 } from "lucide-react";
import { fetchHealth, uploadDataset, type Health } from "../lib/api";
import { cn } from "../lib/utils";

interface Props {
  version: string;
  onUploadSuccess?: (info: { filename: string; n_rows: number; n_accounts: number }) => void;
}

export default function Header({ version, onUploadSuccess }: Props) {
  const [health, setHealth] = useState<Health | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    const poll = () => {
      fetchHealth()
        .then((h) => !cancelled && setHealth(h))
        .catch(() => !cancelled && setHealth(null));
    };
    poll();
    const t = setInterval(poll, 10_000);
    return () => {
      cancelled = true;
      clearInterval(t);
    };
  }, []);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploading(true);
    setUploadMsg(null);
    try {
      const res = await uploadDataset(file);
      setUploadMsg({
        type: "success",
        text: `Uploaded ${res.filename} (${res.n_rows.toLocaleString()} rows, ${res.n_accounts} accounts)`
      });
      onUploadSuccess?.({
        filename: res.filename,
        n_rows: res.n_rows,
        n_accounts: res.n_accounts,
      });
    } catch (err: any) {
      setUploadMsg({
        type: "error",
        text: err?.response?.data?.detail || err?.message || "Failed to upload CSV dataset."
      });
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  return (
    <header className="sticky top-0 z-20 flex items-center justify-between border-b border-slate-200/50 bg-white/70 px-6 py-3 backdrop-blur-md">
      <div className="flex items-center gap-3">
        <div className="grid h-9 w-9 place-items-center rounded-lg bg-gradient-to-br from-cyan-500 to-sky-600 text-white shadow-md shadow-cyan-200/60">
          <Shield className="h-5 w-5" />
        </div>
        <div>
          <div className="flex items-baseline gap-2">
            <span className="text-base font-semibold tracking-tight text-slate-800">
              AML Guard
            </span>
          </div>
          <p className="text-xs text-slate-400 font-medium">
            Suspicious Activity Detection Agent
          </p>
        </div>
      </div>

      <div className="flex items-center gap-4">
        {uploadMsg && (
          <div className={cn(
            "flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold animate-in fade-in duration-300",
            uploadMsg.type === "success" ? "bg-emerald-50 text-emerald-700 border border-emerald-200" : "bg-rose-50 text-rose-700 border border-rose-200"
          )}>
            {uploadMsg.type === "success" ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertCircle className="h-3.5 w-3.5" />}
            <span>{uploadMsg.text}</span>
          </div>
        )}

        <input
          type="file"
          ref={fileInputRef}
          accept=".csv"
          onChange={handleFileChange}
          className="hidden"
        />

        <button
          type="button"
          disabled={uploading}
          onClick={() => fileInputRef.current?.click()}
          className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-sky-600 px-3.5 py-2 text-xs font-semibold text-white shadow-md shadow-cyan-200/60 transition hover:brightness-105 active:scale-95 disabled:opacity-50"
        >
          {uploading ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Upload className="h-4 w-4" />
          )}
          <span>{uploading ? "Parsing CSV..." : "Upload Transactions CSV"}</span>
        </button>
      </div>
    </header>
  );
}
