"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api/client";

type HealthState =
  | { kind: "checking" }
  | {
      kind: "online";
      service: string;
      version: string;
      environment: string;
      mode: {
        synthetic_dataset_lock: boolean;
        allow_real_calls: boolean;
        call_recording_enabled: boolean;
        telephony_adapter: string;
        voice_adapter: string;
        llm_adapter: string;
        oms_adapter: string;
      };
    }
  | { kind: "offline"; message: string };

export function HealthCheck() {
  const [state, setState] = useState<HealthState>({ kind: "checking" });

  useEffect(() => {
    let cancelled = false;

    api
      .GET("/api/v1/health/live")
      .then(({ data, response }) => {
        if (cancelled) {
          return;
        }
        if (data) {
          setState({
            kind: "online",
            service: data.service,
            version: data.version,
            environment: data.environment,
            mode: data.mode,
          });
          return;
        }
        setState({
          kind: "offline",
          message: `The backend returned HTTP ${response.status}.`,
        });
      })
      .catch((error: unknown) => {
        if (cancelled) {
          return;
        }
        setState({
          kind: "offline",
          message:
            error instanceof Error
              ? error.message
              : "The backend is not reachable from this browser.",
        });
      });

    return () => {
      cancelled = true;
    };
  }, []);

  if (state.kind === "checking") {
    return (
      <div className="flex items-center gap-3 text-sm text-slate-400">
        <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-amber-400" />
        Checking backend liveness…
      </div>
    );
  }

  if (state.kind === "offline") {
    return (
      <div className="rounded-xl border border-rose-500/30 bg-rose-500/5 p-4">
        <div className="flex items-center gap-3">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-400" />
          <p className="font-medium text-rose-200">Backend not reachable</p>
        </div>
        <p className="mt-2 text-sm text-rose-100/70">{state.message}</p>
        <p className="mt-3 text-xs text-slate-400">
          Start the API with{" "}
          <code className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-200">
            uvicorn app.main:app --reload
          </code>{" "}
          from the <code className="text-slate-200">backend</code> directory.
        </p>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4">
      <div className="flex flex-wrap items-center gap-3">
        <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
        <p className="font-medium text-emerald-200">Backend online</p>
        <span className="text-xs text-slate-400">
          {state.service} · v{state.version} · {state.environment}
        </span>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
        <ModeItem label="Telephony" value={state.mode.telephony_adapter} />
        <ModeItem label="Voice" value={state.mode.voice_adapter} />
        <ModeItem label="LLM" value={state.mode.llm_adapter} />
        <ModeItem label="OMS" value={state.mode.oms_adapter} />
        <ModeItem
          label="Real calls"
          value={state.mode.allow_real_calls ? "enabled" : "disabled"}
        />
        <ModeItem
          label="Recording"
          value={state.mode.call_recording_enabled ? "enabled" : "disabled"}
        />
      </dl>
      <p className="mt-3 text-xs text-slate-400">
        These are adapter selections, not proof of a live external integration.
      </p>
    </div>
  );
}

function ModeItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2">
      <dt className="text-slate-500">{label}</dt>
      <dd className="mt-0.5 font-medium text-slate-200">{value}</dd>
    </div>
  );
}
