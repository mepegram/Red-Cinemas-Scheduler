import { useEffect, useRef, useState } from "react";

type WorkspaceItem<T extends string> = {
  value: T;
  label: string;
};

export function WorkspaceSidebar<T extends string>({
  workspaceLabel,
  username,
  items,
  activeSection,
  onSelect,
  onSignOut,
}: {
  workspaceLabel: string;
  username: string;
  items: readonly WorkspaceItem<T>[];
  activeSection: T;
  onSelect: (section: T) => void;
  onSignOut: () => void;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const firstItemRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!mobileOpen) return;
    firstItemRef.current?.focus();
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMobileOpen(false);
        menuButtonRef.current?.focus();
      }
    }
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [mobileOpen]);

  function selectSection(section: T) {
    onSelect(section);
    setMobileOpen(false);
    menuButtonRef.current?.focus();
  }

  function closeDrawer() {
    setMobileOpen(false);
    menuButtonRef.current?.focus();
  }

  return (
    <>
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-[#e9e1d7] bg-[#fffdfa] px-4 py-3 lg:hidden">
        <div className="flex items-center gap-3">
          <img src="/red-cinemas-logo.png" alt="Red Cinemas" className="h-10 w-10 rounded-md object-contain" />
          <p className="text-xs font-semibold text-neutral-600">{workspaceLabel}</p>
        </div>
        <button
          ref={menuButtonRef}
          type="button"
          aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={mobileOpen}
          aria-controls="workspace-sidebar"
          onClick={() => setMobileOpen((open) => !open)}
          className="min-h-11 rounded-lg border border-[#e9e1d7] bg-white px-4 text-sm font-semibold text-neutral-700"
        >
          {mobileOpen ? "Close" : "Menu"}
        </button>
      </header>
      {mobileOpen && (
        <button
          type="button"
          aria-label="Close navigation"
          onClick={closeDrawer}
          className="fixed inset-0 z-30 bg-neutral-950/35 lg:hidden"
        />
      )}
      <aside
        id="workspace-sidebar"
        aria-label={workspaceLabel}
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-[#e9e1d7] bg-[#fffdfa] p-4 transition-transform ${
          mobileOpen ? "visible translate-x-0" : "invisible -translate-x-full"
        } lg:visible lg:translate-x-0`}
      >
        <div className="mb-2 flex items-center justify-between lg:hidden">
          <div className="flex items-center gap-3">
            <img src="/red-cinemas-logo.png" alt="Red Cinemas" className="h-14 w-14 rounded-md object-contain" />
            <p className="text-xs font-semibold text-neutral-600">{workspaceLabel}</p>
          </div>
          <button
            type="button"
            onClick={closeDrawer}
            className="min-h-10 rounded-lg border border-[#e9e1d7] px-3 text-sm font-semibold text-neutral-700"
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
                className={`flex min-h-11 w-full items-center justify-between rounded-xl px-3 text-left text-sm font-semibold ${
                  selected
                    ? "bg-red-50 text-redcinema-700"
                    : "text-neutral-600 hover:bg-[#f6f3ee] hover:text-neutral-950"
                }`}
              >
                {item.label}
                {selected && <span className="h-5 w-1 rounded-full bg-redcinema-600" aria-hidden="true" />}
              </button>
            );
          })}
        </nav>
        <div className="mt-4 border-t border-[#e9e1d7] pt-4">
          <p className="truncate px-3 text-sm font-semibold text-neutral-800">{username}</p>
          <button
            type="button"
            onClick={onSignOut}
            className="mt-2 min-h-10 w-full rounded-lg px-3 text-left text-sm font-semibold text-neutral-500 hover:bg-[#f6f3ee] hover:text-neutral-900"
          >
            Sign out
          </button>
        </div>
      </aside>
    </>
  );
}
