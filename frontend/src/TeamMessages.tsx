import { FormEvent, useEffect, useRef, useState } from "react";
import { apiRequest } from "./lib/api";

type Channel = "chat" | "announcements";
type Message = {
  id: number;
  channel: Channel;
  author_name: string;
  content: string;
  created_at: string;
};

function MessageChannel({ channel, canPost }: { channel: Channel; canPost: boolean }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [content, setContent] = useState("");
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [olderBusy, setOlderBusy] = useState(false);
  const [hasOlder, setHasOlder] = useState(false);
  const latestId = useRef<number | null>(null);

  useEffect(() => {
    let active = true;
    let initialLoad = true;
    let refreshing = false;
    async function refresh() {
      if (refreshing) return;
      refreshing = true;
      try {
        let latest: Message[];
        do {
          const suffix = latestId.current === null ? "" : `&after_id=${latestId.current}`;
          latest = await apiRequest<Message[]>(`/api/messages?channel=${channel}${suffix}`);
          if (!active) return;
          const batch = latest;
          setMessages((current) => {
            const byId = new Map(current.map((message) => [message.id, message]));
            batch.forEach((message) => byId.set(message.id, message));
            return [...byId.values()].sort((a, b) => a.id - b.id);
          });
          if (initialLoad) {
            setHasOlder(latest.length === 50);
            initialLoad = false;
          }
          if (latest.length) latestId.current = latest[latest.length - 1].id;
        } while (latest.length === 50 && active);
        setLoadError("");
      } catch (caught) {
        if (active) setLoadError(caught instanceof Error ? caught.message : "Could not load messages.");
      } finally {
        refreshing = false;
        if (active) setLoading(false);
      }
    }
    void refresh();
    const timer = window.setInterval(() => void refresh(), 15000);
    return () => { active = false; window.clearInterval(timer); };
  }, [channel]);

  async function loadOlder() {
    if (!messages.length) return;
    setOlderBusy(true);
    setError("");
    try {
      const older = await apiRequest<Message[]>(`/api/messages?channel=${channel}&before_id=${messages[0].id}`);
      setMessages((current) => [...older, ...current]);
      setHasOlder(older.length === 50);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load older messages.");
    } finally {
      setOlderBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!content.trim()) {
      setError("Please enter a message.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const message = await apiRequest<Message>("/api/messages", {
        method: "POST",
        body: JSON.stringify({ channel, content }),
      });
      setMessages((current) => [...current.filter((item) => item.id !== message.id), message].sort((a, b) => a.id - b.id));
      setContent("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not send your message.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="overflow-hidden rounded-xl border border-neutral-200 bg-white">
      {error && <p role="alert" className="m-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {loadError && <p role="alert" className="m-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{loadError}</p>}
      <div className="max-h-[55vh] space-y-3 overflow-y-auto p-4" aria-live="polite">
        {hasOlder && <button type="button" disabled={olderBusy} onClick={() => void loadOlder()} className="text-sm font-semibold text-redcinema-700 disabled:opacity-50">{olderBusy ? "Loading..." : "Load older messages"}</button>}
        {loading ? <p className="text-sm text-neutral-500">Loading messages...</p>
          : messages.length === 0 ? <p className="text-sm text-neutral-500">No messages yet.</p>
            : messages.map((message) => (
              <article key={message.id} className="rounded-lg bg-neutral-50 p-3">
                <div className="flex flex-wrap items-baseline justify-between gap-1">
                  <p className="font-bold text-neutral-900">{message.author_name}</p>
                  <time className="text-xs text-neutral-500" dateTime={message.created_at}>{new Date(message.created_at).toLocaleString()}</time>
                </div>
                <p className="mt-1 whitespace-pre-wrap break-words text-sm text-neutral-700">{message.content}</p>
              </article>
            ))}
      </div>
      {canPost ? (
        <form onSubmit={submit} className="space-y-3 border-t border-neutral-100 p-4">
          <label className="block text-sm font-semibold">
            {channel === "chat" ? "Message the team" : "Post an announcement"}
            <textarea value={content} onChange={(event) => setContent(event.target.value)} maxLength={2000} rows={3} required className="mt-2 block w-full rounded-lg border border-neutral-300 p-3 font-normal" />
          </label>
          <button disabled={busy} className="min-h-10 rounded-lg bg-redcinema-600 px-4 py-2 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-50">{busy ? "Sending..." : "Send"}</button>
        </form>
      ) : <p className="border-t border-neutral-100 p-4 text-sm text-neutral-500">Only managers can post announcements. Everyone can reply in Team chat.</p>}
    </section>
  );
}

export function TeamMessages({ isManager }: { isManager: boolean }) {
  const [channel, setChannel] = useState<Channel>("announcements");
  return (
    <section>
      <div className="mb-5">
        <p className="text-sm font-semibold uppercase tracking-wider text-redcinema-600">Team</p>
        <h1 className="mt-1 text-3xl font-bold">Team messages</h1>
        <p className="mt-1 text-sm text-neutral-500">Messages are visible to everyone on the team and refresh automatically while this page is open.</p>
      </div>
      <div className="mb-4 flex flex-wrap gap-2">
        {([{ value: "announcements", label: "Announcements" }, { value: "chat", label: "Team chat" }] as const).map((item) => (
          <button key={item.value} type="button" aria-pressed={channel === item.value} onClick={() => setChannel(item.value)} className={`min-h-10 rounded-lg px-4 py-2 text-sm font-semibold ${channel === item.value ? "bg-redcinema-600 text-white" : "border border-neutral-300 bg-white text-neutral-700"}`}>{item.label}</button>
        ))}
      </div>
      <MessageChannel key={channel} channel={channel} canPost={isManager || channel === "chat"} />
    </section>
  );
}
