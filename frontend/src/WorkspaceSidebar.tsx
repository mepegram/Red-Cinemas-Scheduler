import { useEffect, useRef, useState } from "react";

type WorkspaceItem<T extends string> = {
  value: T;
  label: string;
};

export function WorkspaceSidebar<T extends string>({
  workspaceLabel,
  username,
  items,
  mobileShortcuts,
  activeSection,
  onSelect,
  onSignOut,
}: {
  workspaceLabel: string;
  username: string;
  items: readonly WorkspaceItem<T>[];
  mobileShortcuts: readonly T[];
  activeSection: T;
  onSelect: (section: T) => void;
  onSignOut: () => void;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const moreButtonRef = useRef<HTMLButtonElement>(null);
  const lastTriggerRef = useRef<HTMLButtonElement | null>(null);
  const firstItemRef = useRef<HTMLButtonElement>(null);
  const drawerRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!mobileOpen) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    firstItemRef.current?.focus();
    const desktop = window.matchMedia("(min-width: 1024px)");
    function closeOnDesktop() {
      if (desktop.matches) setMobileOpen(false);
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMobileOpen(false);
        lastTriggerRef.current?.focus({ preventScroll: true });
      } else if (event.key === "Tab") {
        const buttons = drawerRef.current?.querySelectorAll<HTMLButtonElement>("button:not(:disabled)");
        if (!buttons?.length) return;
        const first = buttons[0];
        const last = buttons[buttons.length - 1];
        if (event.shiftKey && (document.activeElement === first || !drawerRef.current?.contains(document.activeElement))) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && (document.activeElement === last || !drawerRef.current?.contains(document.activeElement))) {
          event.preventDefault();
          first.focus();
        }
      }
    }
    window.addEventListener("keydown", closeOnEscape);
    desktop.addEventListener("change", closeOnDesktop);
    closeOnDesktop();
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", closeOnEscape);
      desktop.removeEventListener("change", closeOnDesktop);
    };
  }, [mobileOpen]);

  function selectSection(section: T) {
    onSelect(section);
    setMobileOpen(false);
    lastTriggerRef.current?.focus({ preventScroll: true });
    window.scrollTo({ top: 0 });
  }

  function closeDrawer() {
    setMobileOpen(false);
    lastTriggerRef.current?.focus({ preventScroll: true });
  }

  const shortcutItems = mobileShortcuts.flatMap((value) => {
    const item = items.find((entry) => entry.value === value);
    return item ? [item] : [];
  });

  return (
    <>
      <header className="sticky top-0 z-30 flex items-center justify-between border-b-2 border-redcinema-600 bg-[#171717] px-4 py-2.5 lg:hidden">
        <div className="flex min-w-0 items-center gap-3">
          <img src="/red-cinemas-logo.png" alt="" className="h-10 w-10 shrink-0 object-contain" />
          <div className="min-w-0">
            <p className="text-sm font-bold text-white">Red Cinemas</p>
            <p className="truncate text-xs font-medium text-neutral-300">{workspaceLabel}</p>
          </div>
        </div>
        <button
          ref={menuButtonRef}
          type="button"
          aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={mobileOpen}
          aria-controls="workspace-sidebar"
          onClick={() => {
            lastTriggerRef.current = menuButtonRef.current;
            setMobileOpen((open) => !open);
          }}
          className="min-h-11 rounded border border-neutral-600 px-4 text-sm font-semibold text-white hover:bg-neutral-800"
        >
          {mobileOpen ? "Close" : "Menu"}
        </button>
      </header>
      <nav aria-label="Phone shortcuts" className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-4 border-t border-neutral-700 bg-[#171717] px-2 lg:hidden" style={{ paddingBottom: "max(0.375rem, env(safe-area-inset-bottom))" }}>
        {shortcutItems.map((item) => {
          const selected = item.value === activeSection;
          return (
            <button
              key={item.value}
              type="button"
              aria-current={selected ? "page" : undefined}
              onClick={() => { onSelect(item.value); setMobileOpen(false); window.scrollTo({ top: 0 }); }}
              className={`flex min-h-14 min-w-0 flex-col items-center justify-center gap-1 border-t-2 px-1 text-[11px] font-semibold leading-tight ${selected ? "border-redcinema-500 text-white" : "border-transparent text-neutral-300"}`}
            >
              <span className="grid h-6 w-10 place-items-center">
                <ShortcutIcon name={item.value} />
              </span>
              <span className="truncate">{item.value === "messages" ? "Messages" : item.label}</span>
            </button>
          );
        })}
        <button
          ref={moreButtonRef}
          type="button"
          aria-label="Open all sections"
          aria-expanded={mobileOpen}
          aria-controls="workspace-sidebar"
          onClick={() => {
            lastTriggerRef.current = moreButtonRef.current;
            setMobileOpen(true);
          }}
          className={`flex min-h-14 flex-col items-center justify-center gap-1 border-t-2 px-1 text-[11px] font-semibold leading-tight ${!shortcutItems.some((item) => item.value === activeSection) ? "border-redcinema-500 text-white" : "border-transparent text-neutral-300"}`}
        >
          <span className="grid h-6 w-10 place-items-center">
            <ShortcutIcon name="more" />
          </span>
          More
        </button>
      </nav>
      {mobileOpen && (
        <button
          type="button"
          aria-label="Close navigation"
          onClick={closeDrawer}
          className="fixed inset-0 z-30 bg-neutral-950/35 lg:hidden"
        />
      )}
      <aside
        ref={drawerRef}
        id="workspace-sidebar"
        aria-label={workspaceLabel}
        role={mobileOpen ? "dialog" : undefined}
        aria-modal={mobileOpen ? true : undefined}
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-neutral-700 bg-[#1c1c1c] p-4 transition-transform lg:border-[#e9e1d7] lg:bg-[#fffdfa] ${
          mobileOpen ? "visible translate-x-0" : "invisible -translate-x-full"
        } lg:visible lg:translate-x-0`}
      >
        <div className="mb-2 flex items-center justify-between lg:hidden">
          <div className="flex items-center gap-3">
            <img src="/red-cinemas-logo.png" alt="Red Cinemas" className="h-14 w-14 rounded-md object-contain" />
            <p className="text-xs font-semibold text-neutral-200">{workspaceLabel}</p>
          </div>
          <button
            type="button"
            onClick={closeDrawer}
            className="min-h-10 rounded border border-neutral-600 px-3 text-sm font-semibold text-white"
          >
            Close
          </button>
        </div>
        <div className="hidden items-center gap-3 px-2 py-3 lg:flex">
          <img src="/red-cinemas-logo.png" alt="Red Cinemas" className="h-16 w-16 rounded-md object-contain" />
          <p className="text-xs font-semibold text-neutral-600">{workspaceLabel}</p>
        </div>
        <p className="mb-2 mt-3 px-3 text-[11px] font-bold uppercase tracking-[0.14em] text-neutral-400">
          Menu
        </p>
        <nav className="flex-1 space-y-1 overflow-y-auto" aria-label={`${workspaceLabel} sections`}>
          {items.map((item, index) => {
            const selected = item.value === activeSection;
            return (
              <button
                key={item.value}
                ref={index === 0 ? firstItemRef : undefined}
                type="button"
                aria-current={selected ? "page" : undefined}
                onClick={() => selectSection(item.value)}
                className={`flex min-h-11 w-full items-center justify-between rounded px-3 text-left text-sm font-semibold lg:rounded-xl ${
                  selected
                    ? "bg-[#481c1c] text-white lg:bg-red-50 lg:text-redcinema-700"
                    : "text-neutral-200 hover:bg-neutral-800 lg:text-neutral-600 lg:hover:bg-[#f6f3ee] lg:hover:text-neutral-950"
                }`}
              >
                {item.label}
                {selected && <span className="h-5 w-1 rounded-full bg-redcinema-600" aria-hidden="true" />}
              </button>
            );
          })}
        </nav>
        <div className="mt-4 border-t border-neutral-700 pt-4 lg:border-[#e9e1d7]">
          <p className="truncate px-3 text-sm font-semibold text-neutral-100 lg:text-neutral-800">{username}</p>
          <button
            type="button"
            onClick={onSignOut}
            className="mt-2 min-h-10 w-full rounded px-3 text-left text-sm font-semibold text-neutral-300 hover:bg-neutral-800 lg:rounded-lg lg:text-neutral-500 lg:hover:bg-[#f6f3ee] lg:hover:text-neutral-900"
          >
            Sign out
          </button>
        </div>
      </aside>
    </>
  );
}

function ShortcutIcon({ name }: { name: string }) {
  const path = name === "messages"
    ? <><path d="M4 5.5h16v11H9l-5 3v-14Z" /><path d="M8 9h8M8 12.5h6" /></>
    : name === "availability"
      ? <><circle cx="12" cy="12" r="8" /><path d="M12 7.5v4.8l3 2" /></>
      : name === "more"
        ? <><path d="M5 7h14M5 12h14M5 17h14" /></>
        : <><rect x="4" y="5.5" width="16" height="14" rx="2" /><path d="M8 3.5v4M16 3.5v4M4 10h16M8 13.5h3M8 16.5h3" /></>;
  return <svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{path}</svg>;
}
