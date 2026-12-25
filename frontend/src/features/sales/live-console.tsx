"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { API_BASE, websocketBaseUrl } from "../../lib/api/base";

const DEMO_EMAIL = "admin@marico-demo.com";
const DEMO_PASSWORD = "MaricoDemo!2026";

type Tone = "neutral" | "ok" | "warn" | "bad";

interface Retailer {
  id: string;
  code: string;
  name: string;
  city: string;
  state: string;
  language_label: string;
  language_code: string;
  segment: string;
  distributor_code: string | null;
  suppressed: boolean;
}

interface RetailerContext {
  retailer: {
    id: string;
    code: string;
    name: string;
    city: string;
    state: string;
    language_label: string;
    language_code: string;
    outlet_type: string;
    segment: string;
    estimated_monthly_sales_inr: number;
  };
  distributor: { id: string | null; code: string | null; name: string | null; name_status: string | null };
  preference: {
    calling_window: string;
    preferred_brands: string;
    purchase_frequency_days: number;
    typical_order_value_inr: number;
    cross_sell_opportunity: string;
    do_not_call_flag: boolean;
  } | null;
  contacts: { synthetic_contact_id: string; phone_available: boolean; is_synthetic: boolean }[];
  suppression: { is_suppressed: boolean; reason: string | null; source: string | null };
  purchase_history: {
    transaction_code: string;
    sku_code: string;
    product: string;
    brand: string;
    pack_size: string;
    selling_unit: string;
    last_order_packs: number;
    previous_order_packs: number;
    average_monthly_packs: number;
    order_date: string;
    days_since_last_order: number;
  }[];
  inventory_snapshot: {
    snapshot_id: string;
    snapshot_date: string;
    observed_at: string;
    source_kind: string;
    source_system: string;
    is_live: boolean;
    age_days: number;
    note: string;
  } | null;
  inventory: {
    sku_code: string;
    product: string;
    brand: string;
    pack_size: string;
    selling_unit: string;
    available_packs: number;
    stock_status: string;
    billing_price_inr?: number;
  }[];
  recommended: {
    sku_code: string;
    product: string;
    brand: string;
    pack_size: string;
    selling_unit: string;
    billing_price_inr: number;
    mrp_inr: number;
  }[];
}

interface OrderItem {
  pack_id: string;
  sku_code: string;
  brand: string;
  product: string;
  pack_size: string;
  selling_unit: string;
  quantity_packs: number;
  unit_price_inr: number;
  line_total_inr: number;
}

interface OrderSummary {
  id: string;
  order_number: string;
  status: string;
  retailer: { id: string; code: string; name: string };
  distributor: { id: string; code: string; name: string | null; name_status: string };
  currency: string;
  items: OrderItem[];
  item_count: number;
  total_packs: number;
  subtotal_inr: number;
  tax_status: string;
  tax_amount_inr: number | null;
  total_inr: number;
  tax_note: string;
  confirmation_text: string | null;
  summary_hash: string | null;
  confirmed_at: string | null;
  created_at: string;
  updated_at: string;
}

interface VoiceSessionResponse {
  session_id: string;
  status: string;
  channel: string;
  disclaimer: string;
  greeting: string;
  retailer: Record<string, unknown>;
  language_code: string;
}

interface TranscriptEntry {
  id: string;
  role: "user" | "assistant" | "system";
  text: string;
  at: string;
}

interface TurnMetrics {
  stt_ms: number;
  llm_ms: number;
  tts_first_chunk_ms: number;
  speech_end_to_first_audio_ms: number;
  language_code?: string;
}

interface ToolEvent {
  id: string;
  name: string;
  ok: boolean;
  summary: string;
}

interface Dashboard {
  retailers: number;
  suppressed_retailers: number;
  orders: number;
  confirmed_orders: number;
  confirmed_value_inr: number;
  inventory_snapshot: { snapshot_date: string; is_live: boolean; source_kind: string } | null;
  recent_orders: { id: string; order_number: string; status: string; total_inr: number; created_at: string }[];
}

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
}

const scenarioChips = [
  "Haan, main aapka retailer bol raha hoon. Do minute hai.",
  "Parachute Coconut Oil 500 ml ke 12 pack chahiye, order mein daal do.",
  "Saffola Gold 5 litre ke 2 pack bhi add kar do.",
  "Aapka Saffola Gold 1 litre ka price kya hai?",
  "Haan, order confirm kar dijiye.",
  "Mera pichhla order galat aaya tha, complaint darj karo.",
  "Mujhe abhi order nahi chahiye, baad mein call karna.",
  "Mujhe dobara call mat karna.",
];

const CAPTURE_SAMPLE_RATE = 16000;
const VAD_VOICE_HINT = 0.008;
const BARGE_IN_RMS = 0.03;

const PCM_WORKLET_SOURCE = `
class MaricoPcmCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new Float32Array(1600);
    this.count = 0;
    this.phase = 0;
    this.ratio = sampleRate / 16000;
  }

  process(inputs) {
    const input = inputs[0];
    const channel = input && input[0];
    if (!channel) return true;
    for (let i = 0; i < channel.length; i += 1) {
      this.phase += 1;
      if (this.phase < this.ratio) continue;
      this.phase -= this.ratio;
      this.buffer[this.count] = channel[i];
      this.count += 1;
      if (this.count >= this.buffer.length) {
        let sum = 0;
        for (let j = 0; j < this.buffer.length; j += 1) {
          sum += this.buffer[j] * this.buffer[j];
        }
        const frame = this.buffer;
        this.buffer = new Float32Array(1600);
        this.count = 0;
        this.port.postMessage(
          { type: "frame", samples: frame, rms: Math.sqrt(sum / frame.length) },
          [frame.buffer],
        );
      }
    }
    return true;
  }
}
registerProcessor("marico-pcm-capture", MaricoPcmCapture);
`;

class MicCapture {
  private context: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private processor: ScriptProcessorNode | null = null;
  private workletNode: AudioWorkletNode | null = null;
  private mute: GainNode | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private workletUrl: string | null = null;
  private pending: number[] = [];
  private loudFrames = 0;
  private speakingCheck: () => boolean = () => false;

