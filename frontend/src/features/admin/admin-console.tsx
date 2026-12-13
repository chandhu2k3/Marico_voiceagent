"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const DEMO_EMAIL = "admin@marico-demo.com";
const DEMO_PASSWORD = "MaricoDemo!2026";

type Tab =
  | "queue"
  | "campaigns"
  | "telephony"
  | "retailers"
  | "inbound"
  | "callbacks"
  | "orders"
  | "playbooks"
  | "compliance"
  | "data-quality"
  | "audit";

const TAB_KEYS: Tab[] = [
  "queue",
  "campaigns",
  "telephony",
  "retailers",
  "inbound",
  "callbacks",
  "orders",
  "playbooks",
  "compliance",
  "data-quality",
  "audit",
];

function initialTab(): Tab {
  if (typeof window === "undefined") return "queue";
  const requested = new URLSearchParams(window.location.search).get("tab");
  return TAB_KEYS.includes(requested as Tab) ? (requested as Tab) : "queue";
}

interface TokenResponse {
  access_token: string;
  refresh_token: string;
}

interface Dashboard {
  retailers: number;
  suppressed_retailers: number;
  orders: number;
  confirmed_orders: number;
  confirmed_value_inr: number;
  inventory_snapshot: {
    snapshot_date: string;
    is_live: boolean;
    source_kind: string;
  } | null;
}

interface NotificationRow {
  id: string;
  event_type: string;
  title: string;
  body: string;
  severity: string;
  entity_type: string | null;
  entity_id: string | null;
  is_read: boolean;
  created_at: string;
}

interface CampaignCounts {
  total: number;
  queued: number;
  calling: number;
  called: number;
  skipped: number;
}

interface CampaignRow {
  id: string;
  name: string;
  status: string;
  channel: string;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  counts: CampaignCounts;
}

interface CampaignMember {
  id: string;
  retailer_id: string;
  retailer_code: string;
  retailer_name: string;
  city: string;
  state: string;
  language_code: string;
  language_label: string;
  position: number;
  status: string;
  outcome: string | null;
  call_session_id: string | null;
  called_at: string | null;
}

interface CampaignDetail extends CampaignRow {
  members: CampaignMember[];
}

interface TelephonyNumberRow {
  id: string;
  provider: string;
  phone_e164: string;
  label: string;
  agent_name: string;
  agent_id: string | null;
  language_code: string;
  status: string;
  inbound_enabled: boolean;
  provider_number_sid: string | null;
  notes: string | null;
  created_at: string;
}

interface AgentRow {
  id: string;
  code: string;
  name: string;
  language_codes: string;
  max_concurrent_calls: number;
  active_calls: number;
  status: string;
}

interface ReadinessCheck {
  name: string;
  ok: boolean;
  detail: string;
  required: boolean;
}

interface TelephonyReadiness {
  ready: boolean;
  provider: string;
  checks: ReadinessCheck[];
  warnings: string[];
  numbers: { total: number; active: number };
  agents: { total: number; active: number };
  paths: {
    voice_webhook: string;
    status_callback: string;
    media_stream: string;
  };
  runtime: {
    signature_validation: boolean;
    streaming_tts: boolean;
    stt_auto_language: boolean;
    max_concurrent_calls: number;
  };
}

interface TelephonyForm {
  provider: string;
  phone_e164: string;
  label: string;
  agent_name: string;
  agent_id: string;
  language_code: string;
  provider_number_sid: string;
}

interface OutboundForm {
  retailer_id: string;
  phone_e164: string;
  test_call: boolean;
  consent_confirmed: boolean;
  evidence: string;
}

const EMPTY_TELEPHONY: TelephonyForm = {
  provider: "twilio",
  phone_e164: "",
  label: "Inbound sales line",
  agent_name: "Riya",
  agent_id: "",
  language_code: "hi-IN",
  provider_number_sid: "",
};

const EMPTY_OUTBOUND: OutboundForm = {
  retailer_id: "",
  phone_e164: "",
  test_call: true,
  consent_confirmed: false,
  evidence: "",
};

interface AgentForm {
  code: string;
  name: string;
  language_codes: string;
  max_concurrent_calls: string;
}

const EMPTY_AGENT: AgentForm = {
  code: "",
  name: "",
  language_codes: "hi-IN,en-IN",
  max_concurrent_calls: "10",
};

interface RetailerRow {
  id: string;
  code: string;
  name: string;
  city: string;
  state: string;
  language_label: string;
  language_code: string;
  segment: string;
  verification_status: string;
  distributor_code: string | null;
  suppressed: boolean;
  suppression_reason?: string | null;
  suppression_source?: string | null;
}

interface RetailerRecord extends RetailerRow {
  outlet_type: string;
  estimated_monthly_sales_inr: number;
  distributor_name: string | null;
  is_active: boolean;
}

interface InboundResult {
  matched: boolean;
  created: boolean;
  method: string;
  phone_masked: string;
  needs_confirmation: boolean;
  language_mismatch?: boolean;
  retailer: RetailerRecord | null;
  candidates: RetailerRecord[];
}

interface OrderRow {
  id: string;
  order_number: string;
  retailer_code: string;
  retailer_name: string;
  status: string;
  total_inr: number;
  tax_status: string;
  created_at: string;
}

interface CallbackRow {
  id: string;
  retailer_id: string;
  retailer_code: string;
  retailer_name: string;
  reason: string;
  requested_for: string | null;
  due_at: string | null;
  is_due: boolean;
  priority: number;
  attempts: number;
  assigned_agent_id: string | null;
  status: string;
  call_session_id: string | null;
  created_at: string;
}

interface AuditRow {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  actor_user_id: string | null;
  created_at: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
}

interface RetailerForm {
  name: string;
  city: string;
  state: string;
  language_code: string;
  outlet_type: string;
  segment: string;
  distributor_code: string;
  phone_e164: string;
  verification_status: string;
  is_active: boolean;
  estimated_monthly_sales_inr: string;
}

const LANGUAGES: [string, string][] = [
  ["hi-IN", "Hindi"],
  ["gu-IN", "Gujarati"],
  ["mr-IN", "Marathi"],
  ["ta-IN", "Tamil"],
  ["te-IN", "Telugu"],
  ["kn-IN", "Kannada"],
  ["ml-IN", "Malayalam"],
  ["bn-IN", "Bengali"],
  ["or-IN", "Odia"],
  ["as-IN", "Assamese"],
  ["pa-IN", "Punjabi"],
  ["en-IN", "English"],
];

const SEGMENTS = ["Unverified", "Low", "Medium", "High", "Rural / Semi-urban"];
const OUTLETS = ["Kirana", "Provision Store", "General Store", "Supermarket"];

const EMPTY_FORM: RetailerForm = {
  name: "",
  city: "",
  state: "",
  language_code: "hi-IN",
  outlet_type: "Kirana",
  segment: "Unverified",
  distributor_code: "",
  phone_e164: "",
  verification_status: "verified",
  is_active: true,
  estimated_monthly_sales_inr: "0",
};

function formFromRecord(record: RetailerRecord): RetailerForm {
  return {
    name: record.name,
    city: record.city,
    state: record.state,
    language_code: record.language_code,
    outlet_type: record.outlet_type,
    segment: record.segment,
    distributor_code: record.distributor_code ?? "",
    phone_e164: "",
    verification_status: record.verification_status,
    is_active: record.is_active,
    estimated_monthly_sales_inr: String(record.estimated_monthly_sales_inr),
  };
}

function formatInr(value: number): string {
  return `₹${Math.round(value).toLocaleString("en-IN")}`;
}

