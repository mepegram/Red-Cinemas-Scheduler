import { useEffect, useState } from "react";
import { apiRequest } from "./lib/api";

type PositionKey = "concessions" | "ushers";
type ChecklistType = "opening" | "closing";
type ChecklistTask = {
  key: string;
  text: string;
  repeat_minutes: number | null;
  completed: boolean;
  completed_at: string | null;
};
type EmployeeChecklist = {
  position_key: PositionKey;
  position_name: string;
  checklist_type: ChecklistType;
  tasks: ChecklistTask[];
};
type EmployeeChecklistsResponse = {
  service_date: string;
  shift_types: ChecklistType[];
  checklists: EmployeeChecklist[];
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

function completionTime(value: string): string {
  return new Date(value).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

export function ShiftChecklists() {
  const [serviceDate, setServiceDate] = useState(() => localDateString(new Date()));
  const [checklists, setChecklists] = useState<EmployeeChecklist[]>([]);
  const [position, setPosition] = useState<PositionKey>("concessions");
  const [checklistType, setChecklistType] = useState<ChecklistType>("opening");
  const [shiftTypes, setShiftTypes] = useState<ChecklistType[]>([]);
  const [loading, setLoading] = useState(true);
  const [savingTask, setSavingTask] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    apiRequest<EmployeeChecklistsResponse>(
      `/api/checklists?service_date=${encodeURIComponent(serviceDate)}`,
    )
      .then((response) => {
        if (cancelled) return;
        setChecklists(response.checklists);
        setShiftTypes(response.shift_types);
      })
      .catch((caught) => {
        if (!cancelled) {
          setError(caught instanceof Error ? caught.message : "Could not load your checklist.");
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
  const visibleTypes: ChecklistType[] = shiftTypes.length ? shiftTypes : ["opening", "closing"];
  const selectedType = visibleTypes.includes(checklistType) ? checklistType : visibleTypes[0];
  const activeList = checklists.find(
    (list) => list.position_key === selectedPosition && list.checklist_type === selectedType,
  );
  const completedCount = activeList?.tasks.filter((task) => taskIsComplete(task, now)).length ?? 0;
  const progress = activeList?.tasks.length
    ? Math.round((completedCount / activeList.tasks.length) * 100)
    : 0;

  async function updateTask(list: EmployeeChecklist, task: ChecklistTask) {
    const isComplete = taskIsComplete(task, now);
    const nextCompleted = task.repeat_minutes !== null || !isComplete;
    const requestKey = `${list.position_key}:${list.checklist_type}:${task.key}`;
    setSavingTask(requestKey);
    setError("");
    try {
      const result = await apiRequest<{ completed_at: string | null }>(
        `/api/checklists/${list.position_key}/${list.checklist_type}/${task.key}`,
        {
          method: "PUT",
          body: JSON.stringify({ service_date: serviceDate, completed: nextCompleted }),
        },
      );
      setChecklists((current) =>
        current.map((currentList) =>
          currentList.position_key !== list.position_key
            || currentList.checklist_type !== list.checklist_type
            ? currentList
            : {
                ...currentList,
                tasks: currentList.tasks.map((currentTask) =>
                  currentTask.key !== task.key
                    ? currentTask
                    : {
                        ...currentTask,
                        completed: nextCompleted,
                        completed_at: result.completed_at,
                      },
                ),
              },
        ),
      );
      setNow(Date.now());
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save this checklist item.");
    } finally {
      setSavingTask(null);
    }
  }

  return (
    <section className="mx-auto max-w-3xl space-y-5">
      <header className="rounded-2xl bg-gradient-to-br from-[#3c1716] to-[#771b20] p-5 text-white shadow-sm sm:p-7">
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-red-200">Your shift</p>
        <div className="mt-2 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <h1 className="text-2xl font-bold sm:text-3xl">Shift checklist</h1>
            <p className="mt-1 max-w-lg text-sm leading-relaxed text-red-100">
              Opening or closing tasks are picked from your shift on this date. Your progress saves as you go.
            </p>
          </div>
          <label className="block text-sm font-semibold text-white">
            Shift date
            <input
              aria-label="Checklist date"
              type="date"
              value={serviceDate}
              onChange={(event) => setServiceDate(event.target.value)}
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
          Loading your checklist…
        </div>
      ) : checklists.length === 0 ? null : (
        <>
          {shiftTypes.length === 0 ? (
            <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
              You have no published shift on this date, so pick opening or closing yourself.
            </p>
          ) : (
            <p className="px-1 text-sm font-semibold capitalize text-neutral-700">
              Your shift: {shiftTypes.join(" and ")}
            </p>
          )}
          <div className={`grid gap-2 rounded-2xl border border-[#e9e1d7] bg-white p-2 shadow-sm ${
            availablePositions.length > 1 ? "grid-cols-2" : "grid-cols-1"
          }`}>
            {availablePositions.map((key) => {
              const label = key === "concessions" ? "Concessions" : "Ushers";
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
                  {label}
                </button>
              );
            })}
          </div>

          {visibleTypes.length > 1 && (
          <div className="grid grid-cols-2 gap-2">
            {visibleTypes.map((type) => (
              <button
                key={type}
                type="button"
                aria-pressed={selectedType === type}
                onClick={() => setChecklistType(type)}
                className={`min-h-12 rounded-xl border px-4 py-3 text-sm font-bold capitalize shadow-sm ${
                  selectedType === type
                    ? "border-redcinema-700 bg-redcinema-700 text-white"
                    : "border-[#e9e1d7] bg-white text-neutral-700 hover:bg-neutral-50"
                }`}
              >
                {type} shift
              </button>
            ))}
          </div>
          )}

          {activeList && (
            <>
              <section className="rounded-2xl border border-[#e9e1d7] bg-white p-4 shadow-sm sm:p-5">
                <div className="flex items-end justify-between gap-3">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-wider text-redcinema-700">
                      {activeList.position_name} · {activeList.checklist_type} shift
                    </p>
                    <p className="mt-1 text-lg font-bold text-neutral-900">
                      {completedCount} of {activeList.tasks.length} tasks
                    </p>
                  </div>
                  <p className="text-sm font-bold text-neutral-500">{progress}%</p>
                </div>
                <div
                  className="mt-3 h-2 overflow-hidden rounded-full bg-neutral-100"
                  role="progressbar"
                  aria-label="Checklist progress"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={progress}
                >
                  <div
                    className="h-full rounded-full bg-redcinema-600 transition-[width]"
                    style={{ width: `${progress}%` }}
                  />
                </div>
              </section>

              <ol className="space-y-2">
                {activeList.tasks.map((task, index) => {
                  const complete = taskIsComplete(task, now);
                  const requestKey = `${activeList.position_key}:${activeList.checklist_type}:${task.key}`;
                  return (
                    <li key={task.key}>
                      <button
                        type="button"
                        aria-pressed={complete}
                          aria-label={`${task.repeat_minutes !== null
                            ? complete ? "Log another check" : "Log check"
                            : complete ? "Mark incomplete" : "Mark complete"}: ${task.text}`}
                        disabled={savingTask === requestKey}
                        onClick={() => void updateTask(activeList, task)}
                        className={`flex min-h-[68px] w-full items-start gap-3 rounded-2xl border p-4 text-left shadow-sm transition-colors disabled:opacity-60 ${
                          complete
                            ? "border-green-200 bg-green-50/70"
                            : "border-[#e9e1d7] bg-white hover:border-red-200 hover:bg-red-50/30"
                        }`}
                      >
                        <span
                          aria-hidden="true"
                          className={`mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full border-2 text-xs font-black ${
                            complete
                              ? "border-green-600 bg-green-600 text-white"
                              : "border-neutral-300 text-transparent"
                          }`}
                        >
                          ✓
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className={`block text-sm font-semibold leading-relaxed ${
                            complete ? "text-green-950" : "text-neutral-800"
                          }`}>
                            <span className="mr-1.5 text-xs font-bold text-neutral-400">
                              {String(index + 1).padStart(2, "0")}
                            </span>
                            {task.text}
                          </span>
                          {task.repeat_minutes !== null && (
                            <span className="mt-1 block text-xs font-medium text-neutral-500">
                              Repeat every {task.repeat_minutes} minutes
                              {task.completed_at ? ` · Last checked ${completionTime(task.completed_at)}` : ""}
                            </span>
                          )}
                        </span>
                        {savingTask === requestKey && (
                          <span className="shrink-0 pt-1 text-xs text-neutral-500">Saving…</span>
                        )}
                      </button>
                    </li>
                  );
                })}
              </ol>
              <p className="rounded-xl bg-[#f4eee7] px-4 py-3 text-xs leading-relaxed text-neutral-600">
                If you are unsure about a task or need help, check with another manager.
              </p>
            </>
          )}
        </>
      )}
    </section>
  );
}
