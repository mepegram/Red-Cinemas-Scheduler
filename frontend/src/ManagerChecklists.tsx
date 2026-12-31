import { useEffect, useState } from "react";
import { apiRequest } from "./lib/api";
import { ShiftChecklists } from "./ShiftChecklists";

type PositionKey = "concessions" | "ushers";
type ChecklistType = "opening" | "closing";
type ChecklistTask = {
  key: string;
  text: string;
  repeat_minutes: number | null;
  completed: boolean;
  completed_at: string | null;
};
type TeamChecklist = {
  employee_profile_id: number;
  employee_name: string;
  position_key: PositionKey;
  position_name: string;
  checklist_type: ChecklistType;
  tasks: ChecklistTask[];
};
type TeamChecklistsResponse = {
  service_date: string;
  checklists: TeamChecklist[];
};

function localDateString(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function taskIsComplete(task: ChecklistTask, now: number): boolean {
  if (!task.completed || !task.completed_at) return false;
  if (task.repeat_minutes === null) return true;
  return now - new Date(task.completed_at).getTime() < task.repeat_minutes * 60_000;
}

function checkedTime(value: string): string {
  return new Date(value).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function ManagerChecklists() {
  const [view, setView] = useState<"mine" | "team">("mine");

  return (
    <>
      <div className="mx-auto mb-4 grid max-w-3xl grid-cols-2 gap-2 rounded-2xl border border-[#e9e1d7] bg-white p-2 shadow-sm">
        {(["mine", "team"] as const).map((value) => (
          <button
            key={value}
            type="button"
            aria-pressed={view === value}
            onClick={() => setView(value)}
            className={`min-h-11 rounded-xl px-3 py-2 text-sm font-bold ${
              view === value ? "bg-[#3c1716] text-white" : "text-neutral-600 hover:bg-neutral-50"
            }`}
          >
            {value === "mine" ? "My checklist" : "Manager progress"}
          </button>
        ))}
      </div>
      {view === "mine" ? <ShiftChecklists /> : <TeamChecklists />}
    </>
  );
}

function TeamChecklists() {
  const [serviceDate, setServiceDate] = useState(() => localDateString(new Date()));
  const [checklists, setChecklists] = useState<TeamChecklist[]>([]);
  const [position, setPosition] = useState<PositionKey>("concessions");
  const [checklistType, setChecklistType] = useState<ChecklistType>("opening");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    apiRequest<TeamChecklistsResponse>(
      `/api/checklists/team?service_date=${encodeURIComponent(serviceDate)}`,
    )
      .then((response) => {
        if (!cancelled) setChecklists(response.checklists);
      })
      .catch((caught) => {
        if (!cancelled) {
          setError(caught instanceof Error ? caught.message : "Could not load team checklists.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [serviceDate]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  const availablePositions = Array.from(new Set(checklists.map((list) => list.position_key)));
  const selectedPosition = availablePositions.includes(position)
    ? position
    : availablePositions[0];
  const visibleChecklists = checklists.filter(
    (list) => list.position_key === selectedPosition && list.checklist_type === checklistType,
  );
  const completedCount = visibleChecklists.reduce(
    (total, list) => total + list.tasks.filter((task) => taskIsComplete(task, now)).length,
    0,
  );
  const totalCount = visibleChecklists.reduce((total, list) => total + list.tasks.length, 0);

  return (
    <section className="mx-auto max-w-5xl space-y-5">
      <header className="rounded-2xl bg-gradient-to-br from-[#3c1716] to-[#771b20] p-5 text-white shadow-sm sm:p-7">
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-red-200">Team operations</p>
        <div className="mt-2 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <h1 className="text-2xl font-bold sm:text-3xl">Manager checklist progress</h1>
            <p className="mt-1 max-w-xl text-sm leading-relaxed text-red-100">
              See what each scheduled manager has checked off and when.
            </p>
          </div>
          <label className="block text-sm font-semibold text-white">
            Shift date
            <input
              aria-label="Checklist date"
              type="date"
              value={serviceDate}
              onChange={(event) => {
                if (event.target.value) setServiceDate(event.target.value);
              }}
              className="mt-1.5 min-h-11 w-full rounded-xl border border-white/30 bg-white px-3 py-2 text-neutral-900 sm:w-auto"
            />
          </label>
        </div>
      </header>

      {error && (
        <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </p>
      )}

      {loading ? (
        <div className="rounded-2xl border border-[#e9e1d7] bg-white p-8 text-center text-sm text-neutral-500">
          Loading team checklists…
        </div>
      ) : checklists.length === 0 ? (
        <div className="rounded-2xl border border-[#e9e1d7] bg-white p-6 text-center shadow-sm">
          <h2 className="text-lg font-bold text-neutral-900">No checklists for this date</h2>
          <p className="mt-2 text-sm text-neutral-600">
            Managers appear here once they have a shift on a published schedule.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 rounded-2xl border border-[#e9e1d7] bg-white p-2 shadow-sm">
            {availablePositions.map((key) => {
              const selected = key === selectedPosition;
              return (
                <button
                  key={key}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => setPosition(key)}
                  className={`min-h-11 rounded-xl px-3 py-2 text-sm font-bold ${
                    selected ? "bg-[#3c1716] text-white" : "text-neutral-600 hover:bg-neutral-50"
                  }`}
                >
                  {key === "concessions" ? "Concessions" : "Ushers"}
                </button>
              );
            })}
          </div>

          <div className="grid grid-cols-2 gap-2">
            {(["opening", "closing"] as const).map((type) => (
              <button
                key={type}
                type="button"
                aria-pressed={checklistType === type}
                onClick={() => setChecklistType(type)}
                className={`min-h-12 rounded-xl border px-4 py-3 text-sm font-bold capitalize shadow-sm ${
                  checklistType === type
                    ? "border-redcinema-700 bg-redcinema-700 text-white"
                    : "border-[#e9e1d7] bg-white text-neutral-700 hover:bg-neutral-50"
                }`}
              >
                {type} shift
              </button>
            ))}
          </div>

          <section className="rounded-2xl border border-[#e9e1d7] bg-white p-4 shadow-sm sm:p-5">
            <p className="text-xs font-bold uppercase tracking-wider text-redcinema-700">
              {visibleChecklists.length} {visibleChecklists.length === 1 ? "manager" : "managers"}
            </p>
            <p className="mt-1 text-lg font-bold text-neutral-900">
              {completedCount} of {totalCount} tasks checked
            </p>
          </section>

          {visibleChecklists.length === 0 ? (
            <p className="rounded-2xl border border-[#e9e1d7] bg-white p-6 text-center text-sm text-neutral-500">
              No manager has this checklist on this date.
            </p>
          ) : (
            <div className="space-y-3">
              {visibleChecklists.map((list) => {
                const completed = list.tasks.filter((task) => taskIsComplete(task, now)).length;
                const progress = Math.round((completed / list.tasks.length) * 100);
                return (
                  <details
                    key={`${list.employee_profile_id}:${list.position_key}:${list.checklist_type}`}
                    className="group overflow-hidden rounded-2xl border border-[#e9e1d7] bg-white shadow-sm"
                  >
                    <summary className="cursor-pointer list-none p-4 sm:p-5">
                      <div className="flex items-center justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate font-bold text-neutral-900">{list.employee_name}</p>
                          <p className="mt-1 text-xs font-medium capitalize text-neutral-500">
                            {list.position_name} · {list.checklist_type} shift
                          </p>
                        </div>
                        <span className="shrink-0 rounded-full bg-neutral-100 px-3 py-1.5 text-xs font-bold text-neutral-700">
                          {completed}/{list.tasks.length}
                        </span>
                      </div>
                      <div
                        className="mt-3 h-2 overflow-hidden rounded-full bg-neutral-100"
                        role="progressbar"
                        aria-label={`${list.employee_name} checklist progress`}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={progress}
                      >
                        <div
                          className="h-full rounded-full bg-redcinema-600 transition-[width]"
                          style={{ width: `${progress}%` }}
                        />
                      </div>
                      <p className="mt-2 text-xs font-semibold text-redcinema-700 group-open:hidden">
                        View task timestamps
                      </p>
                    </summary>
                    <ol className="divide-y divide-neutral-100 border-t border-neutral-100 px-4 sm:px-5">
                      {list.tasks.map((task, index) => {
                        const isComplete = taskIsComplete(task, now);
                        return (
                          <li key={task.key} className="flex items-start gap-3 py-3">
                            <span
                              aria-hidden="true"
                              className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full border text-[10px] font-black ${
                                isComplete
                                  ? "border-green-600 bg-green-600 text-white"
                                  : "border-neutral-300 text-transparent"
                              }`}
                            >
                              ✓
                            </span>
                            <div className="min-w-0 flex-1">
                              <p className={`text-sm leading-relaxed ${isComplete ? "font-semibold text-neutral-900" : "text-neutral-600"}`}>
                                <span className="mr-1.5 text-xs font-bold text-neutral-400">
                                  {String(index + 1).padStart(2, "0")}
                                </span>
                                {task.text}
                              </p>
                              <p className={`mt-1 text-xs font-semibold ${
                                task.completed_at ? isComplete ? "text-green-700" : "text-amber-700" : "text-neutral-400"
                              }`}>
                                {task.completed_at
                                  ? `${isComplete ? "Checked off" : "Last checked"} ${checkedTime(task.completed_at)}${!isComplete && task.repeat_minutes !== null ? " · Due again" : ""}`
                                  : "Not checked off"}
                              </p>
                            </div>
                          </li>
                        );
                      })}
                    </ol>
                  </details>
                );
              })}
            </div>
          )}
        </>
      )}
    </section>
  );
}