function timeLabel(value: string): string {
  return new Date(value).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function Field({
  label,
  children,
  hint,
}: {
  label: string;
  children: React.ReactNode;
  hint?: string;
}) {
  return (
    <label className="block text-[11px] font-medium uppercase tracking-wide text-slate-500">
      {label}
      {children}
      {hint ? <span className="mt-1 block normal-case tracking-normal text-[10px] text-slate-500">{hint}</span> : null}
    </label>
  );
}

const inputClass =
  "mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500";

function StatusBadge({ status }: { status: string }) {
  const provisional = status === "provisional";
  return (
    <span
      className={`inline-flex rounded-full border px-2 py-0.5 text-[9px] font-semibold uppercase tracking-wide ${
        provisional
          ? "border-amber-500/30 bg-amber-500/10 text-amber-300"
          : "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
      }`}
    >
      {provisional ? "Provisional" : "Verified"}
    </span>
  );
}

function severityClass(severity: string): string {
  if (severity === "success") return "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
  if (severity === "warning") return "border-amber-500/30 bg-amber-500/10 text-amber-300";
  if (severity === "error") return "border-rose-500/30 bg-rose-500/10 text-rose-300";
  return "border-slate-600 bg-slate-800/60 text-slate-300";
}

function languageLabel(code: string): string {
  if (code === "od-IN") return "Odia";
  return LANGUAGES.find(([value]) => value === code)?.[1] ?? code;
}

export function AdminConsole() {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [refreshToken, setRefreshToken] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);
  const [email, setEmail] = useState(DEMO_EMAIL);
  const [password, setPassword] = useState(DEMO_PASSWORD);
  const [loginError, setLoginError] = useState<string | null>(null);

  const [tab, setTab] = useState<Tab>(initialTab);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [retailers, setRetailers] = useState<RetailerRow[]>([]);
  const [orders, setOrders] = useState<OrderRow[]>([]);
  const [callbacks, setCallbacks] = useState<CallbackRow[]>([]);
  const [notifications, setNotifications] = useState<NotificationRow[]>([]);
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [campaigns, setCampaigns] = useState<CampaignRow[]>([]);
  const [campaignDetail, setCampaignDetail] = useState<CampaignDetail | null>(null);
  const [campaignName, setCampaignName] = useState("");
  const [campaignBusy, setCampaignBusy] = useState(false);
  const [telephonyNumbers, setTelephonyNumbers] = useState<TelephonyNumberRow[]>([]);
  const [telephonyForm, setTelephonyForm] = useState<TelephonyForm>(EMPTY_TELEPHONY);
  const [telephonyBusy, setTelephonyBusy] = useState(false);
  const [telephonyReadiness, setTelephonyReadiness] = useState<TelephonyReadiness | null>(null);
  const [outboundForm, setOutboundForm] = useState<OutboundForm>(EMPTY_OUTBOUND);
  const [agents, setAgents] = useState<AgentRow[]>([]);
  const [agentForm, setAgentForm] = useState<AgentForm>(EMPTY_AGENT);
  const [audit, setAudit] = useState<AuditRow[] | null>(null);
  const [query, setQuery] = useState("");
  const [queueSearch, setQueueSearch] = useState("");
  const [queueLanguage, setQueueLanguage] = useState("all");
  const [queueCallableOnly, setQueueCallableOnly] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [editing, setEditing] = useState<RetailerRecord | null>(null);
  const [form, setForm] = useState<RetailerForm>(EMPTY_FORM);
  const [dncReason, setDncReason] = useState("operator_request");

  const [creating, setCreating] = useState(false);
  const [createForm, setCreateForm] = useState<RetailerForm>(EMPTY_FORM);

  const [inbound, setInbound] = useState({
    phone_e164: "+919900000001",
    spoken_name: "",
    city: "",
    state: "",
    language_code: "hi-IN",
    create_if_missing: true,
  });
  const [inboundResult, setInboundResult] = useState<InboundResult | null>(null);
  const refreshInFlight = useRef<Promise<string | null> | null>(null);

  const refreshAccess = useCallback(async (): Promise<string | null> => {
    const latestRefresh = localStorage.getItem("marico_refresh") ?? refreshToken;
    if (!latestRefresh) return null;
    if (refreshInFlight.current) return refreshInFlight.current;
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
    refreshInFlight.current = task;
    try {
      return await task;
    } finally {
      refreshInFlight.current = null;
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
        const body = (await response.json().catch(() => null)) as
          | { error?: { message?: string } }
          | null;
        throw new Error(body?.error?.message ?? `Request failed (${response.status})`);
      }
      return (await response.json()) as T;
    },
    [refreshAccess, refreshToken, token],
  );

  const loadAll = useCallback(
    async (overrideToken?: string | null) => {
      const results = await Promise.allSettled([
        apiFetch<Dashboard>("/sales/dashboard", undefined, overrideToken),
        apiFetch<{ items: RetailerRow[] }>(
          "/sales/retailers?limit=300",
          undefined,
          overrideToken,
        ),
        apiFetch<{ items: OrderRow[] }>("/sales/orders", undefined, overrideToken),
        apiFetch<{ items: CallbackRow[] }>("/sales/callbacks", undefined, overrideToken),
        apiFetch<{ items: NotificationRow[]; unread: number }>(
          "/sales/notifications?limit=40",
          undefined,
          overrideToken,
        ),
        apiFetch<{ items: CampaignRow[] }>("/sales/campaigns", undefined, overrideToken),
        apiFetch<{ items: TelephonyNumberRow[] }>(
          "/telephony/numbers",
          undefined,
          overrideToken,
        ),
        apiFetch<{ items: AgentRow[] }>("/telephony/agents", undefined, overrideToken),
        apiFetch<TelephonyReadiness>("/telephony/readiness", undefined, overrideToken),
      ]);

      const failures: string[] = [];
      const value = <T,>(result: PromiseSettledResult<T>, label: string): T | null => {
        if (result.status === "fulfilled") return result.value;
        failures.push(label);
        return null;
      };

      const stats = value(results[0], "dashboard");
      const list = value(results[1], "retailers");
      const orderList = value(results[2], "orders");
      const callbackList = value(results[3], "callbacks");
      const notificationList = value(results[4], "notifications");
      const campaignList = value(results[5], "campaigns");
      const telephonyList = value(results[6], "telephony numbers");
      const agentList = value(results[7], "agents");
      const readiness = value(results[8], "telephony readiness");

      if (stats) setDashboard(stats);
      if (list) setRetailers(list.items);
      if (orderList) setOrders(orderList.items);
      if (callbackList) setCallbacks(callbackList.items);
      if (notificationList) {
        setNotifications(notificationList.items);
        setUnreadNotifications(notificationList.unread);
      }
      if (campaignList) setCampaigns(campaignList.items);
      if (telephonyList) setTelephonyNumbers(telephonyList.items);
      if (agentList) setAgents(agentList.items);
      if (readiness) setTelephonyReadiness(readiness);

      if (failures.length) {
        setError(`Some panels failed to load: ${failures.join(", ")}.`);
      } else {
        setError(null);
      }
    },
    [apiFetch],
  );

  function selectTab(next: Tab) {
    setTab(next);
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      url.searchParams.set("tab", next);
      window.history.replaceState(null, "", url.toString());
    }
  }

  async function markAllNotificationsRead() {
    try {
      await apiFetch("/sales/notifications/read-all", { method: "POST" });
      setNotifications((current) => current.map((item) => ({ ...item, is_read: true })));
      setUnreadNotifications(0);
      flash("Notifications marked as read.");
    } catch (failure) {
      fail(failure);
    }
  }

  async function refreshCampaigns(overrideToken?: string | null) {
    const list = await apiFetch<{ items: CampaignRow[] }>(
      "/sales/campaigns",
      undefined,
      overrideToken,
    );
    setCampaigns(list.items);
  }

  async function openCampaign(campaignId: string) {
    try {
      setCampaignDetail(await apiFetch<CampaignDetail>(`/sales/campaigns/${campaignId}`));
      selectTab("campaigns");
    } catch (failure) {
      fail(failure);
    }
  }

  async function updateCampaign(id: string, status: string) {
    setCampaignBusy(true);
    try {
      const detail = await apiFetch<CampaignDetail>(`/sales/campaigns/${id}/status`, {
        method: "POST",
        body: JSON.stringify({ status }),
      });
      setCampaignDetail(detail);
      await refreshCampaigns();
      flash(`Campaign ${status}.`);
    } catch (failure) {
      fail(failure);
    } finally {
      setCampaignBusy(false);
    }
  }

  async function startQueueRun(retailerIds?: string[]) {
    setCampaignBusy(true);
    setError(null);
    try {
      const name =
        campaignName.trim() ||
        `Queue run ${new Date().toLocaleTimeString("en-IN", {
          hour: "2-digit",
          minute: "2-digit",
        })}`;
      const detail = await apiFetch<CampaignDetail>("/sales/campaigns", {
        method: "POST",
        body: JSON.stringify({
          name,
          retailer_ids: retailerIds && retailerIds.length > 0 ? retailerIds : null,
        }),
      });
      await apiFetch(`/sales/campaigns/${detail.id}/status`, {
        method: "POST",
        body: JSON.stringify({ status: "running" }),
      });
      setCampaignName("");
      await refreshCampaigns();
      const next = await apiFetch<{ member: CampaignMember | null }>(
        `/sales/campaigns/${detail.id}/next`,
      );
      if (next.member) {
        router.push(
          `/?retailer=${encodeURIComponent(next.member.retailer_code)}&campaign=${detail.id}&member=${next.member.id}`,
        );
        return;
      }
      flash("Campaign created, but no member is queued.");
    } catch (failure) {
      fail(failure);
    } finally {
      setCampaignBusy(false);
    }
  }

  async function callNextInCampaign(campaignId: string) {
    setCampaignBusy(true);
    try {
      const next = await apiFetch<{ member: CampaignMember | null }>(
        `/sales/campaigns/${campaignId}/next`,
      );
      if (next.member) {
        router.push(
          `/?retailer=${encodeURIComponent(next.member.retailer_code)}&campaign=${campaignId}&member=${next.member.id}`,
        );
        return;
      }
      await refreshCampaigns();
      flash("This campaign has no queued retailer left.");
    } catch (failure) {
      fail(failure);
    } finally {
      setCampaignBusy(false);
    }
  }

  async function linkTelephonyNumber(event: React.FormEvent) {
    event.preventDefault();
    setTelephonyBusy(true);
    setError(null);
    try {
      const created = await apiFetch<TelephonyNumberRow>("/telephony/numbers", {
        method: "POST",
        body: JSON.stringify({
          provider: telephonyForm.provider,
          phone_e164: telephonyForm.phone_e164,
          label: telephonyForm.label,
          agent_name: telephonyForm.agent_name,
          agent_id: telephonyForm.agent_id || null,
          language_code: telephonyForm.language_code,
          provider_number_sid: telephonyForm.provider_number_sid || null,
        }),
      });
      setTelephonyNumbers((current) => [created, ...current]);
      setTelephonyForm(EMPTY_TELEPHONY);
      flash(`Linked ${created.phone_e164} to ${created.agent_name}.`);
    } catch (failure) {
      fail(failure);
    } finally {
      setTelephonyBusy(false);
    }
  }

  async function placeOutboundCall(event: React.FormEvent) {
    event.preventDefault();
    setTelephonyBusy(true);
    setError(null);
    try {
      const result = await apiFetch<{
        call_session_id: string;
        provider_call_sid: string;
        test_call: boolean;
      }>("/telephony/outbound/calls", {
        method: "POST",
        body: JSON.stringify({
          retailer_id: outboundForm.retailer_id,
          phone_e164: outboundForm.phone_e164,
          test_call: outboundForm.test_call,
          consent_confirmed: outboundForm.consent_confirmed,
          evidence: outboundForm.evidence || null,
        }),
      });
      flash(
        `${result.test_call ? "Self-test" : "Outbound"} call placed (${result.provider_call_sid}).`,
      );
      await loadAll();
    } catch (failure) {
      fail(failure);
    } finally {
      setTelephonyBusy(false);
    }
  }

  async function createAgent(event: React.FormEvent) {
    event.preventDefault();
    setTelephonyBusy(true);
    setError(null);
    try {
      const created = await apiFetch<AgentRow>("/telephony/agents", {
        method: "POST",
        body: JSON.stringify({
          code: agentForm.code,
          name: agentForm.name,
          language_codes: agentForm.language_codes,
          max_concurrent_calls: Number(agentForm.max_concurrent_calls) || 10,
        }),
      });
      setAgents((current) => [...current, created]);
      setAgentForm(EMPTY_AGENT);
      flash(`Agent ${created.code} created with capacity ${created.max_concurrent_calls}.`);
    } catch (failure) {
      fail(failure);
    } finally {
      setTelephonyBusy(false);
    }
  }

  async function toggleAgent(agent: AgentRow) {
    setTelephonyBusy(true);
    try {
      const updated = await apiFetch<AgentRow>(`/telephony/agents/${agent.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          status: agent.status === "active" ? "disabled" : "active",
        }),
      });
      setAgents((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      flash(`Agent ${updated.code} ${updated.status}.`);
    } catch (failure) {
      fail(failure);
    } finally {
      setTelephonyBusy(false);
    }
  }

  async function completeCallback(callbackId: string) {
    setTelephonyBusy(true);
    try {
      await apiFetch(`/sales/callbacks/${callbackId}/complete`, { method: "POST" });
      await loadAll();
      flash("Callback marked completed.");
    } catch (failure) {
      fail(failure);
    } finally {
      setTelephonyBusy(false);
    }
  }

  async function toggleTelephonyNumber(number: TelephonyNumberRow) {
    setTelephonyBusy(true);
    try {
      const updated = await apiFetch<TelephonyNumberRow>(
        `/telephony/numbers/${number.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({ inbound_enabled: !number.inbound_enabled }),
        },
      );
      setTelephonyNumbers((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      flash(`${updated.phone_e164} ${updated.inbound_enabled ? "enabled" : "disabled"}.`);
    } catch (failure) {
      fail(failure);
    } finally {
      setTelephonyBusy(false);
    }
  }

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
        await loadAll(storedAccess);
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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
      await loadAll(data.access_token);
    } catch (loginFailure) {
      setLoginError(loginFailure instanceof Error ? loginFailure.message : "Sign in failed");
    }
  }

  function flash(message: string) {
    setNotice(message);
    setError(null);
    window.setTimeout(() => setNotice(null), 4000);
  }

  function fail(failure: unknown) {
    setError(failure instanceof Error ? failure.message : "Something went wrong");
  }

  async function openEdit(retailerId: string) {
    try {
      const record = await apiFetch<RetailerRecord>(`/sales/retailers/${retailerId}`);
      setEditing(record);
      setForm(formFromRecord(record));
      setDncReason("operator_request");
      setError(null);
    } catch (failure) {
      fail(failure);
    }
  }

  async function saveEdit(event: React.FormEvent) {
    event.preventDefault();
    if (!editing) return;
    setBusy(true);
    try {
      const payload = {
        name: form.name,
        city: form.city,
        state: form.state,
        language_code: form.language_code,
        outlet_type: form.outlet_type,
        segment: form.segment,
        distributor_code: form.distributor_code || null,
        phone_e164: form.phone_e164 || null,
        verification_status: form.verification_status,
        is_active: form.is_active,
        estimated_monthly_sales_inr: Number(form.estimated_monthly_sales_inr || 0),
      };
      await apiFetch<RetailerRecord>(`/sales/retailers/${editing.id}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setEditing(null);
      await loadAll();
      flash(`${form.name} updated. The change is in the audit trail.`);
    } catch (failure) {
      fail(failure);
    } finally {
      setBusy(false);
    }
  }

  async function createRetailer(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      const created = await apiFetch<RetailerRecord>("/sales/retailers", {
        method: "POST",
        body: JSON.stringify({
          name: createForm.name,
          city: createForm.city,
          state: createForm.state,
          language_code: createForm.language_code,
          outlet_type: createForm.outlet_type,
          segment: createForm.segment,
          distributor_code: createForm.distributor_code || null,
          phone_e164: createForm.phone_e164 || null,
          estimated_monthly_sales_inr: Number(createForm.estimated_monthly_sales_inr || 0),
        }),
      });
      setCreating(false);
      setCreateForm(EMPTY_FORM);
      await loadAll();
      setEditing(created);
      setForm(formFromRecord(created));
      flash(`${created.name} created with code ${created.code}.`);
    } catch (failure) {
      fail(failure);
    } finally {
      setBusy(false);
    }
  }

  async function applyDnc(mode: "suppress" | "remove") {
    if (!editing) return;
    setBusy(true);
    try {
      const path =
        mode === "suppress"
          ? `/sales/retailers/${editing.id}/dnc`
          : `/sales/retailers/${editing.id}/dnc/remove`;
      await apiFetch(path, {
        method: "POST",
        body: JSON.stringify({ reason: dncReason }),
      });
      setEditing(null);
      await loadAll();
      flash(
        mode === "suppress"
          ? "Retailer suppressed. Calls are blocked by default."
          : "Suppression removed with the reason recorded in the audit trail.",
      );
    } catch (failure) {
      fail(failure);
    } finally {
      setBusy(false);
    }
  }

  async function resolveInbound(event?: React.FormEvent) {
    event?.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await apiFetch<InboundResult>("/sales/inbound/resolve", {
        method: "POST",
        body: JSON.stringify(inbound),
      });
      setInboundResult(result);
      if (result.created) {
        await loadAll();
        flash(`Provisional retailer created: ${result.retailer?.code}.`);
      }
    } catch (failure) {
      fail(failure);
    } finally {
      setBusy(false);
    }
  }

  async function forceCreateInline() {
    setBusy(true);
    setError(null);
    try {
      const result = await apiFetch<InboundResult>("/sales/inbound/resolve", {
        method: "POST",
        body: JSON.stringify({ ...inbound, force_create: true }),
      });
      setInboundResult(result);
      await loadAll();
      flash("New provisional record created after duplicate review.");
    } catch (failure) {
      fail(failure);
    } finally {
      setBusy(false);
    }
  }

  async function linkCandidate(candidate: RetailerRecord) {
    if (!inbound.phone_e164) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch(`/sales/retailers/${candidate.id}`, {
        method: "PATCH",
        body: JSON.stringify({ phone_e164: inbound.phone_e164 }),
      });
      await loadAll();
      const result = await apiFetch<InboundResult>("/sales/inbound/resolve", {
        method: "POST",
        body: JSON.stringify(inbound),
      });
      setInboundResult(result);
      flash(`Number linked to ${candidate.name}.`);
    } catch (failure) {
      fail(failure);
    } finally {
      setBusy(false);
    }
  }

  async function openAudit() {
    selectTab("audit");
    if (audit !== null) return;
    try {
      setAudit(await apiFetch<AuditRow[]>("/audit/events?limit=60"));
    } catch (failure) {
      fail(failure);
    }
  }

  if (booting) {
    return (
      <main className="mono-dashboard flex min-h-screen items-center justify-center text-sm text-slate-400">
        Loading admin console…
      </main>
    );
  }

  if (!token) {
    return (
      <main className="mono-dashboard flex min-h-screen items-center justify-center px-4">
        <form
          onSubmit={handleLogin}
          className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/70 p-6 shadow-2xl"
        >
          <p className="text-xs font-semibold uppercase tracking-[0.24em] text-cyan-400">
            MARICO · Intelligent Sales OS
          </p>
          <h1 className="mt-2 text-2xl font-semibold text-slate-50">Sales operations dashboard</h1>
          <p className="mt-2 text-sm text-slate-400">
            Call queue, live session, callbacks, orders, compliance and data quality. Synthetic data
            only in this build.
          </p>
          <label className="mt-5 block text-xs font-medium uppercase tracking-wide text-slate-500">
            Email
            <input value={email} onChange={(event) => setEmail(event.target.value)} className={inputClass} />
          </label>
          <label className="mt-3 block text-xs font-medium uppercase tracking-wide text-slate-500">
            Password
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className={inputClass}
            />
          </label>
          {loginError ? <p className="mt-3 text-sm text-rose-400">{loginError}</p> : null}
          <button
            type="submit"
            className="mt-5 w-full rounded-lg bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
          >
            Sign in
          </button>
          <p className="mt-3 text-center text-[11px] text-slate-500">
            Demo credentials are pre-filled for local evaluation only.
          </p>
        </form>
      </main>
    );
  }

  const provisionalCount = retailers.filter(
    (retailer) => retailer.verification_status === "provisional",
  ).length;
  const openCallbacks = callbacks.filter((item) => item.status === "open").length;
  const suppressedRetailers = retailers.filter((retailer) => retailer.suppressed);
  const missingDistributor = retailers.filter((retailer) => !retailer.distributor_code);
  const queueLanguages = Array.from(
    new Set(retailers.map((retailer) => retailer.language_code).filter(Boolean)),
  ).sort();
  const queue = retailers.filter((retailer) => {
    if (queueCallableOnly && retailer.suppressed) return false;
    if (queueLanguage !== "all" && retailer.language_code !== queueLanguage) return false;
    const needle = queueSearch.trim().toLowerCase();
    if (!needle) return true;
    return [retailer.code, retailer.name, retailer.city, retailer.state]
      .join(" ")
      .toLowerCase()
      .includes(needle);
  });
  const draftOrders = orders.filter((order) => order.status === "draft").length;
  const filtered = retailers.filter((retailer) => {
    const needle = query.trim().toLowerCase();
    if (!needle) return true;
    return [retailer.code, retailer.name, retailer.city, retailer.language_label]
      .join(" ")
      .toLowerCase()
      .includes(needle);
  });

  return (
    <main className="mono-dashboard mx-auto flex min-h-screen w-full max-w-[1500px] flex-col px-4 py-5 sm:px-6">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-[0.24em] text-cyan-400">
            MARICO · Intelligent Sales OS
          </p>
          <h1 className="mt-1 text-xl font-semibold tracking-tight text-slate-50">
            Sales operations dashboard
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            Call queue, live session, callbacks, orders, compliance and data quality in one shell.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => selectTab("queue")}
            className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
              unreadNotifications > 0
                ? "border-amber-500/50 bg-amber-500/10 text-amber-200"
                : "border-slate-700 text-slate-300"
            }`}
          >
            {unreadNotifications > 0 ? `${unreadNotifications} new` : "No new alerts"}
          </button>
          <Link
            href="/"
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:border-cyan-500/60 hover:text-cyan-200"
          >
            ← Live call
          </Link>
          <span className="rounded-full border border-slate-700 px-2.5 py-1 text-[9px] font-semibold uppercase tracking-wide text-slate-400">
            Synthetic data
          </span>
          <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-[9px] font-semibold uppercase tracking-wide text-amber-300">
            PSTN off
          </span>
          <span className="rounded-full border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-[9px] font-semibold uppercase tracking-wide text-rose-300">
            GST unresolved
          </span>
        </div>
      </header>

      {error ? (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => {
              setError(null);
              void loadAll();
            }}
            className="rounded-md border border-rose-400/40 px-3 py-1 text-xs font-medium text-rose-100 hover:bg-rose-500/20"
          >
            Retry
          </button>
        </div>
      ) : null}
      {notice ? (
        <div className="mt-3 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">
          {notice}
        </div>
      ) : null}

      <section className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-8">
        {[
          ["Retailers", dashboard?.retailers ?? 0],
          ["Callable queue", retailers.filter((retailer) => !retailer.suppressed).length],
          ["Provisional", provisionalCount],
          ["DNC suppressed", dashboard?.suppressed_retailers ?? 0],
          ["Callbacks open", openCallbacks],
          ["Orders", dashboard?.orders ?? 0],
          ["Confirmed value", formatInr(dashboard?.confirmed_value_inr ?? 0)],
          ["Unread alerts", unreadNotifications],
        ].map(([label, value]) => (
          <div
            key={String(label)}
            className="rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-2.5"
          >
            <p className="text-[9px] font-semibold uppercase tracking-[0.12em] text-slate-500">
              {label}
            </p>
            <p className="mt-1 text-lg font-semibold tabular-nums text-slate-100">{value}</p>
          </div>
        ))}
      </section>

      <nav className="mt-4 flex flex-wrap gap-1 border-b border-slate-800">
        {[
          ["queue", "Queue"],
          ["campaigns", "Campaigns"],
          ["telephony", "Telephony"],
          ["retailers", "Retailers"],
          ["inbound", "Inbound caller"],
          ["callbacks", `Callbacks${openCallbacks > 0 ? ` (${openCallbacks})` : ""}`],
          ["orders", "Orders"],
          ["playbooks", "Playbooks"],
          ["compliance", "Compliance"],
          ["data-quality", "Data quality"],
          ["audit", "Audit trail"],
        ].map(([key, label]) => (
          <button
            key={key}
            onClick={() => (key === "audit" ? void openAudit() : selectTab(key as Tab))}
            className={`border-b-2 px-2.5 py-2 text-xs font-medium transition ${
              tab === key
                ? "border-cyan-400 text-cyan-200"
                : "border-transparent text-slate-400 hover:text-slate-200"
            }`}
          >
            {label}
          </button>
        ))}
      </nav>

      {tab === "campaigns" ? (
        <section className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1fr)_400px]">
          <div className="space-y-3">
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-slate-100">Browser dialer campaigns</h2>
                  <p className="mt-1 max-w-2xl text-[11px] leading-5 text-slate-500">
                    A campaign is a named queue of callable retailers. Calls are started one at a
                    time in the browser; PSTN autodialing is off. DNC retailers are excluded when
                    the campaign is created.
                  </p>
                </div>
                <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide text-cyan-300">
                  Browser only
                </span>
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <input
                  value={campaignName}
                  onChange={(event) => setCampaignName(event.target.value)}
                  placeholder="Campaign name (optional)"
                  className="min-w-56 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-500"
                />
                <button
                  onClick={() => void startQueueRun()}
                  disabled={campaignBusy}
                  className="rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                >
                  Start all-callable run
                </button>
                <button
                  onClick={() => void startQueueRun(queue.map((retailer) => retailer.id))}
                  disabled={campaignBusy || queue.length === 0}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/50 disabled:opacity-40"
                >
                  Start filtered run ({queue.length})
                </button>
              </div>
            </div>

            {campaigns.length === 0 ? (
              <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-center text-sm text-slate-500">
                No campaigns yet. Start an all-callable run or a filtered queue run.
              </div>
            ) : (
              campaigns.map((campaign) => (
                <div
                  key={campaign.id}
                  className="rounded-xl border border-slate-800 bg-slate-900/50 p-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-slate-100">{campaign.name}</h3>
                      <p className="mt-0.5 text-[10px] text-slate-500">
                        {campaign.counts.total} retailers · {campaign.counts.queued} queued ·{" "}
                        {campaign.counts.called} called · {campaign.counts.skipped} skipped
                      </p>
                    </div>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[9px] font-semibold uppercase ${
                        campaign.status === "running"
                          ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                          : campaign.status === "paused"
                            ? "border-amber-500/30 bg-amber-500/10 text-amber-300"
                            : "border-slate-600 bg-slate-800/60 text-slate-400"
                      }`}
                    >
                      {campaign.status}
                    </span>
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    {campaign.status === "draft" ? (
                      <button
                        onClick={() => void updateCampaign(campaign.id, "running")}
                        disabled={campaignBusy}
                        className="rounded-md bg-emerald-500 px-2.5 py-1 text-[11px] font-semibold text-slate-950 disabled:opacity-50"
                      >
                        Start
                      </button>
                    ) : null}
                    {campaign.status === "running" ? (
                      <>
                        <button
                          onClick={() => void callNextInCampaign(campaign.id)}
                          disabled={campaignBusy || campaign.counts.queued === 0}
                          className="rounded-md bg-cyan-500 px-2.5 py-1 text-[11px] font-semibold text-slate-950 disabled:opacity-50"
                        >
                          Call next
                        </button>
                        <button
                          onClick={() => void updateCampaign(campaign.id, "paused")}
                          disabled={campaignBusy}
                          className="rounded-md border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300 disabled:opacity-50"
                        >
                          Pause
                        </button>
                      </>
                    ) : null}
                    {campaign.status === "paused" ? (
                      <button
                        onClick={() => void updateCampaign(campaign.id, "running")}
                        disabled={campaignBusy}
                        className="rounded-md bg-emerald-500 px-2.5 py-1 text-[11px] font-semibold text-slate-950 disabled:opacity-50"
                      >
                        Resume
                      </button>
                    ) : null}
                    <button
                      onClick={() => void openCampaign(campaign.id)}
                      className="rounded-md border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300 hover:border-cyan-500/50"
                    >
                      View queue
                    </button>
                    {campaign.status !== "completed" ? (
                      <button
                        onClick={() => void updateCampaign(campaign.id, "completed")}
                        disabled={campaignBusy}
                        className="rounded-md border border-slate-700 px-2.5 py-1 text-[11px] text-slate-500 disabled:opacity-50"
                      >
                        Close
                      </button>
                    ) : null}
                  </div>
                </div>
              ))
            )}
          </div>

          <aside className="space-y-3">
            {campaignDetail ? (
              <div className="rounded-xl border border-slate-800 bg-slate-900/50">
                <div className="flex items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-100">
                      {campaignDetail.name}
                    </h2>
                    <p className="mt-0.5 text-[10px] text-slate-500">
                      {campaignDetail.counts.queued} queued · {campaignDetail.status}
                    </p>
                  </div>
                  <button
                    onClick={() => setCampaignDetail(null)}
                    className="text-[10px] text-slate-500 hover:text-slate-300"
                  >
                    Close
                  </button>
                </div>
                <div className="max-h-[520px] divide-y divide-slate-800/80 overflow-auto">
                  {campaignDetail.members.map((member) => (
                    <div key={member.id} className="px-4 py-2">
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-[11px] font-medium text-slate-200">
                          {member.position}. {member.retailer_code} · {member.retailer_name}
                        </p>
                        <span
                          className={`rounded-full border px-1.5 py-0.5 text-[8px] font-semibold uppercase ${
                            member.status === "called"
                              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                              : member.status === "calling"
                                ? "border-cyan-500/30 bg-cyan-500/10 text-cyan-300"
                                : member.status === "skipped"
                                  ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
                                  : "border-slate-600 bg-slate-800/60 text-slate-400"
                          }`}
                        >
                          {member.status}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[10px] text-slate-500">
                        {member.language_label} · {member.city}
                        {member.outcome ? ` · ${member.outcome}` : ""}
                      </p>
                      {campaignDetail.status === "running" && member.status === "queued" ? (
                        <Link
                          href={`/?retailer=${encodeURIComponent(
                            member.retailer_code,
                          )}&campaign=${campaignDetail.id}&member=${member.id}`}
                          className="mt-1 inline-block rounded border border-cyan-500/40 px-2 py-0.5 text-[10px] font-semibold text-cyan-200"
                        >
                          Call this retailer
                        </Link>
                      ) : null}
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                <h2 className="text-sm font-semibold text-slate-100">Campaign detail</h2>
                <p className="mt-2 text-[11px] leading-5 text-slate-500">
                  Open a campaign to see every retailer, its queue position and call result. A call
                  is only marked as called after the browser voice session finishes.
                </p>
              </div>
            )}
          </aside>
        </section>
      ) : null}

      {tab === "telephony" ? (
        <section className="mt-4 space-y-4">
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-slate-100">Inbound DID registry</h2>
                  <p className="mt-1 max-w-2xl text-[11px] leading-5 text-slate-500">
                    Link a number you already own at Twilio (or another provider) to the inbound
                    agent. This registry does not buy a number; it tells the webhook which
                    organisation, agent name and language own the DID.
                  </p>
                </div>
                <span
                  className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide ${
                    telephonyNumbers.some(
                      (number) => number.inbound_enabled && number.status === "active",
                    )
                      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                      : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                  }`}
                >
                  {telephonyNumbers.some(
                    (number) => number.inbound_enabled && number.status === "active",
                  )
                    ? "DID linked"
                    : "PSTN off in demo"}
                </span>
              </div>
              <form onSubmit={(event) => void linkTelephonyNumber(event)} className="mt-4 grid gap-3 sm:grid-cols-2">
                <Field label="Provider">
                  <select
                    value={telephonyForm.provider}
                    onChange={(event) =>
                      setTelephonyForm((current) => ({ ...current, provider: event.target.value }))
                    }
                    className={inputClass}
                  >
                    <option value="twilio">Twilio</option>
                    <option value="plivo">Plivo</option>
                    <option value="exotel">Exotel</option>
                  </select>
                </Field>
                <Field label="Owned number (E.164)">
                  <input
                    required
                    value={telephonyForm.phone_e164}
                    onChange={(event) =>
                      setTelephonyForm((current) => ({ ...current, phone_e164: event.target.value }))
                    }
                    className={inputClass}
                    placeholder="+919900001234"
                  />
                </Field>
                <Field label="Label">
                  <input
                    value={telephonyForm.label}
                    onChange={(event) =>
                      setTelephonyForm((current) => ({ ...current, label: event.target.value }))
                    }
                    className={inputClass}
                  />
                </Field>
                <Field label="Agent pool member (optional)" hint="Leave blank for least-loaded routing across the pool.">
                  <select
                    value={telephonyForm.agent_id}
                    onChange={(event) =>
                      setTelephonyForm((current) => ({
                        ...current,
                        agent_id: event.target.value,
                      }))
                    }
                    className={inputClass}
                  >
                    <option value="">Auto / least-loaded</option>
                    {agents.filter((agent) => agent.status === "active").map((agent) => (
                      <option key={agent.id} value={agent.id}>
                        {agent.code} · {agent.name} ({agent.active_calls}/{agent.max_concurrent_calls})
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Agent name">
                  <input
                    value={telephonyForm.agent_name}
                    onChange={(event) =>
                      setTelephonyForm((current) => ({ ...current, agent_name: event.target.value }))
                    }
                    className={inputClass}
                  />
                </Field>
                <Field label="Language">
                  <select
                    value={telephonyForm.language_code}
                    onChange={(event) =>
                      setTelephonyForm((current) => ({
                        ...current,
                        language_code: event.target.value,
                      }))
                    }
                    className={inputClass}
                  >
                    {LANGUAGES.map(([code, label]) => (
                      <option key={code} value={code}>
                        {label} ({code})
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Provider number SID (optional)">
                  <input
                    value={telephonyForm.provider_number_sid}
                    onChange={(event) =>
                      setTelephonyForm((current) => ({
                        ...current,
                        provider_number_sid: event.target.value,
                      }))
                    }
                    className={inputClass}
                    placeholder="PN..."
                  />
                </Field>
                <div className="sm:col-span-2">
                  <button
                    type="submit"
                    disabled={telephonyBusy}
                    className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                  >
                    {telephonyBusy ? "Linking…" : "Link number to agent"}
                  </button>
                </div>
              </form>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <h2 className="text-sm font-semibold text-slate-100">Provider setup</h2>
              <ol className="mt-2 space-y-2 text-[11px] leading-5 text-slate-400">
                <li>1. Buy or port a DID in the provider console.</li>
                <li>
                  2. Set the voice webhook to:
                  <code className="mt-1 block rounded bg-slate-950 px-2 py-1 font-mono text-[10px] text-slate-300">
                    https://&lt;public-host&gt;/api/v1/telephony/twilio/voice
                  </code>
                </li>
                <li>
                  3. Set the public media URL:
                  <code className="mt-1 block rounded bg-slate-950 px-2 py-1 font-mono text-[10px] text-slate-300">
                    TELEPHONY_PUBLIC_WSS_URL=wss://&lt;public-host&gt;
                  </code>
                </li>
                <li>4. Register the same DID here and enable it.</li>
                <li>5. Call the DID; the webhook resolves the caller by ANI and opens the bridge.</li>
              </ol>
              <p className="mt-3 text-[10px] leading-5 text-slate-500">
                Localhost cannot receive Twilio callbacks. Use ngrok/Cloudflare Tunnel for the
                webhook and WSS URL, or deploy the backend. Signature validation is optional in the
                demo and should be enabled with TWILIO_AUTH_TOKEN in production.
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">Live wiring readiness</h2>
                <p className="mt-1 max-w-2xl text-[11px] leading-5 text-slate-500">
                  Server-side check of the Twilio environment, public URLs, media bridge, registered
                  DID and agent pool. Nothing here dials a number or spends credit.
                </p>
              </div>
              <span
                className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide ${
                  telephonyReadiness?.ready
                    ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                    : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                }`}
              >
                {telephonyReadiness
                  ? telephonyReadiness.ready
                    ? "ready for live test"
                    : "not ready"
                  : "checking"}
              </span>
            </div>
            {telephonyReadiness ? (
              <>
                <div className="mt-3 grid gap-2 sm:grid-cols-2">
                  {telephonyReadiness.checks.map((check) => (
                    <div
                      key={check.name}
                      className="flex items-start gap-2 rounded-lg border border-slate-800 bg-slate-950/40 px-3 py-2"
                    >
                      <span
                        className={`mt-1 h-1.5 w-1.5 shrink-0 rounded-full ${
                          check.ok
                            ? "bg-emerald-400"
                            : check.required
                              ? "bg-amber-400"
                              : "bg-slate-500"
                        }`}
                      />
                      <div>
                        <div className="text-[11px] font-medium capitalize text-slate-200">
                          {check.name.replaceAll("_", " ")}
                        </div>
                        <div className="text-[10px] leading-4 text-slate-500">{check.detail}</div>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 font-mono text-[10px] text-slate-500">
                  <span>voice {telephonyReadiness.paths.voice_webhook}</span>
                  <span>status {telephonyReadiness.paths.status_callback}</span>
                  <span>stream {telephonyReadiness.paths.media_stream}</span>
                  <span>
                    tts {telephonyReadiness.runtime.streaming_tts ? "streaming" : "rest"} · stt{" "}
                    {telephonyReadiness.runtime.stt_auto_language ? "auto" : "fixed"} · cap{" "}
                    {telephonyReadiness.runtime.max_concurrent_calls}
                  </span>
                </div>
              </>
            ) : (
              <p className="mt-3 text-[11px] text-slate-500">Readiness has not loaded yet.</p>
            )}
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">Outbound call</h2>
                <p className="mt-1 max-w-2xl text-[11px] leading-5 text-slate-500">
                  Place a consent-gated call through the Twilio Calls API. Self-tests are limited to
                  the allowlisted operator phone; retailer calls require explicit consent, DNC and
                  the calling window. Outbound is off unless the server enables it.
                </p>
              </div>
              <span className="rounded-full border border-slate-700 px-2.5 py-1 text-[10px] text-slate-400">
                {telephonyReadiness?.runtime ? "Twilio" : "not configured"}
              </span>
            </div>
            <form onSubmit={(event) => void placeOutboundCall(event)} className="mt-4 grid gap-3 sm:grid-cols-2">
              <Field label="Retailer context">
                <select
                  required
                  value={outboundForm.retailer_id}
                  onChange={(event) =>
                    setOutboundForm((current) => ({
                      ...current,
                      retailer_id: event.target.value,
                    }))
                  }
                  className={inputClass}
                >
                  <option value="">Select a retailer</option>
                  {retailers.map((retailer) => (
                    <option key={retailer.id} value={retailer.id}>
                      {retailer.code} · {retailer.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Destination (E.164)">
                <input
                  required
                  value={outboundForm.phone_e164}
                  onChange={(event) =>
                    setOutboundForm((current) => ({
                      ...current,
                      phone_e164: event.target.value,
                    }))
                  }
                  className={inputClass}
                  placeholder="+919900000777"
                />
              </Field>
              <label className="flex items-center gap-2 text-[11px] text-slate-300">
                <input
                  type="checkbox"
                  checked={outboundForm.test_call}
                  onChange={(event) =>
                    setOutboundForm((current) => ({
                      ...current,
                      test_call: event.target.checked,
                    }))
                  }
                />
                Operator self-test to an allowlisted number
              </label>
              {!outboundForm.test_call ? (
                <label className="flex items-center gap-2 text-[11px] text-slate-300">
                  <input
                    type="checkbox"
                    checked={outboundForm.consent_confirmed}
                    onChange={(event) =>
                      setOutboundForm((current) => ({
                        ...current,
                        consent_confirmed: event.target.checked,
                      }))
                    }
                  />
                  Retailer consented to this call
                </label>
              ) : null}
              {!outboundForm.test_call ? (
                <div className="sm:col-span-2">
                  <Field label="Consent evidence">
                    <input
                      value={outboundForm.evidence}
                      onChange={(event) =>
                        setOutboundForm((current) => ({
                          ...current,
                          evidence: event.target.value,
                        }))
                      }
                      className={inputClass}
                      placeholder="Callback request from the 2026-12-10 call, or operator note"
                    />
                  </Field>
                </div>
              ) : null}
              <div className="sm:col-span-2">
                <button
                  type="submit"
                  disabled={telephonyBusy}
                  className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                >
                  {telephonyBusy ? "Placing…" : "Place outbound call"}
                </button>
              </div>
            </form>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
              <h2 className="text-sm font-semibold text-slate-100">Linked numbers</h2>
              <span className="text-[10px] text-slate-500">{telephonyNumbers.length} registered</span>
            </div>
            <div className="max-h-[420px] overflow-auto">
              <table className="w-full min-w-[720px] border-collapse text-left text-xs">
                <thead className="sticky top-0 bg-slate-950/95 text-[9px] uppercase tracking-[0.12em] text-slate-500">
                  <tr>
                    <th className="px-4 py-2 font-medium">Number</th>
                    <th className="px-3 py-2 font-medium">Provider</th>
                    <th className="px-3 py-2 font-medium">Agent</th>
                    <th className="px-3 py-2 font-medium">Language</th>
                    <th className="px-3 py-2 font-medium">Status</th>
                    <th className="px-3 py-2 text-right font-medium">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {telephonyNumbers.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                        No DID is linked yet. Add an owned number above.
                      </td>
                    </tr>
                  ) : (
                    telephonyNumbers.map((number) => (
                      <tr key={number.id}>
                        <td className="px-4 py-2 font-mono text-[11px] text-slate-200">
                          {number.phone_e164}
                          <span className="ml-2 text-[9px] text-slate-500">{number.label}</span>
                        </td>
                        <td className="px-3 py-2 uppercase text-slate-400">{number.provider}</td>
                        <td className="px-3 py-2 text-slate-300">
                          {number.agent_id
                            ? agents.find((agent) => agent.id === number.agent_id)?.code ??
                              number.agent_name
                            : "Auto / least-loaded"}
                        </td>
                        <td className="px-3 py-2 text-slate-400">
                          {LANGUAGES.find(([code]) => code === number.language_code)?.[1] ??
                            number.language_code}
                        </td>
                        <td className="px-3 py-2">
                          <span
                            className={`rounded-full border px-2 py-0.5 text-[9px] font-semibold uppercase ${
                              number.inbound_enabled && number.status === "active"
                                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                                : "border-slate-600 bg-slate-800/60 text-slate-400"
                            }`}
                          >
                            {number.inbound_enabled ? number.status : "disabled"}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-right">
                          <button
                            onClick={() => void toggleTelephonyNumber(number)}
                            disabled={telephonyBusy}
                            className="rounded-md border border-slate-700 px-2 py-1 text-[10px] text-slate-300 disabled:opacity-40"
                          >
                            {number.inbound_enabled ? "Disable" : "Enable"}
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/50">
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-800 px-4 py-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">Agent pool and load balancing</h2>
                <p className="mt-1 max-w-2xl text-[11px] leading-5 text-slate-500">
                  Inbound numbers route to a mapped agent, or to the least-loaded active agent when
                  no mapping exists. Each agent has its own concurrency ceiling; a full pool returns
                  a busy message instead of overloading a runner.
                </p>
              </div>
              <span className="rounded-full border border-slate-700 px-2.5 py-1 text-[10px] text-slate-400">
                {agents.length} agents
              </span>
            </div>
            <div className="border-b border-slate-800 px-4 py-3">
              <form onSubmit={(event) => void createAgent(event)} className="flex flex-wrap items-end gap-2">
                <input
                  required
                  value={agentForm.code}
                  onChange={(event) =>
                    setAgentForm((current) => ({ ...current, code: event.target.value }))
                  }
                  placeholder="Code (A1)"
                  className="w-28 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-500"
                />
                <input
                  required
                  value={agentForm.name}
                  onChange={(event) =>
                    setAgentForm((current) => ({ ...current, name: event.target.value }))
                  }
                  placeholder="Agent name"
                  className="w-44 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-500"
                />
                <input
                  value={agentForm.language_codes}
                  onChange={(event) =>
                    setAgentForm((current) => ({ ...current, language_codes: event.target.value }))
                  }
                  placeholder="hi-IN,en-IN"
                  className="w-40 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-500"
                />
                <input
                  value={agentForm.max_concurrent_calls}
                  onChange={(event) =>
                    setAgentForm((current) => ({
                      ...current,
                      max_concurrent_calls: event.target.value,
                    }))
                  }
                  inputMode="numeric"
                  placeholder="Max calls"
                  className="w-24 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-500"
                />
                <button
                  type="submit"
                  disabled={telephonyBusy}
                  className="rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                >
                  Add agent
                </button>
              </form>
            </div>
            <div className="max-h-[280px] overflow-auto">
              <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                <thead className="sticky top-0 bg-slate-950/95 text-[9px] uppercase tracking-[0.12em] text-slate-500">
                  <tr>
                    <th className="px-4 py-2 font-medium">Code</th>
                    <th className="px-3 py-2 font-medium">Agent</th>
                    <th className="px-3 py-2 font-medium">Languages</th>
                    <th className="px-3 py-2 font-medium">Load</th>
                    <th className="px-3 py-2 font-medium">Status</th>
                    <th className="px-3 py-2 text-right font-medium">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {agents.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                        No agents yet. Without a pool, calls run without an agent assignment.
                      </td>
                    </tr>
                  ) : (
                    agents.map((agent) => (
                      <tr key={agent.id}>
                        <td className="px-4 py-2 font-mono text-[11px] text-slate-300">{agent.code}</td>
                        <td className="px-3 py-2 text-slate-200">{agent.name}</td>
                        <td className="px-3 py-2 text-slate-400">{agent.language_codes}</td>
                        <td className="px-3 py-2 tabular-nums text-slate-300">
                          {agent.active_calls}/{agent.max_concurrent_calls}
                        </td>
                        <td className="px-3 py-2">
                          <span
                            className={`rounded-full border px-2 py-0.5 text-[9px] font-semibold uppercase ${
                              agent.status === "active"
                                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                                : "border-slate-600 bg-slate-800/60 text-slate-400"
                            }`}
                          >
                            {agent.status}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-right">
                          <button
                            onClick={() => void toggleAgent(agent)}
                            disabled={telephonyBusy}
                            className="rounded-md border border-slate-700 px-2 py-1 text-[10px] text-slate-300 disabled:opacity-40"
                          >
                            {agent.status === "active" ? "Disable" : "Enable"}
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      ) : null}

      {tab === "queue" ? (
        <section className="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div className="rounded-xl border border-slate-800 bg-slate-900/50">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">Call queue</h2>
                <p className="mt-1 text-[11px] text-slate-500">
                  Callable retailers first. DNC records stay suppressed by default. A call opens the
                  browser voice session, not a PSTN line.
                </p>
              </div>
              <span className="rounded-full border border-slate-700 px-2.5 py-1 text-[10px] text-slate-400">
                {queue.length} in queue
              </span>
              <button
                onClick={() => void startQueueRun(queue.map((retailer) => retailer.id))}
                disabled={campaignBusy || queue.length === 0}
                className="rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:bg-slate-700 disabled:text-slate-400"
              >
                {campaignBusy ? "Starting…" : "Start queue run"}
              </button>
            </div>
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 px-4 py-2.5">
              <input
                value={queueSearch}
                onChange={(event) => setQueueSearch(event.target.value)}
                placeholder="Search code, name, city…"
                className="w-56 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-500"
              />
              <select
                value={queueLanguage}
                onChange={(event) => setQueueLanguage(event.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200"
              >
                <option value="all">All languages</option>
                {queueLanguages.map((code) => (
                  <option key={code} value={code}>
                    {languageLabel(code)}
                  </option>
                ))}
              </select>
              <label className="flex items-center gap-2 text-[11px] text-slate-400">
                <input
                  type="checkbox"
                  checked={queueCallableOnly}
                  onChange={(event) => setQueueCallableOnly(event.target.checked)}
                  className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-950"
                />
                Callable only
              </label>
            </div>
            <div className="max-h-[520px] overflow-auto">
              <table className="w-full min-w-[760px] border-collapse text-left text-xs">
                <thead className="sticky top-0 bg-slate-950/95 text-[9px] uppercase tracking-[0.12em] text-slate-500">
                  <tr>
                    <th className="px-4 py-2 font-medium">Code</th>
                    <th className="px-3 py-2 font-medium">Retailer</th>
                    <th className="px-3 py-2 font-medium">Location</th>
                    <th className="px-3 py-2 font-medium">Language</th>
                    <th className="px-3 py-2 font-medium">Status</th>
                    <th className="px-3 py-2 text-right font-medium">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {queue.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                        No retailers match this queue filter.
                      </td>
                    </tr>
                  ) : (
                    queue.map((retailer) => (
                      <tr key={retailer.id} className="hover:bg-slate-800/30">
                        <td className="px-4 py-2 font-mono text-[11px] text-slate-400">
                          {retailer.code}
                        </td>
                        <td className="px-3 py-2 font-medium text-slate-100">{retailer.name}</td>
                        <td className="px-3 py-2 text-slate-400">
                          {retailer.city} · {retailer.state}
                        </td>
                        <td className="px-3 py-2 text-slate-400">{retailer.language_label}</td>
                        <td className="px-3 py-2">
                          {retailer.suppressed ? (
                            <span className="rounded-full border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 text-[9px] font-semibold uppercase text-rose-300">
                              DNC
                            </span>
                          ) : (
                            <StatusBadge status={retailer.verification_status} />
                          )}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {retailer.suppressed ? (
                            <span className="text-[10px] uppercase tracking-wide text-slate-600">
                              Blocked
                            </span>
                          ) : (
                            <Link
                              href={`/?retailer=${encodeURIComponent(retailer.code)}`}
                              className="rounded-md border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-semibold text-cyan-200 hover:bg-cyan-500/20"
                            >
                              Call
                            </Link>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <aside className="space-y-3">
            <div className="rounded-xl border border-slate-800 bg-slate-900/50">
              <div className="flex items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
                <div>
                  <h2 className="text-sm font-semibold text-slate-100">Notifications</h2>
                  <p className="mt-0.5 text-[10px] text-slate-500">
                    Delivered by the outbox consumer from persisted events.
                  </p>
                </div>
                <button
                  onClick={() => void markAllNotificationsRead()}
                  disabled={unreadNotifications === 0}
                  className="rounded-md border border-slate-700 px-2 py-1 text-[10px] text-slate-300 disabled:opacity-40"
                >
                  Mark read
                </button>
              </div>
              <div className="max-h-[460px] divide-y divide-slate-800/80 overflow-auto">
                {notifications.length === 0 ? (
                  <p className="px-4 py-6 text-center text-xs text-slate-500">
                    No notifications yet. Confirmed orders, callbacks, complaints and DNC changes
                    appear here after the consumer runs.
                  </p>
                ) : (
                  notifications.map((item) => (
                    <div key={item.id} className="px-4 py-2.5">
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded-full border px-1.5 py-0.5 text-[8px] font-semibold uppercase ${severityClass(item.severity)}`}
                        >
                          {item.severity}
                        </span>
                        <p className="flex-1 text-[11px] font-medium text-slate-200">
                          {item.title}
                        </p>
                        {!item.is_read ? (
                          <span className="h-1.5 w-1.5 rounded-full bg-cyan-400" />
                        ) : null}
                      </div>
                      <p className="mt-1 text-[11px] leading-5 text-slate-400">{item.body}</p>
                      <p className="mt-0.5 text-[9px] text-slate-600">
                        {timeLabel(item.created_at)}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <h2 className="text-sm font-semibold text-slate-100">Queue safeguards</h2>
              <ul className="mt-2 space-y-1.5 text-[11px] leading-5 text-slate-400">
                <li>• One active call per retailer; a second attempt returns 409.</li>
                <li>• Organisation cap is atomic through a PostgreSQL advisory lock.</li>
                <li>• DNC is checked again when the session starts.</li>
                <li>• Browser session is labelled as not a PSTN call.</li>
              </ul>
            </div>
          </aside>
        </section>
      ) : null}

      {tab === "retailers" ? (
        <section className="mt-4 rounded-xl border border-slate-800 bg-slate-900/50">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-slate-100">Retailer master</h2>
              <span className="text-[11px] text-slate-500">{filtered.length} shown</span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search code, name, city…"
                className="w-56 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 outline-none focus:border-cyan-500"
              />
              <button
                onClick={() => {
                  setCreateForm(EMPTY_FORM);
                  setCreating(true);
                }}
                className="rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
              >
                New retailer
              </button>
            </div>
          </div>
          <div className="max-h-[520px] overflow-auto">
            <table className="w-full min-w-[860px] border-collapse text-left text-xs">
              <thead className="sticky top-0 bg-slate-950/95 text-[9px] uppercase tracking-[0.12em] text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Code</th>
                  <th className="px-3 py-2 font-medium">Retailer</th>
                  <th className="px-3 py-2 font-medium">Location</th>
                  <th className="px-3 py-2 font-medium">Language</th>
                  <th className="px-3 py-2 font-medium">Segment</th>
                  <th className="px-3 py-2 font-medium">Distributor</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">DNC</th>
                  <th className="px-3 py-2 font-medium" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {filtered.map((retailer) => (
                  <tr key={retailer.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-2 font-mono text-[11px] text-slate-400">{retailer.code}</td>
                    <td className="px-3 py-2 font-medium text-slate-100">{retailer.name}</td>
                    <td className="px-3 py-2 text-slate-400">
                      {retailer.city} · {retailer.state}
                    </td>
                    <td className="px-3 py-2 text-slate-400">
                      {retailer.language_label}
                      <span className="ml-1 text-[10px] text-slate-600">{retailer.language_code}</span>
                    </td>
                    <td className="px-3 py-2 text-slate-400">{retailer.segment}</td>
                    <td className="px-3 py-2 font-mono text-[11px] text-slate-400">
                      {retailer.distributor_code ?? "—"}
                    </td>
                    <td className="px-3 py-2">
                      <StatusBadge status={retailer.verification_status} />
                    </td>
                    <td className="px-3 py-2">
                      {retailer.suppressed ? (
                        <span className="rounded-full border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 text-[9px] font-semibold uppercase text-rose-300">
                          DNC
                        </span>
                      ) : (
                        <span className="text-[10px] text-slate-600">callable</span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-right">
                      <button
                        onClick={() => void openEdit(retailer.id)}
                        className="rounded-md border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:border-cyan-500/60 hover:text-cyan-200"
                      >
                        Edit
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {tab === "inbound" ? (
        <section className="mt-4 grid gap-4 lg:grid-cols-[420px_minmax(0,1fr)]">
          <form
            onSubmit={resolveInbound}
            className="rounded-xl border border-slate-800 bg-slate-900/50 p-4"
          >
            <h2 className="text-sm font-semibold text-slate-100">Inbound caller resolution</h2>
            <p className="mt-1 text-[11px] leading-5 text-slate-500">
              In a real call the provider sends the caller&apos;s number (ANI). We match it to a
              contact, then ask the caller to confirm identity. Unknown numbers become a provisional
              retailer after the call, never a silent duplicate.
            </p>
            <div className="mt-3 space-y-3">
              <Field label="Caller number">
                <input
                  value={inbound.phone_e164}
                  onChange={(event) =>
                    setInbound((current) => ({ ...current, phone_e164: event.target.value }))
                  }
                  className={inputClass}
                  placeholder="+919900000001"
                />
              </Field>
              <Field label="Name spoken on the call">
                <input
                  value={inbound.spoken_name}
                  onChange={(event) =>
                    setInbound((current) => ({ ...current, spoken_name: event.target.value }))
                  }
                  className={inputClass}
                  placeholder="e.g. Modern Kirana Store"
                />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="City">
                  <input
                    value={inbound.city}
                    onChange={(event) =>
                      setInbound((current) => ({ ...current, city: event.target.value }))
                    }
                    className={inputClass}
                    placeholder="Lucknow"
                  />
                </Field>
                <Field label="State">
                  <input
                    value={inbound.state}
                    onChange={(event) =>
                      setInbound((current) => ({ ...current, state: event.target.value }))
                    }
                    className={inputClass}
                    placeholder="Uttar Pradesh"
                  />
                </Field>
              </div>
              <Field label="Language heard">
                <select
                  value={inbound.language_code}
                  onChange={(event) =>
                    setInbound((current) => ({ ...current, language_code: event.target.value }))
                  }
                  className={inputClass}
                >
                  {LANGUAGES.map(([code, label]) => (
                    <option key={code} value={code}>
                      {label} ({code})
                    </option>
                  ))}
                </select>
              </Field>
              <label className="flex items-center gap-2 text-xs text-slate-400">
                <input
                  type="checkbox"
                  checked={inbound.create_if_missing}
                  onChange={(event) =>
                    setInbound((current) => ({
                      ...current,
                      create_if_missing: event.target.checked,
                    }))
                  }
                  className="h-4 w-4 rounded border-slate-600 bg-slate-950"
                />
                Create a provisional retailer if no match
              </label>
            </div>
            <button
              type="submit"
              disabled={busy}
              className="mt-4 w-full rounded-lg bg-cyan-500 px-3 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
            >
              {busy ? "Resolving…" : "Resolve caller"}
            </button>
          </form>

          <div className="space-y-3">
            {inboundResult ? (
              <div
                className={`rounded-xl border p-4 ${
                  inboundResult.created
                    ? "border-amber-500/30 bg-amber-500/5"
                    : inboundResult.matched
                      ? "border-emerald-500/30 bg-emerald-500/5"
                      : "border-slate-700 bg-slate-900/50"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-100">
                    {inboundResult.created
                      ? "Provisional retailer created"
                      : inboundResult.matched
                        ? "Retailer recognised"
                        : "No linked record"}
                  </h3>
                  <span className="font-mono text-[10px] text-slate-500">
                    {inboundResult.phone_masked}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-slate-400">
                  Method: <span className="font-mono">{inboundResult.method}</span>
                  {inboundResult.language_mismatch
                    ? " · language differs from the stored preference; do not overwrite without confirmation."
                    : ""}
                </p>
                {inboundResult.retailer ? (
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2">
                    <div>
                      <p className="text-sm font-medium text-slate-100">
                        {inboundResult.retailer.code} · {inboundResult.retailer.name}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {inboundResult.retailer.city}, {inboundResult.retailer.state} ·{" "}
                        {inboundResult.retailer.language_label} ·{" "}
                        {inboundResult.retailer.verification_status}
                      </p>
                    </div>
                    <button
                      onClick={() => void openEdit(inboundResult.retailer!.id)}
                      className="rounded-md border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300 hover:border-cyan-500/60 hover:text-cyan-200"
                    >
                      Open record
                    </button>
                  </div>
                ) : null}
                {inboundResult.candidates.length > 0 ? (
                  <div className="mt-3">
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-amber-300">
                      Possible existing records — review before creating
                    </p>
                    <div className="mt-2 space-y-2">
                      {inboundResult.candidates.map((candidate) => (
                        <div
                          key={candidate.id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2"
                        >
                          <div>
                            <p className="text-xs font-medium text-slate-100">
                              {candidate.code} · {candidate.name}
                            </p>
                            <p className="text-[10px] text-slate-500">
                              {candidate.city}, {candidate.state} · {candidate.language_label}
                            </p>
                          </div>
                          <button
                            onClick={() => void linkCandidate(candidate)}
                            className="rounded-md border border-cyan-500/40 px-2.5 py-1 text-[11px] text-cyan-200 hover:bg-cyan-500/10"
                          >
                            Link this number
                          </button>
                        </div>
                      ))}
                    </div>
                    {inboundResult.needs_confirmation ? (
                      <button
                        onClick={() => void forceCreateInline()}
                        className="mt-2 text-[11px] text-slate-400 underline decoration-slate-600 underline-offset-2 hover:text-slate-200"
                      >
                        None of these — create a new provisional record
                      </button>
                    ) : null}
                  </div>
                ) : null}
              </div>
            ) : (
              <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/30 p-6 text-sm text-slate-500">
                Resolve a caller to see whether the number maps to an existing retailer, or how a
                provisional record would be created.
              </div>
            )}

            <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-[11px] leading-5 text-slate-500">
              <p className="font-semibold uppercase tracking-wide text-slate-400">Identity rules</p>
              <ul className="mt-2 list-disc space-y-1 pl-4">
                <li>ANI identifies the number, not the person. The agent still asks for identity.</li>
                <li>Speech is not trusted as master data; a new record stays provisional until verified.</li>
                <li>One number maps to one retailer in an organisation. Linking an existing record is audited.</li>
                <li>DNC is checked before the agent speaks, not after.</li>
              </ul>
            </div>
          </div>
        </section>
      ) : null}

      {tab === "callbacks" ? (
        <section className="mt-4 rounded-xl border border-slate-800 bg-slate-900/50">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">Callback inbox</h2>
              <p className="mt-1 text-[11px] text-slate-500">
                Recorded from the conversation or by an operator. SLA defaults are prototype
                values, not an operational commitment.
              </p>
            </div>
            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide text-amber-300">
              {openCallbacks} open
            </span>
          </div>
          <div className="max-h-[520px] overflow-auto">
            <table className="w-full min-w-[720px] border-collapse text-left text-xs">
              <thead className="sticky top-0 bg-slate-950/95 text-[9px] uppercase tracking-[0.12em] text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Retailer</th>
                  <th className="px-3 py-2 font-medium">Reason</th>
                  <th className="px-3 py-2 font-medium">Requested for</th>
                  <th className="px-3 py-2 font-medium">Due</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 text-right font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {callbacks.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                      No callback requests recorded.
                    </td>
                  </tr>
                ) : (
                  callbacks.map((callback) => (
                    <tr key={callback.id} className="hover:bg-slate-800/30">
                      <td className="px-4 py-2 text-slate-200">
                        {callback.retailer_code} · {callback.retailer_name}
                      </td>
                      <td className="px-3 py-2 text-slate-400">{callback.reason}</td>
                      <td className="px-3 py-2 text-slate-400">{callback.requested_for ?? "—"}</td>
                      <td className="px-3 py-2 text-slate-400">
                        {callback.due_at ? timeLabel(callback.due_at) : "—"}
                        {callback.is_due ? (
                          <span className="ml-2 rounded-full border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[8px] font-semibold uppercase text-amber-300">
                            due
                          </span>
                        ) : null}
                      </td>
                      <td className="px-3 py-2">
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[9px] font-semibold uppercase ${
                            callback.status === "open" || callback.status === "due"
                              ? "border-amber-500/30 bg-amber-500/10 text-amber-300"
                              : callback.status === "in_progress"
                                ? "border-cyan-500/30 bg-cyan-500/10 text-cyan-300"
                                : "border-slate-600 bg-slate-800/60 text-slate-400"
                          }`}
                        >
                          {callback.status}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right">
                        {callback.status === "open" || callback.status === "due" ? (
                          <Link
                            href={`/?retailer=${encodeURIComponent(callback.retailer_code)}&callback=${callback.id}`}
                            className="mr-2 inline-block rounded-md border border-amber-500/40 px-2 py-1 text-[10px] font-semibold text-amber-200"
                          >
                            Call now
                          </Link>
                        ) : null}
                        {callback.status !== "completed" ? (
                          <button
                            onClick={() => void completeCallback(callback.id)}
                            disabled={telephonyBusy}
                            className="rounded-md border border-slate-700 px-2 py-1 text-[10px] text-slate-300 disabled:opacity-40"
                          >
                            Done
                          </button>
                        ) : null}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {tab === "orders" ? (
        <section className="mt-4 rounded-xl border border-slate-800 bg-slate-900/50">
          <div className="border-b border-slate-800 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-100">Orders</h2>
            <p className="mt-1 text-[11px] text-slate-500">
              Tax stays unresolved until the business provides rates and the inclusive/exclusive
              basis.
            </p>
          </div>
          <div className="max-h-[520px] overflow-auto">
            <table className="w-full min-w-[720px] border-collapse text-left text-xs">
              <thead className="sticky top-0 bg-slate-950/95 text-[9px] uppercase tracking-[0.12em] text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">Order</th>
                  <th className="px-3 py-2 font-medium">Retailer</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">Tax</th>
                  <th className="px-3 py-2 text-right font-medium">Total</th>
                  <th className="px-3 py-2 font-medium">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {orders.map((order) => (
                  <tr key={order.id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-2 font-mono text-[11px] text-slate-300">
                      {order.order_number}
                    </td>
                    <td className="px-3 py-2 text-slate-300">
                      {order.retailer_code} · {order.retailer_name}
                    </td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[9px] font-semibold uppercase ${
                          order.status === "confirmed"
                            ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                            : "border-slate-600 bg-slate-800/60 text-slate-400"
                        }`}
                      >
                        {order.status}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-[10px] uppercase text-rose-300">{order.tax_status}</td>
                    <td className="px-3 py-2 text-right tabular-nums text-slate-200">
                      {formatInr(order.total_inr)}
                    </td>
                    <td className="px-3 py-2 text-slate-500">{timeLabel(order.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {tab === "playbooks" ? (
        <section className="mt-4 grid gap-4 lg:grid-cols-2">
          {[
            {
              title: "Replenishment",
              tag: "Order capture",
              steps: [
                "Confirm identity, then use the verified brief.",
                "Resolve product and pack before quantity.",
                "Add the absolute pack count with set_order_item.",
                "Read the persisted order once, ask for a clear yes, then confirm.",
              ],
            },
            {
              title: "Busy retailer",
              tag: "Follow-up",
              steps: [
                "Do not push an order.",
                "Ask for a convenient time and record a callback.",
                "End politely; the callback appears in the inbox.",
              ],
            },
            {
              title: "Price objection",
              tag: "Objection",
              steps: [
                "Quote only the catalogue billing price and MRP reference.",
                "Never invent a discount or scheme.",
                "Offer a smaller pack or a callback for commercial approval.",
              ],
            },
            {
              title: "Do-not-call request",
              tag: "Compliance",
              steps: [
                "Apologise once and stop selling.",
                "Record suppression with reason retailer_request.",
                "End the call; future sessions are blocked.",
              ],
            },
            {
              title: "Complaint",
              tag: "Escalation",
              steps: [
                "Acknowledge once without admitting fault.",
                "Record the complaint with the retailer's words.",
                "Offer a human follow-up; never invent a resolution.",
              ],
            },
            {
              title: "Unknown inbound caller",
              tag: "Identity",
              steps: [
                "Ask for the store name and city.",
                "Do not disclose purchase history before verification.",
                "Create a provisional record only after duplicate review.",
              ],
            },
          ].map((playbook) => (
            <div
              key={playbook.title}
              className="rounded-xl border border-slate-800 bg-slate-900/50 p-4"
            >
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-100">{playbook.title}</h2>
                <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-cyan-300">
                  {playbook.tag}
                </span>
              </div>
              <ol className="mt-3 space-y-1.5 text-[11px] leading-5 text-slate-400">
                {playbook.steps.map((step, index) => (
                  <li key={step}>
                    <span className="mr-1.5 font-mono text-[10px] text-cyan-300">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    {step}
                  </li>
                ))}
              </ol>
            </div>
          ))}
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 lg:col-span-2">
            <h2 className="text-sm font-semibold text-amber-100">Non-negotiable guardrails</h2>
            <div className="mt-2 grid gap-1.5 text-[11px] leading-5 text-amber-100/80 sm:grid-cols-2">
              <p>• Quantity is sellable packs; a 5-litre pack is quantity 1.</p>
              <p>• A box, carton or case never becomes a pack count.</p>
              <p>• Inventory is a dated distributor snapshot, never live stock.</p>
              <p>• GST status stays unresolved; no rate or tax amount is invented.</p>
              <p>• No distributor name, phone number or price is invented.</p>
              <p>• These playbooks are prototype guidance, not an approved campaign policy.</p>
            </div>
          </div>
        </section>
      ) : null}

      {tab === "compliance" ? (
        <section className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
          <div className="rounded-xl border border-slate-800 bg-slate-900/50">
            <div className="border-b border-slate-800 px-4 py-3">
              <h2 className="text-sm font-semibold text-slate-100">Do-not-call register</h2>
              <p className="mt-1 text-[11px] text-slate-500">
                Active suppression entries block outbound sessions. Removal needs the separate
                permission and an audited reason.
              </p>
            </div>
            <div className="max-h-[520px] overflow-auto">
              <table className="w-full min-w-[620px] border-collapse text-left text-xs">
                <thead className="sticky top-0 bg-slate-950/95 text-[9px] uppercase tracking-[0.12em] text-slate-500">
                  <tr>
                    <th className="px-4 py-2 font-medium">Retailer</th>
                    <th className="px-3 py-2 font-medium">Location</th>
                    <th className="px-3 py-2 font-medium">Reason</th>
                    <th className="px-3 py-2 font-medium">Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {suppressedRetailers.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                        No active suppression entries.
                      </td>
                    </tr>
                  ) : (
                    suppressedRetailers.map((retailer) => (
                      <tr key={retailer.id}>
                        <td className="px-4 py-2 text-slate-200">
                          {retailer.code} · {retailer.name}
                        </td>
                        <td className="px-3 py-2 text-slate-400">
                          {retailer.city} · {retailer.state}
                        </td>
                        <td className="px-3 py-2 text-slate-400">
                          {retailer.suppression_reason ?? "preference flag"}
                        </td>
                        <td className="px-3 py-2 text-slate-500">
                          {retailer.suppression_source ?? "workbook"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
          <aside className="space-y-3">
            {[
              ["PSTN", "Off", "No provider number or account. Browser voice only."],
              ["GST", "Unresolved", "No rate, basis or jurisdiction mapping. Totals exclude tax."],
              ["Recording", "Disabled", "Legal and privacy approval are not in place."],
              ["Consent", "Not implemented", "Quiet hours, frequency caps and consent capture are design only."],
            ].map(([label, value, note]) => (
              <div key={label} className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-500">
                    {label}
                  </p>
                  <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[9px] font-semibold uppercase text-amber-300">
                    {value}
                  </span>
                </div>
                <p className="mt-2 text-[11px] leading-5 text-slate-400">{note}</p>
              </div>
            ))}
          </aside>
        </section>
      ) : null}

      {tab === "data-quality" ? (
        <section className="mt-4 space-y-4">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[
              ["Retailers", retailers.length, "Imported master records"],
              ["Provisional", provisionalCount, "Need operator verification"],
              ["Missing distributor", missingDistributor.length, "Cannot create an order"],
              ["Draft orders", draftOrders, "Not confirmed by the retailer"],
            ].map(([label, value, note]) => (
              <div
                key={String(label)}
                className="rounded-xl border border-slate-800 bg-slate-900/50 px-4 py-3"
              >
                <p className="text-[9px] font-semibold uppercase tracking-[0.12em] text-slate-500">
                  {label}
                </p>
                <p className="mt-1 text-lg font-semibold tabular-nums text-slate-100">{value}</p>
                <p className="mt-1 text-[10px] text-slate-500">{note}</p>
              </div>
            ))}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <h2 className="text-sm font-semibold text-slate-100">Stock and catalogue provenance</h2>
              <div className="mt-3 space-y-2 text-[11px] leading-5 text-slate-400">
                <p>
                  Latest inventory snapshot:{" "}
                  <span className="text-slate-200">
                    {dashboard?.inventory_snapshot?.snapshot_date ?? "none"}
                  </span>{" "}
                  ({dashboard?.inventory_snapshot?.source_kind ?? "unknown source"}). Historical, not
                  live availability.
                </p>
                <p>
                  Product, pack and price records come from the workbook import. Price effective
                  dating is unresolved.
                </p>
                <p>
                  Unmapped retailers cannot create an order; the API returns
                  <span className="font-mono text-[10px] text-slate-300"> distributor_missing</span>.
                </p>
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <h2 className="text-sm font-semibold text-slate-100">Known data gaps</h2>
              <ul className="mt-3 space-y-1.5 text-[11px] leading-5 text-slate-400">
                <li>• Distributor legal names are pending an authoritative source.</li>
                <li>• No live distributor inventory feed or freshness SLA.</li>
                <li>• GST rates and inclusive/exclusive basis are unresolved.</li>
                <li>• Shelf stock is not captured.</li>
                <li>• No production OMS contract; submission is simulated.</li>
                <li>• DNC removal ownership and governance are not signed off.</li>
              </ul>
            </div>
          </div>
        </section>
      ) : null}

      {tab === "audit" ? (
        <section className="mt-4 rounded-xl border border-slate-800 bg-slate-900/50">
          <div className="border-b border-slate-800 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-100">Audit trail</h2>
            <p className="mt-1 text-[11px] text-slate-500">
              Every admin edit, inbound match and DNC change is recorded with actor, time and before/after.
            </p>
          </div>
          <div className="max-h-[520px] divide-y divide-slate-800/80 overflow-auto">
            {audit === null ? (
              <p className="p-4 text-sm text-slate-500">Loading audit events…</p>
            ) : audit.length === 0 ? (
              <p className="p-4 text-sm text-slate-500">No audit events yet.</p>
            ) : (
              audit.map((event) => (
                <div key={event.id} className="px-4 py-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-mono text-[11px] text-cyan-200">{event.action}</p>
                    <span className="text-[10px] text-slate-500">{timeLabel(event.created_at)}</span>
                  </div>
                  <p className="text-[10px] text-slate-500">
                    {event.entity_type}
                    {event.entity_id ? ` · ${event.entity_id.slice(0, 8)}` : ""}
                    {event.actor_user_id ? ` · actor ${event.actor_user_id.slice(0, 8)}` : ""}
                  </p>
                </div>
              ))
            )}
          </div>
        </section>
      ) : null}

      {editing ? (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-slate-950/80 p-4 backdrop-blur-sm">
          <form
            onSubmit={saveEdit}
            className="mx-auto mt-8 w-full max-w-2xl rounded-2xl border border-slate-700 bg-slate-900 p-5 shadow-2xl"
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-400">
                  {editing.code} · {editing.verification_status}
                  {editing.suppressed ? " · DNC" : ""}
                </p>
                <h2 className="mt-1 text-lg font-semibold text-slate-50">{editing.name}</h2>
              </div>
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-400 hover:text-slate-200"
              >
                Close
              </button>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <Field label="Store name">
                <input
                  value={form.name}
                  onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))}
                  className={inputClass}
                />
              </Field>
              <Field label="Language">
                <select
                  value={form.language_code}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, language_code: event.target.value }))
                  }
                  className={inputClass}
                >
                  {LANGUAGES.map(([code, label]) => (
                    <option key={code} value={code}>
                      {label} ({code})
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="City">
                <input
                  value={form.city}
                  onChange={(event) => setForm((current) => ({ ...current, city: event.target.value }))}
                  className={inputClass}
                />
              </Field>
              <Field label="State">
                <input
                  value={form.state}
                  onChange={(event) => setForm((current) => ({ ...current, state: event.target.value }))}
                  className={inputClass}
                />
              </Field>
              <Field label="Outlet type">
                <select
                  value={form.outlet_type}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, outlet_type: event.target.value }))
                  }
                  className={inputClass}
                >
                  {OUTLETS.map((outlet) => (
                    <option key={outlet} value={outlet}>
                      {outlet}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Segment">
                <select
                  value={form.segment}
                  onChange={(event) => setForm((current) => ({ ...current, segment: event.target.value }))}
                  className={inputClass}
                >
                  {SEGMENTS.map((segment) => (
                    <option key={segment} value={segment}>
                      {segment}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Distributor code" hint="Leave blank only when genuinely unmapped.">
                <input
                  value={form.distributor_code}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, distributor_code: event.target.value }))
                  }
                  className={inputClass}
                  placeholder="D001"
                />
              </Field>
              <Field label="Link phone number" hint="E.164. Leave blank to keep the current number.">
                <input
                  value={form.phone_e164}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, phone_e164: event.target.value }))
                  }
                  className={inputClass}
                  placeholder="+919900000001"
                />
              </Field>
              <Field label="Verification">
                <select
                  value={form.verification_status}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, verification_status: event.target.value }))
                  }
                  className={inputClass}
                >
                  <option value="verified">Verified</option>
                  <option value="provisional">Provisional</option>
                </select>
              </Field>
              <Field label="Monthly sales estimate (INR)">
                <input
                  value={form.estimated_monthly_sales_inr}
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      estimated_monthly_sales_inr: event.target.value,
                    }))
                  }
                  className={inputClass}
                  inputMode="numeric"
                />
              </Field>
            </div>

            <label className="mt-3 flex items-center gap-2 text-xs text-slate-400">
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={(event) =>
                  setForm((current) => ({ ...current, is_active: event.target.checked }))
                }
                className="h-4 w-4 rounded border-slate-600 bg-slate-950"
              />
              Active for calling
            </label>

            <div className="mt-4 rounded-lg border border-rose-500/20 bg-rose-500/5 p-3">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-rose-300">
                Do not call
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                Suppression is a separate, audited record. Removing it requires the
                suppression.remove permission and a reason.
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <input
                  value={dncReason}
                  onChange={(event) => setDncReason(event.target.value)}
                  className="min-w-40 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-rose-400"
                  placeholder="Reason (recorded in audit)"
                />
                <button
                  type="button"
                  onClick={() => void applyDnc("suppress")}
                  disabled={busy || editing.suppressed}
                  className="rounded-md border border-rose-500/40 px-2.5 py-1.5 text-[11px] font-medium text-rose-200 hover:bg-rose-500/10 disabled:opacity-40"
                >
                  Suppress
                </button>
                <button
                  type="button"
                  onClick={() => void applyDnc("remove")}
                  disabled={busy || !editing.suppressed}
                  className="rounded-md border border-slate-600 px-2.5 py-1.5 text-[11px] font-medium text-slate-300 hover:bg-slate-800 disabled:opacity-40"
                >
                  Remove suppression
                </button>
              </div>
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3">
              <p className="text-[10px] text-slate-500">
                Authoritative fields (distributor name, GST, price effective date) stay read-only
                until the business source exists.
              </p>
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
              >
                {busy ? "Saving…" : "Save changes"}
              </button>
            </div>
          </form>
        </div>
      ) : null}

      {creating ? (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-slate-950/80 p-4 backdrop-blur-sm">
          <form
            onSubmit={createRetailer}
            className="mx-auto mt-8 w-full max-w-2xl rounded-2xl border border-slate-700 bg-slate-900 p-5 shadow-2xl"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-400">
                  New retailer
                </p>
                <h2 className="mt-1 text-lg font-semibold text-slate-50">Create master record</h2>
              </div>
              <button
                type="button"
                onClick={() => setCreating(false)}
                className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-400 hover:text-slate-200"
              >
                Close
              </button>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <Field label="Store name">
                <input
                  required
                  value={createForm.name}
                  onChange={(event) =>
                    setCreateForm((current) => ({ ...current, name: event.target.value }))
                  }
                  className={inputClass}
                  placeholder="Sharma Traders"
                />
              </Field>
              <Field label="Language">
                <select
                  value={createForm.language_code}
                  onChange={(event) =>
                    setCreateForm((current) => ({ ...current, language_code: event.target.value }))
                  }
                  className={inputClass}
                >
                  {LANGUAGES.map(([code, label]) => (
                    <option key={code} value={code}>
                      {label} ({code})
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="City">
                <input
                  required
                  value={createForm.city}
                  onChange={(event) =>
                    setCreateForm((current) => ({ ...current, city: event.target.value }))
                  }
                  className={inputClass}
                />
              </Field>
              <Field label="State">
                <input
                  required
                  value={createForm.state}
                  onChange={(event) =>
                    setCreateForm((current) => ({ ...current, state: event.target.value }))
                  }
                  className={inputClass}
                />
              </Field>
              <Field label="Outlet type">
                <select
                  value={createForm.outlet_type}
                  onChange={(event) =>
                    setCreateForm((current) => ({ ...current, outlet_type: event.target.value }))
                  }
                  className={inputClass}
                >
                  {OUTLETS.map((outlet) => (
                    <option key={outlet} value={outlet}>
                      {outlet}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Segment">
                <select
                  value={createForm.segment}
                  onChange={(event) =>
                    setCreateForm((current) => ({ ...current, segment: event.target.value }))
                  }
                  className={inputClass}
                >
                  {SEGMENTS.map((segment) => (
                    <option key={segment} value={segment}>
                      {segment}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Distributor code">
                <input
                  value={createForm.distributor_code}
                  onChange={(event) =>
                    setCreateForm((current) => ({
                      ...current,
                      distributor_code: event.target.value,
                    }))
                  }
                  className={inputClass}
                  placeholder="D001"
                />
              </Field>
              <Field label="Phone number" hint="Optional; required for inbound caller matching.">
                <input
                  value={createForm.phone_e164}
                  onChange={(event) =>
                    setCreateForm((current) => ({ ...current, phone_e164: event.target.value }))
                  }
                  className={inputClass}
                  placeholder="+919900000001"
                />
              </Field>
            </div>
            <div className="mt-4 flex justify-end border-t border-slate-800 pt-3">
              <button
                type="submit"
                disabled={busy}
                className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
              >
                {busy ? "Creating…" : "Create retailer"}
              </button>
            </div>
          </form>
        </div>
      ) : null}
    </main>
  );
}