  async start(
    onChunk: (chunk: ArrayBuffer) => void,
    onBargeIn: () => void,
    speakingCheck: () => boolean,
    onLevel: (rms: number) => void,
    onEnded: () => void,
  ) {
    this.speakingCheck = speakingCheck;
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error("Microphone requires HTTPS or localhost in this browser.");
    }
    const Ctor =
      window.AudioContext ??
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    // Create and resume the context while the click still has user
    // activation; awaiting the permission prompt can lose it in Safari.
    this.context = new Ctor();
    const resumePromise = this.context.resume().catch(() => undefined);
    try {
      try {
        this.stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
            channelCount: 1,
          },
        });
      } catch (caught) {
        // Some browsers/drivers reject enhanced constraints outright. Retry
        // with the browser default input before surfacing the error.
        if (caught instanceof DOMException && caught.name === "NotAllowedError") throw caught;
        this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      }
    } catch (caught) {
      await this.context?.close().catch(() => undefined);
      this.context = null;
      throw caught;
    }
    await resumePromise;
    const track = this.stream.getAudioTracks()[0];
    if (!track) {
      await this.context.close().catch(() => undefined);
      this.context = null;
      throw new Error("No microphone input track was found.");
    }
    track.addEventListener("ended", onEnded);
    if (this.context.state === "suspended") {
      await this.context.resume().catch(() => undefined);
    }
    this.source = this.context.createMediaStreamSource(this.stream);
    const mute = this.context.createGain();
    mute.gain.value = 0;
    this.mute = mute;

    let usingWorklet = false;
    if (this.context.audioWorklet && typeof AudioWorkletNode !== "undefined") {
      try {
        const blob = new Blob([PCM_WORKLET_SOURCE], { type: "application/javascript" });
        this.workletUrl = URL.createObjectURL(blob);
        await this.context.audioWorklet.addModule(this.workletUrl);
        const node = new AudioWorkletNode(this.context, "marico-pcm-capture", {
          numberOfInputs: 1,
          numberOfOutputs: 1,
          outputChannelCount: [1],
        });
        this.workletNode = node;
        node.port.onmessage = (event: MessageEvent) => {
          if (this.workletNode !== node) return;
          const data = event.data as { type?: string; samples?: Float32Array; rms?: number };
          if (data.type !== "frame" || !data.samples) return;
          this.emitFrame(data.samples, Number(data.rms ?? 0), onBargeIn, onChunk, onLevel);
        };
        this.source.connect(node);
        node.connect(mute);
        usingWorklet = true;
      } catch {
        this.releaseWorklet();
      }
    }

    if (!usingWorklet) {
      // Fallback for browsers without AudioWorklet support.
      this.processor = this.context.createScriptProcessor(2048, 1, 1);
      this.processor.onaudioprocess = (event) => {
        const input = event.inputBuffer.getChannelData(0);
        const ratio = this.context!.sampleRate / CAPTURE_SAMPLE_RATE;
        for (let i = 0; i < input.length; i += ratio) {
          this.pending.push(input[Math.floor(i)]);
        }
        while (this.pending.length >= 1600) {
          const frame = Float32Array.from(this.pending.splice(0, 1600));
          this.emitFrame(frame, undefined, onBargeIn, onChunk, onLevel);
        }
      };
      this.source.connect(this.processor);
      this.processor.connect(mute);
    }

    mute.connect(this.context.destination);
    if (this.context.state !== "running") {
      await this.context.resume().catch(() => undefined);
    }
  }

  private emitFrame(
    samples: Float32Array,
    measuredRms: number | undefined,
    onBargeIn: () => void,
    onChunk: (chunk: ArrayBuffer) => void,
    onLevel: (rms: number) => void,
  ) {
    let rms = measuredRms;
    if (rms === undefined) {
      let sum = 0;
      for (let i = 0; i < samples.length; i += 1) sum += samples[i] * samples[i];
      rms = Math.sqrt(sum / samples.length);
    }
    if (this.speakingCheck() && rms > BARGE_IN_RMS) {
      this.loudFrames += 1;
      if (this.loudFrames >= 2) {
        this.loudFrames = 0;
        onBargeIn();
      }
    } else {
      this.loudFrames = 0;
    }
    onLevel(rms);
    const pcm = new Int16Array(samples.length);
    for (let i = 0; i < samples.length; i += 1) {
      const value = Math.max(-1, Math.min(1, samples[i]));
      pcm[i] = value < 0 ? value * 0x8000 : value * 0x7fff;
    }
    onChunk(pcm.buffer);
  }

  private releaseWorklet() {
    if (this.workletNode) {
      this.workletNode.port.onmessage = null;
      this.workletNode.disconnect();
      this.workletNode = null;
    }
    if (this.workletUrl) {
      URL.revokeObjectURL(this.workletUrl);
      this.workletUrl = null;
    }
  }

  stop() {
    this.releaseWorklet();
    this.processor?.disconnect();
    this.source?.disconnect();
    this.mute?.disconnect();
    this.stream?.getTracks().forEach((track) => {
      track.onended = null;
      track.stop();
    });
    void this.context?.close();
    this.context = null;
    this.stream = null;
    this.processor = null;
    this.mute = null;
    this.source = null;
    this.pending = [];
    this.loudFrames = 0;
  }
}

function formatCurrency(value: number) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(value);
}

function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: Tone }) {
  const classes: Record<Tone, string> = {
    neutral: "border-slate-700 bg-slate-800/80 text-slate-300",
    ok: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
    warn: "border-amber-500/30 bg-amber-500/10 text-amber-300",
    bad: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  };
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide ${classes[tone]}`}>
      {children}
    </span>
  );
}

export function LiveConsole() {
  const [token, setToken] = useState<string | null>(null);
  const [refreshToken, setRefreshToken] = useState<string | null>(null);
  const [email, setEmail] = useState(DEMO_EMAIL);
  const [password, setPassword] = useState(DEMO_PASSWORD);
  const [loginError, setLoginError] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);

  const [retailers, setRetailers] = useState<Retailer[]>([]);
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [context, setContext] = useState<RetailerContext | null>(null);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);

  const [session, setSession] = useState<VoiceSessionResponse | null>(null);
  const [callState, setCallState] = useState<"idle" | "connecting" | "active" | "ended">("idle");
  const [agentState, setAgentState] = useState("idle");
  const [micOn, setMicOn] = useState(false);
  const [micLevel, setMicLevel] = useState(0);
  const [micHeard, setMicHeard] = useState(false);
  const [micNoSignal, setMicNoSignal] = useState(false);
  const [wsReady, setWsReady] = useState(false);
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [toolEvents, setToolEvents] = useState<ToolEvent[]>([]);
  const [order, setOrder] = useState<OrderSummary | null>(null);
  const [metrics, setMetrics] = useState<TurnMetrics[]>([]);
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<string | null>(null);
  const [humanTakeover, setHumanTakeover] = useState(false);
  const [callSeconds, setCallSeconds] = useState(0);
  const [campaignContext, setCampaignContext] = useState<{
    id: string;
    memberId: string;
  } | null>(null);
  const [callbackId, setCallbackId] = useState<string | null>(null);
  const [queueMessage, setQueueMessage] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const micRef = useRef<MicCapture | null>(null);
  const lastMicLevelUiRef = useRef(0);
  const lastMicHeardAtRef = useRef(0);
  const micEverHeardRef = useRef(false);
  const micStartedAtRef = useRef(0);
  const agentSpeakingRef = useRef(false);
  const ignoreAudioRef = useRef(false);
  const activeTurnRef = useRef(0);
  const humanTakeoverRef = useRef(false);
  const campaignContextRef = useRef<{ id: string; memberId: string } | null>(null);
  const callbackIdRef = useRef<string | null>(null);
  const queueAutoRef = useRef(false);
  const startingRef = useRef(false);
  const advancingRef = useRef(false);
  const callStartedAtRef = useRef<number | null>(null);
  const audioQueueRef = useRef<string[]>([]);
  const audioPlayingRef = useRef(false);
  const currentAudioRef = useRef<HTMLAudioElement | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const pcmSourcesRef = useRef<AudioBufferSourceNode[]>([]);
  const nextPcmTimeRef = useRef(0);
  const audioEpochRef = useRef(0);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);
  const refreshInFlightRef = useRef<Promise<string | null> | null>(null);

  const refreshAccess = useCallback(async (): Promise<string | null> => {
    const latestRefresh = localStorage.getItem("marico_refresh") ?? refreshToken;
    if (!latestRefresh) return null;
    if (refreshInFlightRef.current) return refreshInFlightRef.current;
    const task = (async () => {
      const response = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: latestRefresh }),
      });
      if (!response.ok) return null;
      const data = (await response.json()) as TokenResponse;
      setToken(data.access_token);
      setRefreshToken(data.refresh_token);
      localStorage.setItem("marico_access", data.access_token);
      localStorage.setItem("marico_refresh", data.refresh_token);
      return data.access_token;
    })();
    refreshInFlightRef.current = task;
    try {
      return await task;
    } finally {
      refreshInFlightRef.current = null;
    }
  }, [refreshToken]);

  const apiFetch = useCallback(
    async <T,>(path: string, init?: RequestInit, overrideToken?: string | null): Promise<T> => {
      const activeToken = overrideToken ?? token;
      const headers = new Headers(init?.headers);
      if (activeToken) headers.set("Authorization", `Bearer ${activeToken}`);
      if (init?.body) headers.set("Content-Type", "application/json");
      let response = await fetch(`${API_BASE}/api/v1${path}`, { ...init, headers });
      if (response.status === 401 && refreshToken) {
        const fresh = await refreshAccess();
        if (fresh) {
          headers.set("Authorization", `Bearer ${fresh}`);
          response = await fetch(`${API_BASE}/api/v1${path}`, { ...init, headers });
        }
      }
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as { error?: { message?: string } } | null;
        throw new Error(body?.error?.message ?? `Request failed (${response.status})`);
      }
      return (await response.json()) as T;
    },
    [refreshAccess, refreshToken, token],
  );

  const loadRetailers = useCallback(
    async (access: string) => {
      const [list, stats] = await Promise.all([
        apiFetch<{ items: Retailer[] }>("/sales/retailers?limit=300", undefined, access),
        apiFetch<Dashboard>("/sales/dashboard", undefined, access),
      ]);
      setRetailers(list.items);
      setDashboard(stats);
      const params =
        typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;
      const requestedCode = params?.get("retailer") ?? null;
      const campaignId = params?.get("campaign") ?? null;
      const campaignMemberId = params?.get("member") ?? null;
      const requestedCallback = params?.get("callback") ?? null;
      if (requestedCallback) {
        setCallbackId(requestedCallback);
        callbackIdRef.current = requestedCallback;
      }
      if (campaignId && campaignMemberId) {
        try {
          const campaignDetail = await apiFetch<{
            members: { id: string; status: string }[];
          }>(`/sales/campaigns/${campaignId}`, undefined, access);
          const member = campaignDetail.members.find(
            (item) => item.id === campaignMemberId,
          );
          if (!member || member.status !== "queued") {
            if (typeof window !== "undefined") {
              window.history.replaceState(
                null,
                "",
                `/?retailer=${encodeURIComponent(requestedCode ?? "")}`,
              );
            }
          } else {
            const campaign = { id: campaignId, memberId: campaignMemberId };
            setCampaignContext(campaign);
            campaignContextRef.current = campaign;
          }
        } catch {
          // A stale campaign URL must not block a normal retailer call.
        }
      }
      const requested = requestedCode
        ? list.items.find(
            (item) => item.code.toLowerCase() === requestedCode.trim().toLowerCase(),
          )
        : undefined;
      const preferred = requested ?? list.items.find((item) => !item.suppressed) ?? list.items[0];
      if (preferred) {
        setSelectedId(preferred.id);
        const detail = await apiFetch<RetailerContext>(`/sales/retailers/${preferred.id}/context`, undefined, access);
        setContext(detail);
      }
    },
    [apiFetch],
  );

  useEffect(() => {
    let cancelled = false;
    async function bootstrap() {
      const storedAccess = localStorage.getItem("marico_access");
      const storedRefresh = localStorage.getItem("marico_refresh");
      if (!storedAccess) {
        setBooting(false);
        return;
      }
      setToken(storedAccess);
      setRefreshToken(storedRefresh);
      try {
        await loadRetailers(storedAccess);
      } catch {
        localStorage.removeItem("marico_access");
        localStorage.removeItem("marico_refresh");
        if (!cancelled) {
          setToken(null);
          setRefreshToken(null);
        }
      } finally {
        if (!cancelled) setBooting(false);
      }
    }
    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, [loadRetailers]);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [transcript]);

  useEffect(() => {
    if (callState !== "active") {
      return;
    }
    const startedAt = callStartedAtRef.current ?? Date.now();
    callStartedAtRef.current = startedAt;
    const timer = window.setInterval(() => {
      setCallSeconds(Math.floor((Date.now() - startedAt) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [callState]);

  useEffect(() => {
    if (!micOn) return;
    const timer = window.setInterval(() => {
      const heard = Date.now() - lastMicHeardAtRef.current < 1400;
      setMicHeard(heard);
      setMicNoSignal(!micEverHeardRef.current && Date.now() - micStartedAtRef.current > 4000);
    }, 350);
    return () => window.clearInterval(timer);
  }, [micOn]);

  useEffect(
    () => () => {
      micRef.current?.stop();
      wsRef.current?.close();
      currentAudioRef.current?.pause();
    },
    [],
  );

  async function handleLogin(event: React.FormEvent) {
    event.preventDefault();
    setLoginError(null);
    try {
      const response = await fetch(`${API_BASE}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) throw new Error("Invalid email or password");
      const data = (await response.json()) as TokenResponse;
      localStorage.setItem("marico_access", data.access_token);
      localStorage.setItem("marico_refresh", data.refresh_token);
      setToken(data.access_token);
      setRefreshToken(data.refresh_token);
      await loadRetailers(data.access_token);
    } catch (caught) {
      setLoginError(caught instanceof Error ? caught.message : "Login failed");
    } finally {
      setBooting(false);
    }
  }

  async function selectRetailer(retailer: Retailer) {
    if (callState === "active" || callState === "connecting") return;
    setSelectedId(retailer.id);
    setError(null);
    campaignContextRef.current = null;
    setCampaignContext(null);
    callbackIdRef.current = null;
    setCallbackId(null);
    queueAutoRef.current = false;
    setQueueMessage(null);
    if (typeof window !== "undefined") {
      window.history.replaceState(null, "", `/?retailer=${encodeURIComponent(retailer.code)}`);
    }
    try {
      const detail = await apiFetch<RetailerContext>(`/sales/retailers/${retailer.id}/context`);
      setContext(detail);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load retailer");
    }
  }

  function resetAudioQueue(stopLateAudio = true) {
    activeTurnRef.current = -1;
    audioEpochRef.current += 1;
    currentAudioRef.current?.pause();
    currentAudioRef.current = null;
    audioQueueRef.current.forEach((url) => URL.revokeObjectURL(url));
    audioQueueRef.current = [];
    audioPlayingRef.current = false;
    pcmSourcesRef.current.forEach((source) => {
      try {
        source.stop();
      } catch {
        // already stopped
      }
    });
    pcmSourcesRef.current = [];
    nextPcmTimeRef.current = 0;
    if (audioContextRef.current) {
      void audioContextRef.current.close().catch(() => undefined);
      audioContextRef.current = null;
    }
    if (stopLateAudio) ignoreAudioRef.current = true;
  }

  function hasPendingAudio() {
    return (
      Boolean(currentAudioRef.current) ||
      audioQueueRef.current.length > 0 ||
      pcmSourcesRef.current.length > 0 ||
      audioPlayingRef.current
    );
  }

  async function ensureAudioContext(): Promise<AudioContext> {
    if (!audioContextRef.current) {
      audioContextRef.current = new AudioContext();
      nextPcmTimeRef.current = audioContextRef.current.currentTime;
    }
    if (audioContextRef.current.state === "suspended") {
      await audioContextRef.current.resume();
    }
    return audioContextRef.current;
  }

  async function enqueuePcm(base64: string, sampleRate: number, turnId: number) {
    if (ignoreAudioRef.current || turnId !== activeTurnRef.current) return;
    const context = await ensureAudioContext();
    if (ignoreAudioRef.current || turnId !== activeTurnRef.current) return;
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let index = 0; index < binary.length; index += 1) {
      bytes[index] = binary.charCodeAt(index);
    }
    if (bytes.byteLength < 2) return;
    const sampleCount = Math.floor(bytes.byteLength / 2);
    const samples = new Int16Array(bytes.buffer, bytes.byteOffset, sampleCount);
    const buffer = context.createBuffer(1, sampleCount, sampleRate);
    const channel = buffer.getChannelData(0);
    for (let index = 0; index < sampleCount; index += 1) {
      channel[index] = samples[index] / 32768;
    }
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(context.destination);
    const startAt = Math.max(context.currentTime + 0.02, nextPcmTimeRef.current);
    source.start(startAt);
    nextPcmTimeRef.current = startAt + buffer.duration;
    pcmSourcesRef.current.push(source);
    source.onended = () => {
      pcmSourcesRef.current = pcmSourcesRef.current.filter((item) => item !== source);
    };
  }

  function playNextAudio() {
    if (audioPlayingRef.current) return;
    const next = audioQueueRef.current.shift();
    if (!next) return;
    audioPlayingRef.current = true;
    const epoch = audioEpochRef.current;
    const audio = new Audio(next);
    currentAudioRef.current = audio;
    const finish = () => {
      if (currentAudioRef.current !== audio) {
        URL.revokeObjectURL(next);
        return;
      }
      URL.revokeObjectURL(next);
      audioPlayingRef.current = false;
      currentAudioRef.current = null;
      playNextAudio();
    };
    audio.onended = finish;
    audio.onerror = finish;
    void audio
      .play()
      .then(() => {
        // A barge-in can land while play() is resolving. Without this check,
        // the element becomes untracked and keeps speaking the old answer.
        if (epoch !== audioEpochRef.current || currentAudioRef.current !== audio) {
          audio.pause();
          audio.currentTime = 0;
          URL.revokeObjectURL(next);
        }
      })
      .catch(() => {
        if (currentAudioRef.current === audio) {
          audioPlayingRef.current = false;
          currentAudioRef.current = null;
        }
      });
  }

  function enqueueAudio(base64: string, turnId: number) {
    if (ignoreAudioRef.current || turnId !== activeTurnRef.current) return;
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
    const url = URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
    audioQueueRef.current.push(url);
    playNextAudio();
  }

  async function advanceCampaign() {
    const campaign = campaignContextRef.current;
    if (!campaign || !queueAutoRef.current || advancingRef.current) return;
    advancingRef.current = true;
    setQueueMessage("Queue: moving to the next retailer…");
    try {
      const next = await apiFetch<{
        member: { id: string; retailer_id: string; retailer_code: string } | null;
      }>(`/sales/campaigns/${campaign.id}/next`);
      if (!next.member) {
        setQueueMessage("Queue complete. No callable retailer is left.");
        setCampaignContext(null);
        campaignContextRef.current = null;
        queueAutoRef.current = false;
        return;
      }
      const detail = await apiFetch<RetailerContext>(
        `/sales/retailers/${next.member.retailer_id}/context`,
      );
      if (wsRef.current) {
        try {
          wsRef.current.close();
        } catch {
          // already closed
        }
        wsRef.current = null;
      }
      const nextContext = { id: campaign.id, memberId: next.member.id };
      callbackIdRef.current = null;
      setCallbackId(null);
      setSelectedId(detail.retailer.id);
      setContext(detail);
      setCampaignContext(nextContext);
      campaignContextRef.current = nextContext;
      if (typeof window !== "undefined") {
        window.history.replaceState(
          null,
          "",
          `/?retailer=${encodeURIComponent(next.member.retailer_code)}&campaign=${campaign.id}&member=${next.member.id}`,
        );
      }
      setQueueMessage(`Queue: calling ${next.member.retailer_code}…`);
      await startCallFor(detail, nextContext);
    } catch (caught) {
      setQueueMessage(null);
      setError(caught instanceof Error ? caught.message : "Queue advance failed");
    } finally {
      advancingRef.current = false;
    }
  }

  function handleServerMessage(raw: string) {
    const message = JSON.parse(raw) as Record<string, unknown>;
    const type = String(message.type ?? "");
    if (type === "ready") {
      setWsReady(true);
      setCallState("active");
    } else if (type === "transcript") {
      const role = String(message.role ?? "assistant") as TranscriptEntry["role"];
      const text = String(message.text ?? "");
      setTranscript((previous) => [
        ...previous,
        { id: `${Date.now()}-${Math.random()}`, role, text, at: new Date().toISOString() },
      ]);
    } else if (type === "state") {
      const value = String(message.value ?? "idle");
      setAgentState(value);
      agentSpeakingRef.current = value === "speaking";
      if (value === "speaking") {
        activeTurnRef.current = Number(message.turn_id ?? 0);
        ignoreAudioRef.current = false;
      }
      if (value === "human") {
        setHumanTakeover(true);
        humanTakeoverRef.current = true;
      }
      if (value === "listening" && humanTakeoverRef.current) {
        setHumanTakeover(false);
        humanTakeoverRef.current = false;
      }
    } else if (type === "control") {
      if (String(message.action ?? "") === "stop_audio") {
        const stopTurn = Number(message.turn_id ?? -1);
        if (stopTurn < 0 || stopTurn === activeTurnRef.current) {
          resetAudioQueue();
        }
      }
    } else if (type === "audio") {
      enqueueAudio(String(message.data ?? ""), Number(message.turn_id ?? 0));
    } else if (type === "audio_pcm") {
      void enqueuePcm(
        String(message.data ?? ""),
        Number(message.sample_rate ?? 16000),
        Number(message.turn_id ?? 0),
      );
    } else if (type === "tool") {
      setToolEvents((previous) => [
        ...previous.slice(-7),
        {
          id: `${Date.now()}-${Math.random()}`,
          name: String(message.name ?? "tool"),
          ok: Boolean(message.ok),
          summary: String(message.summary ?? ""),
        },
      ]);
    } else if (type === "order") {
      setOrder(message.order as unknown as OrderSummary);
    } else if (type === "metrics") {
      setMetrics((previous) => [...previous, message.turn as TurnMetrics]);
    } else if (type === "language") {
      setTranscript((previous) => [
        ...previous,
        {
          id: crypto.randomUUID(),
          role: "system",
          text: `Language switched to ${String(message.label ?? message.value ?? "the retailer's choice")}.`,
          at: new Date().toISOString(),
        },
      ]);
    } else if (type === "error") {
      setError(String(message.message ?? "Voice error"));
    } else if (type === "ended") {
      setOutcome(String(message.outcome ?? "completed"));
      setCallState("ended");
      setWsReady(false);
      if (campaignContextRef.current && queueAutoRef.current) {
        setQueueMessage("Queue: call ended. Starting the next retailer…");
        void advanceCampaign();
      } else {
        stopMic();
        if (callbackIdRef.current) {
          callbackIdRef.current = null;
          setCallbackId(null);
          if (typeof window !== "undefined" && context) {
            window.history.replaceState(
              null,
              "",
              `/?retailer=${encodeURIComponent(context.retailer.code)}`,
            );
          }
        }
      }
    }
  }

  async function startCall() {
    if (!context) return;
    await startCallFor(context, campaignContext ?? undefined, callbackIdRef.current ?? undefined);
  }

  async function startCallFor(
    target: RetailerContext,
    campaign?: { id: string; memberId: string },
    callback?: string,
  ) {
    if (startingRef.current) return;
    if (
      wsRef.current &&
      (wsRef.current.readyState === WebSocket.OPEN ||
        wsRef.current.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }
    startingRef.current = true;
    setError(null);
    setOrder(null);
    setTranscript([]);
    setToolEvents([]);
    setMetrics([]);
    setOutcome(null);
    setHumanTakeover(false);
    humanTakeoverRef.current = false;
    ignoreAudioRef.current = false;
    callStartedAtRef.current = Date.now();
    setCallSeconds(0);
    setCallState("connecting");
    queueAutoRef.current = Boolean(campaign);
    if (campaign) {
      campaignContextRef.current = campaign;
      setCampaignContext(campaign);
    }
    try {
      const response = await apiFetch<VoiceSessionResponse>("/voice/sessions", {
        method: "POST",
        body: JSON.stringify({
          retailer_id: target.retailer.id,
          ...(campaign
            ? { campaign_id: campaign.id, campaign_member_id: campaign.memberId }
            : {}),
          ...(callback ? { callback_id: callback } : {}),
        }),
      });
      setSession(response);
      const realtime = await apiFetch<{ ticket: string }>(
        `/voice/sessions/${response.session_id}/ticket`,
        { method: "POST" },
      );
      const socketBase = websocketBaseUrl();
      const socket = new WebSocket(
        `${socketBase}/api/v1/voice/sessions/${response.session_id}/stream?ticket=${encodeURIComponent(realtime.ticket)}`,
      );
      wsRef.current = socket;
      socket.onmessage = (event) => {
        if (wsRef.current === socket) handleServerMessage(String(event.data));
      };
      socket.onerror = () => setError("Voice socket error");
      socket.onclose = () => {
        if (wsRef.current !== socket) return;
        setWsReady(false);
        if (campaignContextRef.current && queueAutoRef.current) {
          void advanceCampaign();
          return;
        }
        setCallState((previous) => (previous === "ended" ? previous : "ended"));
        stopMic();
        if (callbackIdRef.current) {
          callbackIdRef.current = null;
          setCallbackId(null);
          if (typeof window !== "undefined" && context) {
            window.history.replaceState(
              null,
              "",
              `/?retailer=${encodeURIComponent(context.retailer.code)}`,
            );
          }
        }
      };
      socket.onopen = () => {
        setAgentState("thinking");
      };
    } catch (caught) {
      setCallState("idle");
      setError(caught instanceof Error ? caught.message : "Could not start call");
    } finally {
      startingRef.current = false;
    }
  }

  function stopQueue() {
    queueAutoRef.current = false;
    setCampaignContext(null);
    campaignContextRef.current = null;
    callbackIdRef.current = null;
    setCallbackId(null);
    setQueueMessage("Queue stopped. Current call is unaffected.");
    if (typeof window !== "undefined" && context) {
      window.history.replaceState(
        null,
        "",
        `/?retailer=${encodeURIComponent(context.retailer.code)}`,
      );
    }
  }

  function stopMic() {
    micRef.current?.stop();
    micRef.current = null;
    setMicOn(false);
    setMicLevel(0);
    setMicHeard(false);
    setMicNoSignal(false);
  }

  async function toggleMic() {
    if (micOn) {
      stopMic();
      return;
    }
    try {
      const capture = new MicCapture();
      lastMicLevelUiRef.current = 0;
      lastMicHeardAtRef.current = 0;
      micEverHeardRef.current = false;
      micStartedAtRef.current = Date.now();
      setMicLevel(0);
      setMicHeard(false);
      setMicNoSignal(false);
      await capture.start(
        (chunk) => {
          if (wsRef.current?.readyState === WebSocket.OPEN) wsRef.current.send(chunk);
        },
        () => {
          resetAudioQueue();
          if (wsRef.current?.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({ type: "barge_in" }));
          }
        },
        () => agentSpeakingRef.current || hasPendingAudio(),
        (rms) => {
          const now = performance.now();
          if (rms >= VAD_VOICE_HINT) {
            lastMicHeardAtRef.current = Date.now();
            micEverHeardRef.current = true;
          }
          if (now - lastMicLevelUiRef.current >= 120) {
            lastMicLevelUiRef.current = now;
            setMicLevel(rms);
          }
        },
        () => {
          stopMic();
          setError("Microphone disconnected. Re-enable the mic to continue.");
        },
      );
      micRef.current = capture;
      setMicOn(true);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Microphone permission denied");
    }
  }

  function sendText(text: string) {
    const trimmed = text.trim();
    if (!trimmed || wsRef.current?.readyState !== WebSocket.OPEN) return;
    if (agentSpeakingRef.current || hasPendingAudio()) {
      // Stop the old reply locally before the round trip; the server also
      // cancels TTS, but queued WAV/PCM must not keep playing.
      resetAudioQueue();
      wsRef.current.send(JSON.stringify({ type: "barge_in" }));
    }
    setTranscript((previous) => [
      ...previous,
      { id: `${Date.now()}-user`, role: "user", text: trimmed, at: new Date().toISOString() },
    ]);
    wsRef.current.send(JSON.stringify({ type: "text", text: trimmed }));
    setTyped("");
  }

  function endCall() {
    queueAutoRef.current = false;
    campaignContextRef.current = null;
    setCampaignContext(null);
    callbackIdRef.current = null;
    setCallbackId(null);
    setQueueMessage(null);
    if (typeof window !== "undefined" && context) {
      window.history.replaceState(
        null,
        "",
        `/?retailer=${encodeURIComponent(context.retailer.code)}`,
      );
    }
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "end" }));
    }
    stopMic();
    setHumanTakeover(false);
    humanTakeoverRef.current = false;
    resetAudioQueue();
    setTimeout(() => {
      wsRef.current?.close();
      setCallState("ended");
    }, 600);
  }

  function toggleTakeover() {
    const next = !humanTakeoverRef.current;
    humanTakeoverRef.current = next;
    setHumanTakeover(next);
    if (next) {
      resetAudioQueue();
      stopMic();
    }
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "takeover", active: next }));
    }
  }

  function interruptAgent() {
    resetAudioQueue();
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "barge_in" }));
    }
  }

  const filteredRetailers = useMemo(() => {
    const needle = search.trim().toLowerCase();
    if (!needle) return retailers;
    return retailers.filter((retailer) =>
      [retailer.code, retailer.name, retailer.city, retailer.state].some((value) =>
        value.toLowerCase().includes(needle),
      ),
    );
  }, [retailers, search]);

  const latestMetrics = metrics[metrics.length - 1] ?? null;
  const latencyValues = metrics.map((item) => item.speech_end_to_first_audio_ms).sort((a, b) => a - b);
  const p50 = latencyValues.length ? latencyValues[Math.floor(latencyValues.length / 2)] : null;
  const chips = context
    ? [
        `Haan, main ${context.retailer.name} se bol raha hoon. Do minute hai.`,
        ...scenarioChips.slice(1),
      ]
    : scenarioChips;

  if (booting) {
    return <main className="mono-dashboard flex min-h-screen items-center justify-center text-sm text-slate-400">Loading MARICO Sales OS…</main>;
  }

  if (!token) {
    return (
      <main className="mono-dashboard flex min-h-screen items-center justify-center px-4">
        <form onSubmit={handleLogin} className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/70 p-6 shadow-2xl">
          <p className="text-xs font-semibold uppercase tracking-[0.24em] text-cyan-400">MARICO · Intelligent Sales OS</p>
          <h1 className="mt-2 text-2xl font-semibold text-slate-50">Live voice sales console</h1>
          <p className="mt-2 text-sm text-slate-400">
            Browser-based real-time voice. Not a PSTN telephone call. Telephony and recording remain disabled.
          </p>
          <label className="mt-5 block text-xs font-medium uppercase tracking-wide text-slate-500">
            Email
            <input
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
            />
          </label>
          <label className="mt-3 block text-xs font-medium uppercase tracking-wide text-slate-500">
            Password
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
            />
          </label>
          {loginError ? <p className="mt-3 text-sm text-rose-400">{loginError}</p> : null}
          <button type="submit" className="mt-5 w-full rounded-lg bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400">
            Sign in to the demo
          </button>
          <p className="mt-3 text-center text-[11px] text-slate-500">Demo credentials are pre-filled for local evaluation only.</p>
        </form>
      </main>
    );
  }

  return (
    <main className="mono-dashboard mx-auto flex min-h-screen w-full max-w-[1600px] flex-col px-4 py-5 sm:px-6">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-[0.24em] text-cyan-400">MARICO · Intelligent Sales OS</p>
          <h1 className="mt-1 text-xl font-semibold tracking-tight text-slate-50">General Trade live voice console</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/admin?tab=queue"
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:border-cyan-500/60 hover:text-cyan-200"
          >
            Operations dashboard →
          </Link>
          <Badge tone={session ? "ok" : "neutral"}>Sarvam voice {session ? "live" : "ready"}</Badge>
          <Badge tone="warn">PSTN off</Badge>
          <Badge tone="warn">GST unresolved</Badge>
          <Badge tone="neutral">Synthetic data</Badge>
        </div>
      </header>

      {dashboard ? (
        <section className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-5">
          {[
            ["Retailers", dashboard.retailers.toString()],
            ["DNC suppressed", dashboard.suppressed_retailers.toString()],
            ["Orders", dashboard.orders.toString()],
            ["Confirmed", dashboard.confirmed_orders.toString()],
            ["Confirmed value", formatCurrency(dashboard.confirmed_value_inr)],
          ].map(([label, value]) => (
            <div key={label} className="rounded-xl border border-slate-800 bg-slate-900/50 px-4 py-3">
              <p className="text-[10px] uppercase tracking-wider text-slate-500">{label}</p>
              <p className="mt-1 text-lg font-semibold text-slate-100">{value}</p>
            </div>
          ))}
        </section>
      ) : null}

      {error ? <div className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-sm text-rose-200">{error}</div> : null}

      {campaignContext || queueMessage || callbackId ? (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2 text-xs text-amber-100">
          <span>
            {queueMessage ??
              (callbackId
                ? "Callback call. When this call ends, the callback is marked completed."
                : "Queue mode is active. When this call ends, the next retailer starts automatically.")}
          </span>
          {campaignContext ? (
            <button
              onClick={stopQueue}
              className="rounded-md border border-amber-500/40 px-2.5 py-1 text-[11px] font-semibold text-amber-100 hover:bg-amber-500/10"
            >
              Stop queue
            </button>
          ) : null}
        </div>
      ) : null}

      <div className="mt-4 grid flex-1 gap-4 xl:grid-cols-[290px_minmax(0,1fr)_370px]">
        <aside className="rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">Retailers</h2>
            <span className="text-[10px] text-slate-500">{retailers.length}</span>
          </div>
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search code, name, city"
            className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 outline-none focus:border-cyan-500"
          />
          <div className="mt-2 max-h-[calc(100vh-320px)] space-y-1 overflow-y-auto pr-1">
            {filteredRetailers.map((retailer) => {
              const active = retailer.id === selectedId;
              return (
                <button
                  key={retailer.id}
                  onClick={() => void selectRetailer(retailer)}
                  className={`w-full rounded-lg border px-2.5 py-2 text-left transition ${
                    active
                      ? "border-cyan-500/50 bg-cyan-500/10"
                      : "border-transparent hover:border-slate-700 hover:bg-slate-800/50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-200">{retailer.code}</span>
                    {retailer.suppressed ? <Badge tone="bad">DNC</Badge> : null}
                  </div>
                  <p className="truncate text-xs text-slate-300">{retailer.name}</p>
                  <p className="truncate text-[10px] text-slate-500">
                    {retailer.city} · {retailer.language_code}
                  </p>
                </button>
              );
            })}
          </div>
        </aside>

        <section className="flex min-h-[560px] flex-col rounded-2xl border border-slate-800 bg-slate-900/40">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
            <div className="flex items-center gap-2">
              <span className={`h-2 w-2 rounded-full ${callState === "active" ? "bg-emerald-400" : callState === "connecting" ? "bg-amber-400" : "bg-slate-600"}`} />
              <span className="text-xs font-medium uppercase tracking-wide text-slate-300">
                {callState === "active" ? "Live browser voice session" : callState === "connecting" ? "Connecting" : callState === "ended" ? "Call ended" : "Ready"}
              </span>
              {outcome ? <Badge tone="neutral">{outcome}</Badge> : null}
              {callState === "active" ? (
                <span className="font-mono text-[11px] text-slate-400">
                  {String(Math.floor(callSeconds / 60)).padStart(2, "0")}:
                  {String(callSeconds % 60).padStart(2, "0")}
                </span>
              ) : null}
              {humanTakeover ? <Badge tone="warn">Human takeover</Badge> : null}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => void startCall()}
                disabled={!context || context.suppression.is_suppressed || callState === "active" || callState === "connecting"}
                className="rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 disabled:cursor-not-allowed disabled:bg-slate-700 disabled:text-slate-400"
              >
                Start voice call
              </button>
              <button
                onClick={() => void toggleMic()}
                disabled={callState !== "active" || humanTakeover}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium disabled:cursor-not-allowed disabled:opacity-40 ${
                  micOn ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-200" : "border-slate-700 text-slate-300"
                }`}
              >
                {micOn ? "Mic on" : "Enable mic"}
              </button>
              {micOn ? (
                <span className="flex items-center gap-1.5 text-[10px] text-slate-400">
                  <span className="relative h-1.5 w-16 overflow-hidden rounded-full bg-slate-800">
                    <span
                      className={`absolute inset-y-0 left-0 rounded-full ${micHeard ? "bg-emerald-400" : "bg-cyan-500"}`}
                      style={{ width: `${Math.min(100, Math.round(micLevel * 800))}%` }}
                    />
                  </span>
                  <span className={micNoSignal ? "text-amber-300" : micHeard ? "text-emerald-300" : ""}>
                    {micHeard ? "Voice detected" : micNoSignal ? "No voice yet - check input device" : "Listening..."}
                  </span>
                </span>
              ) : null}
              <button
                onClick={toggleTakeover}
                disabled={callState !== "active"}
                className={`rounded-lg border px-3 py-1.5 text-xs font-medium disabled:opacity-40 ${
                  humanTakeover
                    ? "border-amber-500/50 bg-amber-500/10 text-amber-200"
                    : "border-slate-700 text-slate-300"
                }`}
              >
                {humanTakeover ? "Resume agent" : "Take over"}
              </button>
              <button
                onClick={interruptAgent}
                disabled={callState !== "active" || humanTakeover}
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 disabled:opacity-40"
              >
                Interrupt
              </button>
              <button
                onClick={endCall}
                disabled={callState !== "active"}
                className="rounded-lg border border-rose-500/40 px-3 py-1.5 text-xs font-medium text-rose-300 disabled:opacity-40"
              >
                End
              </button>
            </div>
          </div>

          {context?.suppression.is_suppressed ? (
            <div className="mx-4 mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              This retailer is on the do-not-call list ({context.suppression.reason ?? "suppressed"}). Outbound calling is blocked by policy. Removal requires an authorised, audited process.
            </div>
          ) : null}

          {humanTakeover ? (
            <div className="mx-4 mt-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
              Human takeover is active. The agent is paused and will not speak or process retailer turns.
              Press <span className="font-semibold">Resume agent</span> to hand the conversation back.
            </div>
          ) : null}

          <div className="flex flex-1 flex-col gap-3 p-4">
            <div className="flex-1 space-y-2 overflow-y-auto rounded-xl border border-slate-800 bg-slate-950/50 p-3">
              {transcript.length === 0 ? (
                <div className="flex h-full min-h-[180px] flex-col items-center justify-center text-center">
                  <p className="text-sm text-slate-400">Select a retailer and start a live voice session.</p>
                  <p className="mt-1 max-w-md text-[11px] text-slate-600">
                    The agent speaks through Sarvam Bulbul, listens through Saaras, and calls verified backend tools for stock, price and order state.
                  </p>
                </div>
              ) : (
                transcript.map((entry) => (
                  <div key={entry.id} className={`flex ${entry.role === "user" ? "justify-end" : "justify-start"}`}>
                    <div
                      className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm leading-6 ${
                        entry.role === "user"
                          ? "bg-cyan-500/15 text-cyan-100"
                          : entry.role === "system"
                            ? "border border-amber-500/30 bg-amber-500/10 text-amber-100"
                            : "bg-slate-800/80 text-slate-100"
                      }`}
                    >
                      <span className="mb-0.5 block text-[9px] uppercase tracking-wider text-slate-500">
                        {entry.role === "user" ? "Retailer" : entry.role === "assistant" ? "Riya · Marico" : "System"}
                      </span>
                      {entry.text}
                    </div>
                  </div>
                ))
              )}
              <div ref={transcriptEndRef} />
            </div>

            <div className="flex items-center gap-2">
              <input
                value={typed}
                onChange={(event) => setTyped(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") sendText(typed);
                }}
                placeholder={wsReady ? "Type a retailer line (same agent pipeline)" : "Start the call to type or speak"}
                disabled={!wsReady}
                className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500 disabled:opacity-40"
              />
              <button
                onClick={() => sendText(typed)}
                disabled={!wsReady || !typed.trim()}
                className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 disabled:opacity-40"
              >
                Send
              </button>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {chips.map((chip) => (
                <button
                  key={chip}
                  onClick={() => sendText(chip)}
                  disabled={!wsReady}
                  className="rounded-full border border-slate-700 bg-slate-950/60 px-2.5 py-1 text-[10px] text-slate-400 hover:border-cyan-500/40 hover:text-cyan-200 disabled:opacity-40"
                >
                  {chip.length > 42 ? `${chip.slice(0, 42)}…` : chip}
                </button>
              ))}
            </div>

            <div className="grid gap-2 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-800 bg-slate-950/40 px-3 py-2">
                <p className="text-[9px] uppercase tracking-wider text-slate-500">Agent state</p>
                <p className="mt-0.5 text-xs font-medium text-slate-200">{agentState}</p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950/40 px-3 py-2">
                <p className="text-[9px] uppercase tracking-wider text-slate-500">Last turn latency</p>
                <p className="mt-0.5 text-xs font-medium text-slate-200">
                  {latestMetrics ? `${latestMetrics.speech_end_to_first_audio_ms} ms to first audio` : "—"}
                </p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950/40 px-3 py-2">
                <p className="text-[9px] uppercase tracking-wider text-slate-500">Session p50</p>
                <p className="mt-0.5 text-xs font-medium text-slate-200">{p50 ? `${p50} ms` : "—"}</p>
              </div>
            </div>

            {latestMetrics ? (
              <div className="flex flex-wrap gap-3 text-[10px] text-slate-500">
                <span>STT {latestMetrics.stt_ms} ms</span>
                <span>LLM {latestMetrics.llm_ms} ms</span>
                <span>TTS first chunk {latestMetrics.tts_first_chunk_ms} ms</span>
                <span>Language {latestMetrics.language_code ?? context?.retailer.language_code}</span>
              </div>
            ) : null}
          </div>
        </section>

        <aside className="space-y-3">
          {context ? (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-[10px] uppercase tracking-wider text-slate-500">Retailer</p>
                  <h2 className="text-base font-semibold text-slate-100">{context.retailer.name}</h2>
                  <p className="text-xs text-slate-400">
                    {context.retailer.code} · {context.retailer.city}, {context.retailer.state}
                  </p>
                </div>
                {context.suppression.is_suppressed ? <Badge tone="bad">DNC</Badge> : <Badge tone="ok">Callable</Badge>}
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                <div className="rounded-lg bg-slate-950/40 px-2.5 py-2">
                  <p className="text-[9px] uppercase tracking-wider text-slate-500">Language</p>
                  <p className="text-slate-200">{context.retailer.language_label} · {context.retailer.language_code}</p>
                </div>
                <div className="rounded-lg bg-slate-950/40 px-2.5 py-2">
                  <p className="text-[9px] uppercase tracking-wider text-slate-500">Segment</p>
                  <p className="text-slate-200">{context.retailer.segment}</p>
                </div>
                <div className="rounded-lg bg-slate-950/40 px-2.5 py-2">
                  <p className="text-[9px] uppercase tracking-wider text-slate-500">Distributor</p>
                  <p className="text-slate-200">{context.distributor.code ?? "—"}</p>
                  {context.distributor.name_status === "pending_authoritative_source" ? (
                    <p className="mt-0.5 text-[9px] text-amber-400">Name pending authoritative source</p>
                  ) : null}
                </div>
                <div className="rounded-lg bg-slate-950/40 px-2.5 py-2">
                  <p className="text-[9px] uppercase tracking-wider text-slate-500">Window</p>
                  <p className="text-slate-200">{context.preference?.calling_window ?? "—"}</p>
                </div>
              </div>
              {context.inventory_snapshot ? (
                <div className="mt-3 rounded-lg border border-amber-500/20 bg-amber-500/5 px-2.5 py-2 text-[10px] text-amber-200">
                  Inventory snapshot {context.inventory_snapshot.snapshot_date} · {context.inventory_snapshot.age_days} days old · not live availability.
                </div>
              ) : null}
              <div className="mt-2 rounded-lg border border-slate-800 bg-slate-950/30 px-2.5 py-2 text-[10px] leading-5 text-slate-500">
                Voice languages: Hindi, English, Telugu, Tamil, Gujarati, Marathi, Kannada,
                Malayalam, Bengali, Punjabi, Odia. Ask Riya to switch at any time.
              </div>
              <details className="mt-3 rounded-lg border border-slate-800 bg-slate-950/30 px-2.5 py-2">
                <summary className="cursor-pointer text-[10px] uppercase tracking-wider text-slate-500">Purchase history ({context.purchase_history.length})</summary>
                <div className="mt-2 max-h-44 space-y-1 overflow-y-auto">
                  {context.purchase_history.map((row) => (
                    <div key={row.transaction_code} className="flex items-center justify-between gap-2 text-[10px] text-slate-400">
                      <span className="truncate">{row.product} {row.pack_size}</span>
                      <span className="shrink-0 text-slate-300">{row.last_order_packs} packs · {row.order_date}</span>
                    </div>
                  ))}
                </div>
              </details>
              <details className="mt-2 rounded-lg border border-slate-800 bg-slate-950/30 px-2.5 py-2">
                <summary className="cursor-pointer text-[10px] uppercase tracking-wider text-slate-500">Distributor stock ({context.inventory.length})</summary>
                <div className="mt-2 max-h-44 space-y-1 overflow-y-auto">
                  {context.inventory.map((row) => (
                    <div key={row.sku_code} className="flex items-center justify-between gap-2 text-[10px] text-slate-400">
                      <span className="truncate">{row.product} {row.pack_size}</span>
                      <span className="shrink-0 text-slate-300">{row.available_packs} · {row.stock_status}</span>
                    </div>
                  ))}
                </div>
              </details>
              {context.recommended.length > 0 ? (
                <div className="mt-2 rounded-lg border border-cyan-500/20 bg-cyan-500/5 px-2.5 py-2">
                  <p className="text-[10px] uppercase tracking-wider text-cyan-300">Recommended next</p>
                  <div className="mt-1.5 space-y-1.5">
                    {context.recommended.slice(0, 3).map((row) => {
                      const stock = context.inventory.find((item) => item.sku_code === row.sku_code);
                      return (
                        <div key={row.sku_code} className="flex items-center justify-between gap-2 text-[10px]">
                          <span className="truncate text-slate-200">{row.product} {row.pack_size}</span>
                          <span className="shrink-0 text-slate-400">
                            {stock ? `${stock.available_packs} in stock` : "stock unknown"} · {formatCurrency(row.billing_price_inr)}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : null}
              <p className="mt-2 text-[9px] leading-4 text-slate-500">
                Pref brands: {context.preference?.preferred_brands ?? "—"} · every {context.preference?.purchase_frequency_days ?? "—"} days · typical order {context.preference ? formatCurrency(context.preference.typical_order_value_inr) : "—"}
              </p>
            </div>
          ) : null}

          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">Order</h2>
              {order ? (
                <Badge tone={order.status === "confirmed" ? "ok" : "warn"}>{order.status}</Badge>
              ) : (
                <Badge tone="neutral">No draft</Badge>
              )}
            </div>
            {order ? (
              <>
                <p className="mt-2 font-mono text-xs text-slate-300">{order.order_number}</p>
                <div className="mt-3 space-y-2">
                  {order.items.map((item) => (
                    <div key={item.pack_id} className="rounded-lg border border-slate-800 bg-slate-950/40 px-2.5 py-2">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-xs font-medium text-slate-200">{item.product} {item.pack_size}</p>
                          <p className="text-[10px] text-slate-500">{item.sku_code} · {item.brand} · {item.selling_unit}</p>
                        </div>
                        <p className="shrink-0 text-xs font-semibold text-slate-100">×{item.quantity_packs}</p>
                      </div>
                      <div className="mt-1 flex items-center justify-between text-[10px] text-slate-400">
                        <span>{formatCurrency(item.unit_price_inr)} per pack</span>
                        <span>{formatCurrency(item.line_total_inr)}</span>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="mt-3 space-y-1.5 border-t border-slate-800 pt-3 text-xs">
                  <div className="flex items-center justify-between text-slate-400">
                    <span>{order.total_packs} packs · {order.item_count} lines</span>
                    <span>Subtotal</span>
                  </div>
                  <div className="flex items-center justify-between text-slate-100">
                    <span className="text-[10px] text-slate-500">GST not applied</span>
                    <span className="text-base font-semibold">{formatCurrency(order.subtotal_inr)}</span>
                  </div>
                  <p className="text-[10px] leading-4 text-amber-300">Tax policy unresolved. No tax was invented or added.</p>
                  {order.confirmation_text ? (
                    <p className="mt-2 rounded-lg bg-emerald-500/10 px-2.5 py-2 text-[10px] text-emerald-200">
                      Confirmed: “{order.confirmation_text}”
                    </p>
                  ) : null}
                </div>
              </>
            ) : (
              <p className="mt-2 text-xs leading-5 text-slate-500">
                The agent creates a draft order through backend tools. Items, pack counts and prices appear here only after a verified tool result.
              </p>
            )}
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">Tool activity</h2>
            {toolEvents.length === 0 ? (
              <p className="mt-2 text-xs text-slate-500">No tool calls yet.</p>
            ) : (
              <div className="mt-2 space-y-1.5">
                {toolEvents.map((event) => (
                  <div key={event.id} className="flex items-center justify-between gap-2 rounded-lg bg-slate-950/40 px-2.5 py-1.5 text-[10px]">
                    <span className="font-mono text-slate-300">{event.name}</span>
                    <span className={event.ok ? "text-emerald-300" : "text-rose-300"}>{event.ok ? "ok" : "failed"}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>
      </div>
    </main>
  );
}

export default LiveConsole;
