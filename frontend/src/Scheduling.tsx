import { DragEvent, FormEvent, Fragment, useEffect, useState } from "react";
import { ApiRequestError, apiRequest } from "./lib/api";
import { displayPositionName, formatStatusLabel } from "./lib/presentation";
import { WorkspaceSidebar } from "./WorkspaceSidebar";
import { TeamMessages } from "./TeamMessages";

type Position = { id: number; name: string; active: boolean };
type Employee = {
  id: number;
  first_name: string;
  last_name: string;
  active: boolean;
  has_account?: boolean;
  positions: Position[];
};
type Shift = {
  id: number;
  employee_profile_id: number | null;
  employee_name: string;
  position_id: number;
  position_name: string;
  starts_at: string;
  ends_at: string;
  availability_warning: boolean;
};
type Schedule = {
  id: number;
  week_start: string;
  status: "DRAFT" | "PUBLISHED";
  manager_published: boolean;
  staff_published: boolean;
  shifts: Shift[];
};

function isShiftPublished(schedule: Schedule | null, positionName: string): boolean {
  if (!schedule) return false;
  return positionName.toLowerCase() === "manager" ? schedule.manager_published : schedule.staff_published;
}
type TimeOffRequest = {
  id: number;
  employee_profile_id: number;
  employee_name: string;
  start_date: string;
  end_date: string;
  note: string | null;
  status: "pending" | "approved" | "denied";
};
type ShiftTrade = {
  id: number;
  kind: "offer" | "swap";
  status: "open" | "pending_manager" | "approved" | "denied" | "declined" | "cancelled";
  shift_id: number;
  requester_name: string;
  position_name: string;
  starts_at: string;
  ends_at: string;
  week_start: string;
  trade_shift_id: number | null;
  trade_employee_name: string | null;
  trade_starts_at: string | null;
  trade_ends_at: string | null;
  accepted_by_name: string | null;
  created_at: string;
  can_respond: boolean;
  can_cancel: boolean;
};
type TradeShiftOption = {
  id: number;
  position_name: string;
  starts_at: string;
  ends_at: string;
  week_start: string;
};
type OpenShift = {
  id: number;
  position_name: string;
  starts_at: string;
  ends_at: string;
  week_start: string;
  request_status: string | null;
};
type OpenShiftRequest = {
  id: number;
  shift_id: number;
  employee_profile_id: number;
  employee_name: string;
  position_name: string;
  starts_at: string;
  ends_at: string;
  week_start: string;
  status: string;
  created_at: string;
  availability_warning: boolean;
};
type CalendarDay = {
  service_date: string;
  is_closed: boolean;
  opens_at: string | null;
  closes_at: string | null;
  is_override: boolean;
  holiday_name: string | null;
};
type OperatingHoursRule = {
  weekday: number;
  is_closed: boolean;
  opens_at: string | null;
  closes_at: string | null;
};
type OperatingHoursWeekDay = {
  service_date: string;
  is_override: boolean;
  is_closed: boolean;
  opens_at: string | null;
  closes_at: string | null;
};
type Holiday = {
  id: number;
  holiday_date: string;
  name: string;
  is_default: boolean;
};
type BlackoutDate = {
  id: number;
  blackout_date: string;
  name: string;
};

async function reviewWithAvailability<T>(path: string, status: "approved" | "denied"): Promise<T | null> {
  try {
    return await apiRequest<T>(path, { method: "PATCH", body: JSON.stringify({ status }) });
  } catch (caught) {
    if (!(caught instanceof ApiRequestError) || caught.code !== "availability_warning") throw caught;
    if (!window.confirm(caught.message)) return null;
    return apiRequest<T>(path, {
      method: "PATCH",
      body: JSON.stringify({ status, override_availability: true }),
    });
  }
}

type AvailabilityRule = {
  weekday: number;
  available: boolean;
  start_time: string | null;
  end_time: string | null;
};
type EmployeeScheduleShift = {
  id: number;
  position_name: string;
  starts_at: string;
  ends_at: string;
  coworkers: Array<{
    employee_name: string;
    position_name: string;
    starts_at: string;
    ends_at: string;
  }>;
};

const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const pad = (value: number) => String(value).padStart(2, "0");

function dateString(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function dateFromString(value: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function sundayOf(date: Date): string {
  const sunday = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  sunday.setDate(sunday.getDate() - sunday.getDay());
  return dateString(sunday);
}

function addDays(value: string, days: number): string {
  const date = dateFromString(value);
  date.setDate(date.getDate() + days);
  return dateString(date);
}

export function copyShiftToDay(
  shift: Pick<Shift, "employee_profile_id" | "position_id" | "starts_at" | "ends_at">,
  targetDay: string,
) {
  const sourceDay = shift.starts_at.slice(0, 10);
  const dayOffset = Math.round(
    (dateFromString(targetDay).getTime() - dateFromString(sourceDay).getTime()) / 86400000,
  );
  return {
    employee_profile_id: shift.employee_profile_id,
    position_id: shift.position_id,
    starts_at: `${targetDay}T${shift.starts_at.slice(11)}`,
    ends_at: `${addDays(shift.ends_at.slice(0, 10), dayOffset)}T${shift.ends_at.slice(11)}`,
  };
}

function localDateTimeInput(value: string): string {
  const date = new Date(value);
  return `${dateString(date)}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function displayTime(value: string): string {
  return new Date(value).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function displayDate(value: string): string {
  return dateFromString(value).toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" });
}

function weekDays(weekStart: string): string[] {
  return Array.from({ length: 7 }, (_, index) => addDays(weekStart, index));
}

function weekRange(weekStart: string): string {
  const start = dateFromString(weekStart);
  const end = dateFromString(addDays(weekStart, 6));
  const sameYear = start.getFullYear() === end.getFullYear();
  const startLabel = start.toLocaleDateString([], { month: "short", day: "numeric" });
  const endLabel = end.toLocaleDateString([], {
    month: sameYear ? undefined : "short",
    day: "numeric",
    year: "numeric",
  });
  return `${startLabel} – ${endLabel}`;
}

function monthBounds(value: string): { start: string; end: string } {
  const date = dateFromString(value);
  const start = new Date(date.getFullYear(), date.getMonth(), 1);
  const end = new Date(date.getFullYear(), date.getMonth() + 1, 0);
  return { start: dateString(start), end: dateString(end) };
}

export function moveMonth(value: string, offset: number): string {
  const date = dateFromString(value);
  return dateString(new Date(date.getFullYear(), date.getMonth() + offset, 1));
}

function monthForWeek(weekStart: string): string {
  const today = dateString(new Date());
  return today >= weekStart && today <= addDays(weekStart, 6) ? today : addDays(weekStart, 3);
}

function monthGridDates(value: string): string[] {
  const { start, end } = monthBounds(value);
  const first = sundayOf(dateFromString(start));
  const last = addDays(sundayOf(dateFromString(end)), 6);
  const days: string[] = [];
  for (let day = first; day <= last; day = addDays(day, 1)) days.push(day);
  return days;
}

function monthGridBounds(value: string): { start: string; end: string } {
  const days = monthGridDates(value);
  return { start: days[0], end: days[days.length - 1] };
}

function monthLabel(value: string): string {
  return dateFromString(value).toLocaleDateString([], { month: "long", year: "numeric" });
}

function displayOperatingTime(value: string | null): string {
  if (!value) return "";
  const [hour, minute] = value.split(":").map(Number);
  return new Date(2000, 0, 1, hour, minute).toLocaleTimeString([], {
    hour: "numeric",
    minute: "2-digit",
  });
}

function shiftDurationHours(startsAt: string, endsAt: string): number {
  return (new Date(endsAt).getTime() - new Date(startsAt).getTime()) / 3600000;
}

function displayRosterTime(value: string): string {
  return displayTime(value).replace(" AM", "a").replace(" PM", "p");
}

function shiftCardColors(positionName: string, availabilityWarning: boolean, isOpen: boolean): string {
  if (availabilityWarning) return "border-amber-400 bg-amber-100 text-amber-950";
  if (isOpen) return "border-amber-400 bg-amber-100 text-amber-950";
  switch (positionName.toLowerCase()) {
    case "concessions":
      return "border-orange-300 bg-orange-50 text-orange-950";
    case "ushers":
      return "border-emerald-300 bg-emerald-50 text-emerald-950";
    case "manager":
      return "border-orange-400 bg-orange-100 text-orange-950";
    default:
      return "border-red-300 bg-red-100 text-neutral-900";
  }
}

function phoneShiftCardColors(positionName: string, availabilityWarning: boolean, isOpen: boolean): string {
  if (availabilityWarning || isOpen) return "border-amber-500 bg-amber-50 text-amber-950";
  switch (positionName.toLowerCase()) {
    case "manager":
      return "border-redcinema-700 bg-white text-neutral-900";
    case "concessions":
      return "border-orange-500 bg-white text-neutral-900";
    case "ushers":
      return "border-emerald-600 bg-white text-neutral-900";
    default:
      return "border-neutral-500 bg-white text-neutral-900";
  }
}

function isManagerPosition(positionName: string): boolean {
  return positionName.toLowerCase() === "manager";
}

function managersFirst(
  a: { position_name: string; starts_at: string },
  b: { position_name: string; starts_at: string },
): number {
  return Number(isManagerPosition(b.position_name)) - Number(isManagerPosition(a.position_name))
    || a.starts_at.localeCompare(b.starts_at);
}

function OperatingHoursWeekEditor({
  weekStart,
  onClose,
  onSaved,
}: {
  weekStart: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [days, setDays] = useState<OperatingHoursWeekDay[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest<{ week_start: string; days: OperatingHoursWeekDay[] }>(
      `/api/operating-hours/week?week_start=${weekStart}`,
    )
      .then((result) => setDays(result.days))
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load this week's hours."))
      .finally(() => setLoading(false));
  }, [weekStart]);

  function updateDay(serviceDate: string, patch: Partial<OperatingHoursWeekDay>) {
    setDays((current) => current.map((day) =>
      day.service_date === serviceDate ? { ...day, ...patch } : day,
    ));
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await apiRequest("/api/operating-hours/week", {
        method: "PUT",
        body: JSON.stringify({ week_start: weekStart, days }),
      });
      onSaved();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save this week's hours.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center overflow-y-auto bg-neutral-950/50 p-4">
      <section role="dialog" aria-modal="true" aria-labelledby="hours-heading" className="my-auto max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="hours-heading" className="text-xl font-bold">Operating hours · {weekRange(weekStart)}</h2>
            <p className="mt-1 text-sm text-neutral-500">Use the regular weekly hours or set a one-week holiday/special-hours override.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="rounded-md px-2 py-1 text-xl text-neutral-400 hover:bg-neutral-100">×</button>
        </div>
        {error && <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        {loading ? <p className="py-8 text-center text-sm text-neutral-500">Loading hours...</p> : (
          <form onSubmit={save} className="mt-5">
            <div className="divide-y divide-neutral-100">
              {days.map((day) => {
                const weekday = dateFromString(day.service_date).getDay();
                return (
                  <div key={day.service_date} className="grid items-center gap-3 py-3 sm:grid-cols-[100px_150px_100px_1fr_1fr]">
                    <div>
                      <p className="font-semibold">{WEEKDAYS[weekday]}</p>
                      <p className="text-xs text-neutral-500">{displayDate(day.service_date)}</p>
                    </div>
                    <label className="flex items-center gap-2 text-sm">
                      <input type="checkbox" checked={day.is_override} onChange={(event) => updateDay(day.service_date, { is_override: event.target.checked })} className="accent-red-600" />
                      Special hours
                    </label>
                    {day.is_override ? (
                      <>
                        <label className="flex items-center gap-2 text-sm">
                          <input type="checkbox" checked={day.is_closed} onChange={(event) => updateDay(day.service_date, {
                            is_closed: event.target.checked,
                            opens_at: event.target.checked ? null : day.opens_at || "11:00",
                            closes_at: event.target.checked ? null : day.closes_at || "21:00",
                          })} className="accent-red-600" />
                          Closed
                        </label>
                        {!day.is_closed && <>
                          <label className="text-xs font-semibold text-neutral-500">Opens<input type="time" required value={day.opens_at?.slice(0, 5) || ""} onChange={(event) => updateDay(day.service_date, { opens_at: event.target.value })} className="mt-1 block w-full rounded-md border border-neutral-300 px-2 py-2 text-sm text-neutral-900" /></label>
                          <label className="text-xs font-semibold text-neutral-500">Closes<input type="time" required value={day.closes_at?.slice(0, 5) || ""} onChange={(event) => updateDay(day.service_date, { closes_at: event.target.value })} className="mt-1 block w-full rounded-md border border-neutral-300 px-2 py-2 text-sm text-neutral-900" /></label>
                        </>}
                      </>
                    ) : (
                      <p className="text-sm text-neutral-500 sm:col-span-2">{day.is_closed ? "Regular hours: Closed" : `Regular hours: ${displayOperatingTime(day.opens_at)}–${displayOperatingTime(day.closes_at)}`}</p>
                    )}
                  </div>
                );
              })}
            </div>
            <div className="mt-5 flex justify-end gap-2 border-t border-neutral-100 pt-4">
              <button type="button" onClick={onClose} className="rounded-lg px-4 py-2.5 text-sm font-semibold text-neutral-600 hover:bg-neutral-100">Cancel</button>
              <button disabled={busy || loading} className="rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">{busy ? "Saving..." : "Save hours"}</button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}

function ManagerShiftEditor({
  employees,
  shift,
  weekStart,
  initialDay,
  initialEmployeeId,
  formError,
  onSave,
  onCancel,
}: {
  employees: Employee[];
  shift: Shift | null;
  weekStart: string;
  initialDay: string;
  initialEmployeeId: string;
  formError: string;
  onSave: (draft: {
    employee_profile_id: number | null;
    position_id: number;
    starts_at: string;
    ends_at: string;
  }) => Promise<void>;
  onCancel: () => void;
}) {
  const [employeeId, setEmployeeId] = useState(
    shift ? (shift.employee_profile_id ? String(shift.employee_profile_id) : "open") : initialEmployeeId,
  );
  const initialEmployee = employees.find((employee) => employee.id === Number(employeeId));
  const [positionId, setPositionId] = useState(shift
    ? String(shift.position_id)
    : String(initialEmployee?.positions.find((position) => position.active)?.id || ""));
  const [busy, setBusy] = useState(false);
  const [start, setStart] = useState(shift ? localDateTimeInput(shift.starts_at) : `${initialDay || weekStart}T09:00`);
  const [end, setEnd] = useState(shift ? localDateTimeInput(shift.ends_at) : `${initialDay || weekStart}T17:00`);
  const selectedEmployee = employeeId && employeeId !== "open"
    ? employees.find((employee) => employee.id === Number(employeeId))
    : undefined;
  const allPositions = Array.from(new Map(
    employees.flatMap((employee) => employee.positions)
      .filter((position) => position.active)
      .map((position) => [position.id, position]),
  ).values());
  const availablePositions = selectedEmployee
    ? [
      ...selectedEmployee.positions.filter((position) => position.active),
      ...(shift && shift.employee_profile_id === selectedEmployee.id && !selectedEmployee.positions.some((position) => position.id === shift.position_id && position.active)
        ? [{ id: shift.position_id, name: shift.position_name, active: true }]
        : []),
    ]
    : employeeId === "open"
      ? allPositions.filter((position) => position.name !== "Manager")
      : [];

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await onSave({
        employee_profile_id: form.get("employee_profile_id") === "open"
          ? null
          : Number(form.get("employee_profile_id")),
        position_id: Number(form.get("position_id")),
        starts_at: String(form.get("starts_at")),
        ends_at: String(form.get("ends_at")),
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center overflow-y-auto bg-neutral-950/50 p-4">
      <section role="dialog" aria-modal="true" aria-labelledby="shift-heading" className="my-auto w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between">
          <div>
            <h2 id="shift-heading" className="text-xl font-bold">{shift ? "Edit shift" : "Add shift"}</h2>
            <p className="mt-1 text-sm text-neutral-500">Assign an employee or post an open shift for a position and time.</p>
          </div>
          <button type="button" onClick={onCancel} aria-label="Close" className="rounded-md px-2 py-1 text-xl text-neutral-400 hover:bg-neutral-100">×</button>
        </div>
        <form onSubmit={submit} className="mt-6 space-y-4">
          <label className="block text-sm font-semibold">Employee
            <select
              name="employee_profile_id"
              required
              value={employeeId}
              onChange={(event) => {
                const nextId = event.target.value;
                setEmployeeId(nextId);
                const nextEmployee = nextId && nextId !== "open"
                  ? employees.find((employee) => employee.id === Number(nextId))
                  : undefined;
                const nextPositions = nextEmployee
                  ? nextEmployee.positions.filter((position) => position.active)
                  : nextId === "open"
                    ? allPositions.filter((position) => position.name !== "Manager")
                    : [];
                setPositionId(String(nextPositions[0]?.id || ""));
              }}
              className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal"
            >
              <option value="" disabled>Select an employee or open shift</option>
              <option value="open">Open shift (unassigned)</option>
              {employees.filter((employee) => employee.active).map((employee) => (
                <option key={employee.id} value={employee.id}>{employee.first_name} {employee.last_name}</option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-semibold">Position
            <select
              name="position_id"
              required
              value={positionId}
              onChange={(event) => setPositionId(event.target.value)}
              className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal"
            >
              <option value="" disabled>Select a position</option>
              {availablePositions.map((position) => <option key={position.id} value={position.id}>{displayPositionName(position.name)}</option>)}
            </select>
          </label>
          <label className="block text-sm font-semibold">Start
            <input name="starts_at" type="datetime-local" required value={start} onChange={(event) => {
              const next = event.target.value;
              if (end.slice(0, 10) === start.slice(0, 10) && next.length >= 10) setEnd(`${next.slice(0, 10)}${end.slice(10)}`);
              setStart(next);
            }} className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal" />
          </label>
          <label className="block text-sm font-semibold">End
            <input name="ends_at" type="datetime-local" required value={end} onChange={(event) => setEnd(event.target.value)} className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal" />
          </label>
          {formError && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{formError}</p>}
          <div className="flex justify-end gap-3 border-t border-neutral-100 pt-4">
            <button type="button" onClick={onCancel} className="rounded-lg px-4 py-2.5 text-sm font-semibold text-neutral-600 hover:bg-neutral-100">Cancel</button>
            <button disabled={busy || !employees.length} className="rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">{busy ? "Saving..." : shift ? "Save changes" : "Add shift"}</button>
          </div>
        </form>
      </section>
    </div>
  );
}

export function ManagerScheduling() {
  const [weekStart, setWeekStart] = useState(() => sundayOf(new Date()));
  const [month, setMonth] = useState(() => dateString(new Date()));
  const [viewMode, setViewMode] = useState<"week" | "month">("week");
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const [monthSchedules, setMonthSchedules] = useState<Schedule[]>([]);
  const [calendarDays, setCalendarDays] = useState<CalendarDay[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [editingShift, setEditingShift] = useState<Shift | null>(null);
  const [addingShift, setAddingShift] = useState(false);
  const [shiftPrefill, setShiftPrefill] = useState({ day: "", employeeId: "" });
  const [copyingShift, setCopyingShift] = useState<Shift | null>(null);
  const [busy, setBusy] = useState(false);
  const [copyBusy, setCopyBusy] = useState(false);
  const [publishBusy, setPublishBusy] = useState(false);
  const [showHoursEditor, setShowHoursEditor] = useState(false);
  const [draggedShiftId, setDraggedShiftId] = useState<number | null>(null);
  const [dragTarget, setDragTarget] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    const bounds = viewMode === "month"
      ? monthGridBounds(month)
      : { start: weekStart, end: addDays(weekStart, 6) };
    Promise.all([
      apiRequest<Employee[]>("/api/employees"),
      viewMode === "week" ? apiRequest<Schedule>(`/api/schedules?week_start=${weekStart}`) : Promise.resolve(null),
      apiRequest<CalendarDay[]>(`/api/calendar?start_date=${bounds.start}&end_date=${bounds.end}`),
      viewMode === "month"
        ? apiRequest<Schedule[]>(`/api/schedules/range?start_date=${bounds.start}&end_date=${bounds.end}`)
        : Promise.resolve([] as Schedule[]),
    ])
      .then(([nextEmployees, nextSchedule, nextCalendarDays, nextMonthSchedules]) => {
        if (cancelled) return;
        const activeEmployees = nextEmployees.filter(
          (employee) => employee.active && employee.positions.some((position) => position.active),
        );
        setEmployees(activeEmployees);
        setSchedule(nextSchedule);
        setCalendarDays(nextCalendarDays);
        setMonthSchedules(nextMonthSchedules);
      })
      .catch((caught) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : "Could not load this schedule.");
      })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [weekStart, month, viewMode]);

  async function saveShift(draft: {
    employee_profile_id: number | null;
    position_id: number;
    starts_at: string;
    ends_at: string;
    override_position?: boolean;
  }, shiftToUpdate: Shift | null = editingShift, successNotice?: string, targetSchedule = schedule) {
    if (!targetSchedule) return;
    setError("");
    setNotice("");
    setBusy(true);
    const isEditing = shiftToUpdate !== null;
    const path = isEditing
      ? `/api/schedules/${targetSchedule.id}/shifts/${shiftToUpdate.id}`
      : `/api/schedules/${targetSchedule.id}/shifts`;
    const method = isEditing ? "PUT" : "POST";
    try {
      let result: Shift;
      try {
        result = await apiRequest<Shift>(path, {
          method,
          body: JSON.stringify(draft),
        });
      } catch (caught) {
        if (!(caught instanceof ApiRequestError) || caught.code !== "availability_warning") throw caught;
        if (!window.confirm(caught.message)) return;
        result = await apiRequest<Shift>(path, {
          method,
          body: JSON.stringify({ ...draft, override_availability: true }),
        });
      }
      setSchedule((current) => {
        const target = current?.id === targetSchedule.id ? current : targetSchedule;
        const shifts = isEditing
          ? target.shifts.map((shift) => shift.id === result.id ? result : shift)
          : [...target.shifts, result];
        return { ...target, shifts: shifts.sort((a, b) => a.starts_at.localeCompare(b.starts_at)) };
      });
      setEditingShift(null);
      setAddingShift(false);
      setCopyingShift(null);
      if (targetSchedule.week_start !== weekStart) setWeekStart(targetSchedule.week_start);
      setNotice(successNotice || (isEditing ? "Shift updated." : "Shift added."));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the shift.");
    } finally {
      setBusy(false);
    }
  }

  async function copyShift(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!copyingShift || !schedule) return;
    const form = new FormData(event.currentTarget);
    const targetDay = String(form.get("copy_date"));
    const selectedEmployee = String(form.get("copy_employee"));
    const targetWeek = sundayOf(dateFromString(targetDay));
    setError("");
    setBusy(true);
    try {
      const target = targetWeek === schedule.week_start
        ? schedule
        : await apiRequest<Schedule>(`/api/schedules?week_start=${targetWeek}`);
      if (isShiftPublished(target, copyingShift.position_name)) {
        setError("Unpublish the destination part of the schedule before copying a shift to it.");
        return;
      }
      await saveShift({
        ...copyShiftToDay(copyingShift, targetDay),
        employee_profile_id: selectedEmployee === "open" ? null : Number(selectedEmployee),
        override_position: true,
      }, null, "Shift copied.", target);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load the destination schedule.");
    } finally {
      setBusy(false);
    }
  }

  async function removeShift(shift: Shift) {
    if (!schedule || !window.confirm(`Remove ${shift.employee_name}'s shift?`)) return;
    setError("");
    try {
      await apiRequest<null>(`/api/schedules/${schedule.id}/shifts/${shift.id}`, { method: "DELETE" });
      setSchedule((current) => current
        ? { ...current, shifts: current.shifts.filter((item) => item.id !== shift.id) }
        : current);
      setNotice("Shift removed.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not remove the shift.");
    }
  }

  async function changePublication(publish: boolean, category: "manager" | "staff") {
    if (!schedule) return;
    if (!publish && !window.confirm(`Unpublish the ${category} schedule? Employees will no longer see those shifts.`)) return;
    setPublishBusy(true);
    setError("");
    setNotice("");
    try {
      const nextSchedule = await apiRequest<Schedule>(
        `/api/schedules/${schedule.id}/${publish ? "publish" : "unpublish"}?category=${category}`,
        { method: "POST" },
      );
      setSchedule(nextSchedule);
      setNotice(publish ? `${category === "manager" ? "Manager" : "Staff"} schedule published.` : `${category === "manager" ? "Manager" : "Staff"} schedule moved back to draft.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update the schedule.");
    } finally {
      setPublishBusy(false);
    }
  }

  async function copyToNextWeek() {
    if (!schedule?.shifts.length || schedule.week_start !== weekStart) return;
    const nextWeekStart = addDays(weekStart, 7);
    if (!window.confirm(`Copy all ${schedule.shifts.length} shifts to ${weekRange(nextWeekStart)}? Staff shifts assigned to inactive employees will become open shifts. This only works if next week's schedule is empty.`)) return;
    setCopyBusy(true);
    setError("");
    setNotice("");
    try {
      const path = `/api/schedules/${schedule.id}/copy-next-week`;
      let copied: Schedule;
      try {
        copied = await apiRequest<Schedule>(path, { method: "POST" });
      } catch (caught) {
        if (!(caught instanceof ApiRequestError) || caught.code !== "availability_warning") throw caught;
        if (!window.confirm(caught.message)) return;
        copied = await apiRequest<Schedule>(`${path}?override_availability=true`, { method: "POST" });
      }
      const newOpenShifts = copied.shifts.filter((shift) => shift.employee_profile_id === null).length
        - schedule.shifts.filter((shift) => shift.employee_profile_id === null).length;
      setSchedule(copied);
      setLoading(true);
      setWeekStart(copied.week_start);
      setNotice(`Copied ${copied.shifts.length} shifts to ${weekRange(copied.week_start)}.${newOpenShifts > 0 ? ` ${newOpenShifts} inactive employee shift${newOpenShifts === 1 ? "" : "s"} became open for reassignment.` : ""}`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not copy this schedule.");
    } finally {
      setCopyBusy(false);
    }
  }

  async function dropShiftOnCell(
    event: DragEvent<HTMLDivElement>,
    employeeProfileId: number | null,
    targetDay: string,
  ) {
    event.preventDefault();
    const shiftId = Number(event.dataTransfer.getData("text/plain")) || draggedShiftId;
    const shift = schedule?.shifts.find((item) => item.id === shiftId);
    setDraggedShiftId(null);
    setDragTarget(null);
    if (!schedule || !shift || isShiftPublished(schedule, shift.position_name)) return;

    const sourceDay = shift.starts_at.slice(0, 10);
    if (sourceDay === targetDay && shift.employee_profile_id === employeeProfileId) return;
    const dayOffset = Math.round(
      (dateFromString(targetDay).getTime() - dateFromString(sourceDay).getTime()) / 86400000,
    );
    const draft = {
      employee_profile_id: employeeProfileId,
      position_id: shift.position_id,
      starts_at: `${targetDay}T${shift.starts_at.slice(11, 16)}`,
      ends_at: `${addDays(shift.ends_at.slice(0, 10), dayOffset)}T${shift.ends_at.slice(11, 16)}`,
    };
    await saveShift(draft, shift, "Shift moved.");
  }

  const days = weekDays(weekStart);
  const calendarByDate = new Map(calendarDays.map((day) => [day.service_date, day]));
  const monthDays = monthGridDates(month);
  const currentMonth = monthBounds(month);
  const monthShiftsByDate = new Map<string, Shift[]>();
  for (const monthSchedule of monthSchedules) {
    for (const shift of monthSchedule.shifts) {
      const day = shift.starts_at.slice(0, 10);
      monthShiftsByDate.set(day, [...(monthShiftsByDate.get(day) || []), shift]);
    }
  }
  const scheduledHours = schedule?.shifts.reduce(
    (total, shift) => total + (new Date(shift.ends_at).getTime() - new Date(shift.starts_at).getTime()) / 3600000,
    0,
  ) || 0;
  const monthShifts = monthSchedules.flatMap((monthSchedule) => monthSchedule.shifts);
  const displayedShiftCount = viewMode === "week" ? schedule?.shifts.length || 0 : monthShifts.length;
  const displayedScheduledHours = viewMode === "week"
    ? scheduledHours
    : monthShifts.reduce(
      (total, shift) => total + (new Date(shift.ends_at).getTime() - new Date(shift.starts_at).getTime()) / 3600000,
      0,
    );
  const managerIds = new Set(
    employees
      .filter((employee) => employee.positions.some((position) => position.active && isManagerPosition(position.name)))
      .map((employee) => employee.id),
  );
  const rosterEmployees = [...employees].sort((a, b) =>
    Number(managerIds.has(b.id)) - Number(managerIds.has(a.id))
    || a.last_name.localeCompare(b.last_name) || a.first_name.localeCompare(b.first_name),
  );
  const isManagerShift = (shift: Shift) => isManagerPosition(shift.position_name)
    || (shift.employee_profile_id !== null && managerIds.has(shift.employee_profile_id));
  const byManagerThenTime = (a: Shift, b: Shift) =>
    Number(isManagerShift(b)) - Number(isManagerShift(a)) || a.starts_at.localeCompare(b.starts_at);
  const openShiftsByDate = new Map<string, Shift[]>();
  const employeeShiftsByCell = new Map<string, Shift[]>();
  for (const shift of schedule?.shifts || []) {
    const day = shift.starts_at.slice(0, 10);
    if (shift.employee_profile_id === null) {
      openShiftsByDate.set(day, [...(openShiftsByDate.get(day) || []), shift]);
    } else {
      const cell = `${shift.employee_profile_id}:${day}`;
      employeeShiftsByCell.set(cell, [...(employeeShiftsByCell.get(cell) || []), shift]);
    }
  }
  const rosterGridStyle = { gridTemplateColumns: "130px repeat(7, minmax(80px, 1fr))" };

  function renderRosterShift(shift: Shift, isOpen = false, showEmployeeName = false) {
    const editable = !isShiftPublished(schedule, shift.position_name);
    return (
      <article
        key={shift.id}
        draggable={editable && !showEmployeeName}
        title={editable && !showEmployeeName ? "Drag to another employee or day to move this shift" : undefined}
        onDragStart={(event) => {
          event.dataTransfer.setData("text/plain", String(shift.id));
          event.dataTransfer.effectAllowed = "move";
          setDraggedShiftId(shift.id);
        }}
        onDragEnd={() => { setDraggedShiftId(null); setDragTarget(null); }}
        className={`border-l-[3px] ${showEmployeeName ? "px-3 py-3 text-sm" : "rounded-sm px-1.5 py-1.5 text-[10px] shadow-sm"} leading-tight ${showEmployeeName ? phoneShiftCardColors(shift.position_name, shift.availability_warning, isOpen) : shiftCardColors(shift.position_name, shift.availability_warning, isOpen)} ${editable && !showEmployeeName ? "cursor-grab active:cursor-grabbing" : ""} ${draggedShiftId === shift.id ? "opacity-50" : ""}`}
      >
        {showEmployeeName ? (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-bold">{isOpen ? "Open shift" : shift.employee_name}</p>
              <p className="text-[11px] font-semibold uppercase text-neutral-600">{displayPositionName(shift.position_name)}</p>
            </div>
            <p className="mt-2 text-base font-bold">{displayRosterTime(shift.starts_at)}–{displayRosterTime(shift.ends_at)}</p>
            <p className="mt-1 text-xs">{((new Date(shift.ends_at).getTime() - new Date(shift.starts_at).getTime()) / 3600000).toFixed(2)} hrs</p>
          </>
        ) : (
          <>
            <p className="font-bold">{displayRosterTime(shift.starts_at)}–{displayRosterTime(shift.ends_at)}</p>
            <p className="mt-1 font-semibold uppercase tracking-wide">{displayPositionName(shift.position_name)}</p>
          </>
        )}
        {shift.availability_warning && <p className="mt-1 font-bold">Outside availability</p>}
        <div className="mt-2 flex flex-wrap gap-1 border-t border-current/15 pt-2">
          {editable && <button aria-label={`Edit ${shift.employee_name} ${displayPositionName(shift.position_name)} shift`} onClick={() => { setAddingShift(false); setEditingShift(shift); }} className={`${showEmployeeName ? "min-h-11" : "min-h-9"} rounded px-2 font-semibold hover:bg-white/50 hover:underline`}>Edit</button>}
          <button aria-label={`Copy ${shift.employee_name} ${displayPositionName(shift.position_name)} shift`} onClick={() => { setError(""); setCopyingShift(shift); }} className={`${showEmployeeName ? "min-h-11" : "min-h-9"} rounded px-2 font-semibold hover:bg-white/50 hover:underline`}>Copy</button>
          {editable && <button aria-label={`Remove ${shift.employee_name} ${displayPositionName(shift.position_name)} shift`} onClick={() => void removeShift(shift)} className={`${showEmployeeName ? "min-h-11" : "min-h-9"} rounded px-2 font-semibold opacity-75 hover:bg-white/50 hover:opacity-100 hover:underline`}>Remove</button>}
        </div>
      </article>
    );
  }

  return (
    <section>
      <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="hidden text-sm font-semibold uppercase tracking-wider text-redcinema-600 lg:block">Scheduling</p>
          <h1 className="mt-1 text-[1.7rem] font-bold tracking-tight text-neutral-950 sm:text-3xl">{viewMode === "week" ? "Weekly schedule" : "Monthly schedule"}</h1>
          <p className="mt-1 hidden text-sm text-neutral-500 lg:block lg:text-base">Build shifts, check operating hours and holidays, then publish the week.</p>
        </div>
        <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
          <div className="grid w-full grid-cols-2 rounded border border-neutral-300 bg-white p-1 sm:flex sm:w-auto lg:rounded-xl lg:border-neutral-200">
            {(["week", "month"] as const).map((mode) => (
              <button key={mode} aria-pressed={viewMode === mode} onClick={() => { if (mode === "month" && viewMode !== "month") setMonth(monthForWeek(weekStart)); if (mode === "week" && viewMode !== "week") setWeekStart(sundayOf(dateFromString(month))); setViewMode(mode); }} className={`min-h-10 rounded px-3 py-1.5 text-sm font-semibold capitalize lg:rounded-lg ${viewMode === mode ? "bg-neutral-800 text-white lg:bg-red-50 lg:text-redcinema-700" : "text-neutral-600 hover:bg-neutral-50"}`}>View {mode}</button>
            ))}
          </div>
          <div className="flex w-full min-w-0 items-center gap-1 rounded border border-neutral-300 bg-white p-1 sm:w-auto lg:rounded-xl lg:border-neutral-200">
          <button onClick={() => viewMode === "week" ? setWeekStart(addDays(weekStart, -7)) : setMonth(moveMonth(month, -1))} aria-label={viewMode === "week" ? "Previous week" : "Previous month"} className="min-h-11 min-w-11 rounded-lg text-xl font-semibold text-neutral-600 hover:bg-neutral-50">‹</button>
          <span className="min-w-0 flex-1 text-center text-xs font-bold text-neutral-800 sm:min-w-36 sm:text-sm">{viewMode === "week" ? weekRange(weekStart) : monthLabel(month)}</span>
          <button onClick={() => viewMode === "week" ? setWeekStart(addDays(weekStart, 7)) : setMonth(moveMonth(month, 1))} aria-label={viewMode === "week" ? "Next week" : "Next month"} className="min-h-11 min-w-11 rounded-lg text-xl font-semibold text-neutral-600 hover:bg-neutral-50">›</button>
          <button onClick={() => { setWeekStart(sundayOf(new Date())); setMonth(dateString(new Date())); }} className="min-h-11 rounded bg-neutral-100 px-3 text-xs font-bold text-neutral-700 hover:bg-neutral-200 lg:rounded-lg">Today</button>
          </div>
        </div>
      </div>
      {error && <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="mb-4 rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-800">{notice}</p>}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded border border-neutral-300 bg-white p-4 lg:rounded-xl lg:border-neutral-200">
        <div className="flex flex-wrap items-center gap-4">
          {viewMode === "week" ? (
            <span className="text-xs font-bold text-neutral-700">
              Managers: {schedule?.manager_published ? "Published" : "Draft"} · Staff: {schedule?.staff_published ? "Published" : "Draft"}
            </span>
          ) : <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-bold text-blue-700">Month overview</span>}
          <span className="text-sm text-neutral-600">{displayedShiftCount} shifts</span>
          <span className="text-sm text-neutral-600">{displayedScheduledHours.toFixed(1)} scheduled hours</span>
        </div>
        {viewMode === "week" ? (
          <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:flex-wrap">
            <button onClick={() => setShowHoursEditor(true)} className="min-h-11 rounded-lg border border-neutral-300 px-2 py-2 text-xs font-semibold hover:bg-neutral-50 sm:px-3 sm:text-sm">Edit this week’s hours</button>
            <button disabled={loading || copyBusy || schedule?.week_start !== weekStart || !schedule?.shifts.length} onClick={() => void copyToNextWeek()} className="min-h-11 rounded-lg border border-neutral-300 px-2 py-2 text-xs font-semibold hover:bg-neutral-50 disabled:opacity-50 sm:px-3 sm:text-sm">{copyBusy ? "Copying..." : "Copy to next week"}</button>
            <button disabled={busy || copyBusy || !employees.length || !schedule || (schedule.manager_published && schedule.staff_published)} onClick={() => { setError(""); setShiftPrefill({ day: weekStart, employeeId: "" }); setEditingShift(null); setAddingShift(true); }} className="min-h-11 rounded-lg border border-redcinema-200 px-3 py-2 text-sm font-bold text-redcinema-700 hover:bg-red-50 disabled:opacity-50">+ Add shift</button>
            {(["manager", "staff"] as const).map((category) => {
              const published = category === "manager" ? schedule?.manager_published : schedule?.staff_published;
              const hasShifts = schedule?.shifts.some((shift) => (shift.position_name.toLowerCase() === "manager") === (category === "manager"));
              return <button key={category} disabled={publishBusy || copyBusy || !schedule || (!published && !hasShifts)} onClick={() => void changePublication(!published, category)} className={`min-h-11 rounded-lg px-3 py-2 text-sm font-bold disabled:opacity-50 ${published ? "border border-neutral-300" : "bg-redcinema-600 text-white"}`}>{published ? "Unpublish" : "Publish"} {category === "manager" ? "managers" : "staff"}</button>;
            })}
          </div>
        ) : <p className="text-sm text-neutral-500">Switch to week view to edit shifts, hours or publication.</p>}
      </div>
      {loading ? (
        <div className="rounded-xl border border-neutral-200 bg-white p-10 text-center text-neutral-500">Loading schedule...</div>
      ) : employees.length === 0 && viewMode === "week" ? (
        <div className="rounded-xl border border-neutral-200 bg-white p-10 text-center">
          <h2 className="font-bold">Add employees with positions before scheduling</h2>
          <p className="mt-1 text-sm text-neutral-500">Active employees need at least one position assigned before they can be scheduled.</p>
        </div>
      ) : (
        <div className="pb-2">
          {viewMode === "week" ? (
          <>
          <div className="hidden overflow-x-auto pb-2 lg:block">
          <div className="min-w-[690px] overflow-hidden rounded-lg border border-neutral-200 bg-white shadow-sm">
            <div className="grid" style={rosterGridStyle}>
              <div className="sticky left-0 z-20 border-b border-r border-neutral-200 bg-neutral-50 p-3">
                <p className="text-xs font-bold uppercase tracking-wide text-neutral-700">Employees</p>
                <p className="mt-1 text-[11px] text-neutral-500">{rosterEmployees.length} active</p>
              </div>
              {days.map((day, index) => {
                const calendarDay = calendarByDate.get(day);
                const date = dateFromString(day);
                const isToday = day === dateString(new Date());
                return (
                  <div key={day} className={`min-h-[102px] border-b border-r border-neutral-200 p-3 ${calendarDay?.holiday_name ? "bg-red-50" : isToday ? "bg-sky-50" : "bg-neutral-50"}`}>
                    <p className={`text-[11px] font-bold uppercase tracking-wide ${isToday ? "text-sky-700" : "text-neutral-500"}`}>{isToday ? "Today · " : ""}{WEEKDAYS[index]}</p>
                    <p className="mt-0.5 flex items-baseline gap-1.5 font-bold text-neutral-900">
                      <span className="text-2xl leading-none">{date.getDate()}</span>
                      <span className="text-xs font-medium text-neutral-500">{date.toLocaleDateString([], { month: "short" })}</span>
                    </p>
                    {calendarDay?.holiday_name && <p className="mt-1 truncate text-[10px] font-bold text-red-700" title={calendarDay.holiday_name}>{calendarDay.holiday_name}</p>}
                    <p className="mt-1 text-[10px] font-semibold text-neutral-500">
                      {calendarDay?.is_closed ? "Closed" : calendarDay?.opens_at && calendarDay.closes_at
                        ? `${displayOperatingTime(calendarDay.opens_at)}–${displayOperatingTime(calendarDay.closes_at)}`
                        : "Hours not set"}
                    </p>
                  </div>
                );
              })}
            </div>
            <div className="grid" style={rosterGridStyle}>
              <div className="sticky left-0 z-10 flex items-center border-b border-r border-neutral-200 bg-neutral-50 px-3 py-2">
                <div>
                  <p className="text-xs font-bold text-neutral-800">Open shifts</p>
                  <p className="text-[10px] text-neutral-500">{schedule?.shifts.filter((shift) => shift.employee_profile_id === null).length || 0} unassigned</p>
                </div>
              </div>
              {days.map((day) => {
                const dayShifts = openShiftsByDate.get(day) || [];
                const cell = `open:${day}`;
                return (
                  <div
                    key={day}
                    aria-label={`Open shifts for ${day}`}
                    onDragOver={(event) => {
                      if (draggedShiftId === null) return;
                      event.preventDefault();
                      event.dataTransfer.dropEffect = "move";
                      setDragTarget(cell);
                    }}
                    onDragLeave={() => setDragTarget((current) => current === cell ? null : current)}
                    onDrop={(event) => void dropShiftOnCell(event, null, day)}
                    className={`min-h-14 space-y-1.5 border-b border-r border-neutral-200 p-1.5 ${dragTarget === cell ? "bg-red-50 ring-2 ring-inset ring-redcinema-400" : "bg-neutral-50/70"}`}
                  >
                    {dayShifts.map((shift) => renderRosterShift(shift, true))}
                  </div>
                );
              })}
            </div>
            {rosterEmployees.map((employee, employeeIndex) => (
              <Fragment key={employee.id}>
              {(employeeIndex === 0 || managerIds.has(rosterEmployees[employeeIndex - 1].id) !== managerIds.has(employee.id)) && (
                <p className="border-b border-neutral-200 bg-[#f4eee7] px-3 py-1.5 text-xs font-bold uppercase tracking-wide text-neutral-700">
                  {managerIds.has(employee.id) ? "Managers" : "Staff"}
                </p>
              )}
              <div className="grid" style={rosterGridStyle}>
                <div className="sticky left-0 z-10 flex min-h-[78px] flex-col justify-center border-b border-r border-neutral-200 bg-white px-3 py-2">
                  <p className="text-sm font-bold text-neutral-900">{employee.first_name} {employee.last_name}</p>
                  <p className="mt-1 truncate text-[10px] text-neutral-500" title={employee.positions.map((position) => displayPositionName(position.name)).join(", ")}>
                    {employee.positions.map((position) => displayPositionName(position.name)).join(" · ") || "No position"}
                  </p>
                </div>
                {days.map((day) => {
                  const shifts = employeeShiftsByCell.get(`${employee.id}:${day}`) || [];
                  const calendarDay = calendarByDate.get(day);
                  const cell = `${employee.id}:${day}`;
                  return (
                    <div
                      key={day}
                      aria-label={`${employee.first_name} ${employee.last_name} shifts for ${day}`}
                      onDragOver={(event) => {
                        if (draggedShiftId === null) return;
                        event.preventDefault();
                        event.dataTransfer.dropEffect = "move";
                        setDragTarget(cell);
                      }}
                      onDragLeave={() => setDragTarget((current) => current === cell ? null : current)}
                      onDrop={(event) => void dropShiftOnCell(event, employee.id, day)}
                      className={`min-h-[78px] space-y-1.5 border-b border-r border-neutral-200 p-1.5 ${dragTarget === cell ? "bg-red-50 ring-2 ring-inset ring-redcinema-400" : calendarDay?.holiday_name ? "bg-red-50/30" : "bg-white"}`}
                    >
                      {shifts.map((shift) => renderRosterShift(shift))}
                      {shifts.length === 0 && !isShiftPublished(schedule, managerIds.has(employee.id) ? "Manager" : "Staff") && <button type="button" aria-label={`Add shift for ${employee.first_name} ${employee.last_name} on ${day}`} onClick={() => { setError(""); setShiftPrefill({ day, employeeId: String(employee.id) }); setEditingShift(null); setAddingShift(true); }} className="min-h-11 w-full text-sm text-neutral-500 hover:bg-neutral-100 hover:text-redcinema-700">+</button>}
                    </div>
                  );
                })}
              </div>
              </Fragment>
            ))}
            <div className="grid bg-neutral-50" style={rosterGridStyle}>
              <div className="sticky left-0 z-10 border-r border-neutral-200 bg-neutral-50 px-3 py-2.5">
                <p className="text-xs font-bold uppercase text-neutral-700">Daily totals</p>
              </div>
              {days.map((day) => {
                const dayShifts = (schedule?.shifts || []).filter((shift) => shift.starts_at.slice(0, 10) === day);
                const hours = dayShifts.reduce(
                  (total, shift) => total + (new Date(shift.ends_at).getTime() - new Date(shift.starts_at).getTime()) / 3600000,
                  0,
                );
                return (
                  <div key={day} className="border-r border-neutral-200 px-2 py-2.5 text-center">
                    <p className="text-xs font-bold text-neutral-800">{hours.toFixed(1)} hrs</p>
                    <p className="mt-0.5 text-[10px] text-neutral-500">{dayShifts.length} shifts</p>
                  </div>
                );
              })}
            </div>
            <p className="border-t border-neutral-100 px-3 py-2 text-xs text-neutral-500">
              Drag a shift to another day or employee to move it. Its time and duration stay the same; role, availability and overlap rules are still checked.
            </p>
          </div>
          </div>
          <div className="overflow-hidden rounded border border-neutral-300 bg-white lg:hidden">
            {days.map((day) => {
              const index = dateFromString(day).getDay();
              const calendarDay = calendarByDate.get(day);
              const dayShifts = (schedule?.shifts || [])
                .filter((shift) => shift.starts_at.slice(0, 10) === day)
                .sort(byManagerThenTime);
              const dayHours = dayShifts.reduce(
                (total, shift) => total + (new Date(shift.ends_at).getTime() - new Date(shift.starts_at).getTime()) / 3600000,
                0,
              );
              const date = dateFromString(day);
              const isToday = day === dateString(new Date());
              return (
                <section key={day} className="border-b border-neutral-200 bg-white last:border-b-0">
                  <header className={`${dayShifts.length ? "border-b" : ""} border-l-[3px] px-4 py-3 ${calendarDay?.holiday_name || isToday ? "border-l-redcinema-600 bg-red-50" : "border-l-transparent bg-white"} border-b-neutral-200`}>
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className={`text-xs font-bold uppercase tracking-wide ${isToday ? "text-redcinema-700" : "text-neutral-500"}`}>{isToday ? "Today · " : ""}{WEEKDAYS[index]}</p>
                        <p className="font-bold text-neutral-900">{date.toLocaleDateString([], { month: "long", day: "numeric" })}</p>
                        {calendarDay?.holiday_name && <p className="mt-1 text-sm font-bold text-red-700">{calendarDay.holiday_name}</p>}
                      </div>
                      <div className="max-w-[45%] text-right">
                        <p className="text-xs font-medium text-neutral-500">
                          {calendarDay?.is_closed ? "Closed" : calendarDay?.opens_at && calendarDay.closes_at
                            ? `${displayOperatingTime(calendarDay.opens_at)}–${displayOperatingTime(calendarDay.closes_at)}`
                            : "Hours not set"}
                        </p>
                        {dayShifts.length === 0 && <p className="mt-1 text-xs text-neutral-500">No shifts scheduled</p>}
                        {schedule && !(schedule.manager_published && schedule.staff_published) && <button type="button" onClick={() => { setError(""); setShiftPrefill({ day, employeeId: "" }); setEditingShift(null); setAddingShift(true); }} className="min-h-11 text-xs font-semibold text-redcinema-700">+ Add shift</button>}
                      </div>
                    </div>
                  </header>
                  {dayShifts.length > 0 && <div className="space-y-2 p-2">
                    {dayShifts.map((shift, shiftIndex) => (
                        <Fragment key={shift.id}>
                          {(shiftIndex === 0 || isManagerShift(dayShifts[shiftIndex - 1]) !== isManagerShift(shift)) && (
                            <p className="px-1 text-[11px] font-bold uppercase tracking-wide text-neutral-500">
                              {isManagerShift(shift) ? "Managers" : "Staff"}
                            </p>
                          )}
                          {renderRosterShift(shift, shift.employee_profile_id === null, true)}
                        </Fragment>
                      ))}
                  </div>}
                  {dayShifts.length > 0 && <footer className="border-t border-neutral-200 bg-neutral-50 px-4 py-2 text-right text-sm font-semibold text-neutral-600">{dayShifts.length} shifts · {dayHours.toFixed(1)} hrs</footer>}
                </section>
              );
            })}
            <p className="bg-neutral-50 p-3 text-xs text-neutral-600">Tap Edit on a draft shift to change its employee, date or time. Drag-and-drop is available on larger screens.</p>
          </div>
          </>
          ) : (
            <>
            <div className="hidden overflow-x-auto pb-2 lg:block">
            <div className="min-w-[690px] overflow-hidden rounded-xl border border-neutral-200 bg-white">
              <div className="grid grid-cols-7 border-b border-neutral-200 bg-neutral-50">
                {WEEKDAYS.map((weekday) => <p key={weekday} className="px-2 py-3 text-center text-xs font-bold uppercase text-neutral-500">{weekday}</p>)}
              </div>
              <div className="grid grid-cols-7">
                {monthDays.map((day) => {
                  const calendarDay = calendarByDate.get(day);
                  const dayShifts = [...(monthShiftsByDate.get(day) || [])].sort(byManagerThenTime);
                  const isCurrentMonth = day >= currentMonth.start && day <= currentMonth.end;
                  return (
                    <section key={day} className={`min-h-32 border-b border-r border-neutral-100 p-2 ${calendarDay?.holiday_name ? "bg-red-50/70" : "bg-white"} ${isCurrentMonth ? "" : "opacity-50"}`}>
                      <div className="flex items-start justify-between gap-1">
                        <span className="text-sm font-bold text-neutral-800">{dateFromString(day).getDate()}</span>
                        {calendarDay?.holiday_name && <span className="rounded bg-red-100 px-1.5 py-0.5 text-[9px] font-bold text-red-700">{calendarDay.holiday_name}</span>}
                      </div>
                      <p className="mt-1 text-[10px] font-medium text-neutral-500">
                        {calendarDay?.is_closed ? "Closed" : calendarDay?.opens_at && calendarDay.closes_at
                          ? `${displayOperatingTime(calendarDay.opens_at)}–${displayOperatingTime(calendarDay.closes_at)}`
                          : "Hours not set"}
                      </p>
                      <div className="mt-2 space-y-1">
                        {dayShifts.map((shift) => (
                          <div key={shift.id} className={`rounded px-1.5 py-1 text-[10px] leading-tight ${shift.employee_profile_id === null ? "bg-amber-100 text-amber-900" : "bg-red-100/80 text-neutral-800"}`}>
                            <p className="font-bold">{shift.employee_name || "Open shift"}</p>
                            <p>{displayTime(shift.starts_at)}–{displayTime(shift.ends_at)}</p>
                          </div>
                        ))}
                      </div>
                    </section>
                  );
                })}
              </div>
              <p className="border-t border-neutral-100 p-3 text-xs text-neutral-500">Monthly view is for viewing. Switch to week view to edit shifts or publish a schedule.</p>
            </div>
            </div>
            <div className="space-y-3 lg:hidden">
              {monthDays.filter((day) => day >= currentMonth.start && day <= currentMonth.end).map((day) => {
                const calendarDay = calendarByDate.get(day);
                const dayShifts = [...(monthShiftsByDate.get(day) || [])].sort(byManagerThenTime);
                const dayHours = dayShifts.reduce(
                  (total, shift) => total + (new Date(shift.ends_at).getTime() - new Date(shift.starts_at).getTime()) / 3600000,
                  0,
                );
                return (
                  <section key={day} className={`overflow-hidden rounded-xl border ${calendarDay?.holiday_name ? "border-red-300 bg-red-50/40" : "border-neutral-200 bg-white"}`}>
                    <header className="flex items-start justify-between gap-3 border-b border-neutral-100 px-4 py-3">
                      <div>
                        <p className="text-sm font-bold text-neutral-900">{dateFromString(day).toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" })}</p>
                        {calendarDay?.holiday_name && <p className="mt-1 text-sm font-bold text-red-700">{calendarDay.holiday_name}</p>}
                      </div>
                      <p className="text-right text-xs font-medium text-neutral-500">
                        {calendarDay?.is_closed ? "Closed" : calendarDay?.opens_at && calendarDay.closes_at
                          ? `${displayOperatingTime(calendarDay.opens_at)}–${displayOperatingTime(calendarDay.closes_at)}`
                          : "Hours not set"}
                      </p>
                    </header>
                    {dayShifts.length > 0 ? (
                      <div className="space-y-2 p-3">
                        {dayShifts.map((shift) => (
                          <article key={shift.id} className={`rounded-md border-l-4 px-3 py-3 text-sm leading-tight ${shift.employee_profile_id === null ? "bg-amber-50 text-amber-950 border-amber-400" : "bg-red-50 text-neutral-900 border-red-400"}`}>
                            <p className="font-bold">{shift.employee_name || "Open shift"}</p>
                            <p className="mt-1">{displayRosterTime(shift.starts_at)}–{displayRosterTime(shift.ends_at)} · {displayPositionName(shift.position_name)}</p>
                            <p className="mt-1 text-xs">{((new Date(shift.ends_at).getTime() - new Date(shift.starts_at).getTime()) / 3600000).toFixed(2)} hrs</p>
                          </article>
                        ))}
                      </div>
                    ) : <p className="px-4 py-3 text-sm text-neutral-400">No shifts scheduled</p>}
                    {dayHours > 0 && <footer className="border-t border-neutral-100 px-4 py-2 text-right text-sm font-bold text-neutral-600">{dayHours.toFixed(1)} hrs total</footer>}
                  </section>
                );
              })}
              <p className="text-xs text-neutral-500">Monthly view is for viewing. Switch to week view to edit shifts or publish a schedule.</p>
            </div>
            </>
          )}
        </div>
      )}
      {(addingShift || editingShift) && (
        <ManagerShiftEditor
          employees={employees}
          shift={editingShift}
          weekStart={weekStart}
          initialDay={shiftPrefill.day}
          initialEmployeeId={shiftPrefill.employeeId}
          formError={error}
          onSave={saveShift}
          onCancel={() => { setAddingShift(false); setEditingShift(null); }}
        />
      )}
      {copyingShift && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center overflow-y-auto bg-neutral-950/50 p-4">
          <section role="dialog" aria-modal="true" aria-labelledby="copy-shift-heading" className="my-auto w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <h2 id="copy-shift-heading" className="text-xl font-bold">Copy shift</h2>
            <p className="mt-1 text-sm text-neutral-500">
              Copy {copyingShift.employee_name || "this open shift"} ({displayPositionName(copyingShift.position_name)}, {displayRosterTime(copyingShift.starts_at)}–{displayRosterTime(copyingShift.ends_at)}) to another day.
            </p>
            <form onSubmit={copyShift} className="mt-5 space-y-4">
              <label className="block text-sm font-semibold">Employee
                <select name="copy_employee" required defaultValue={copyingShift.employee_profile_id === null ? "open" : employees.some((employee) => employee.id === copyingShift.employee_profile_id) ? copyingShift.employee_profile_id : ""} className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal">
                  <option value="" disabled>Select an employee</option>
                  {copyingShift.position_name.toLowerCase() !== "manager" && <option value="open">Open shift (unassigned)</option>}
                  {employees.filter((employee) => employee.positions.some((position) => position.active && position.name.toLowerCase() === "manager") === (copyingShift.position_name.toLowerCase() === "manager")).map((employee) => (
                    <option key={employee.id} value={employee.id}>{employee.first_name} {employee.last_name}</option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-semibold">Destination day
                <input name="copy_date" type="date" required defaultValue={addDays(copyingShift.starts_at.slice(0, 10), 1)} className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal" />
              </label>
              {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
              <div className="flex justify-end gap-3 border-t border-neutral-100 pt-4">
                <button type="button" disabled={busy} onClick={() => { setCopyingShift(null); setError(""); }} className="min-h-11 rounded-lg px-4 py-2.5 text-sm font-semibold text-neutral-600 hover:bg-neutral-100">Cancel</button>
                <button disabled={busy} className="min-h-11 rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">{busy ? "Copying..." : "Copy shift"}</button>
              </div>
            </form>
          </section>
        </div>
      )}
      {showHoursEditor && (
        <OperatingHoursWeekEditor
          weekStart={weekStart}
          onClose={() => setShowHoursEditor(false)}
          onSaved={() => {
            setShowHoursEditor(false);
            setError("");
            setNotice("Operating hours for this week were saved.");
            const bounds = viewMode === "week"
              ? { start: weekStart, end: addDays(weekStart, 6) }
              : monthGridBounds(month);
            apiRequest<CalendarDay[]>(`/api/calendar?start_date=${bounds.start}&end_date=${bounds.end}`)
              .then(setCalendarDays)
              .catch((caught) => setError(caught instanceof Error ? caught.message : "Hours saved, but the calendar did not refresh."));
          }}
        />
      )}
    </section>
  );
}

export function ManagerCalendarSettings() {
  const today = new Date();
  const holidayRange = {
    start: `${today.getFullYear()}-01-01`,
    end: `${today.getFullYear() + 1}-12-31`,
  };
  const [rules, setRules] = useState<OperatingHoursRule[]>([]);
  const [holidays, setHolidays] = useState<Holiday[]>([]);
  const [blackoutDates, setBlackoutDates] = useState<BlackoutDate[]>([]);
  const [blackoutMode, setBlackoutMode] = useState<"dates" | "range">("dates");
  const [selectedBlackoutDates, setSelectedBlackoutDates] = useState([""]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest<OperatingHoursRule[]>("/api/operating-hours"),
      apiRequest<Holiday[]>(`/api/holidays?start_date=${holidayRange.start}&end_date=${holidayRange.end}`),
      apiRequest<BlackoutDate[]>("/api/blackout-dates"),
    ])
      .then(([nextRules, nextHolidays, nextBlackoutDates]) => {
        setRules(nextRules.map((rule) => ({
          ...rule,
          opens_at: rule.opens_at?.slice(0, 5) || null,
          closes_at: rule.closes_at?.slice(0, 5) || null,
        })));
        setHolidays(nextHolidays);
        setBlackoutDates(nextBlackoutDates);
      })
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load hours and holidays."))
      .finally(() => setLoading(false));
  }, []);

  function updateRule(weekday: number, patch: Partial<OperatingHoursRule>) {
    setRules((current) => current.map((rule) => rule.weekday === weekday
      ? { ...rule, ...patch }
      : rule));
  }

  async function saveHours(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await apiRequest<OperatingHoursRule[]>("/api/operating-hours", {
        method: "PUT",
        body: JSON.stringify({ rules }),
      });
      setRules(saved.map((rule) => ({
        ...rule,
        opens_at: rule.opens_at?.slice(0, 5) || null,
        closes_at: rule.closes_at?.slice(0, 5) || null,
      })));
      setNotice("Regular operating hours were saved.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save operating hours.");
    } finally {
      setBusy(false);
    }
  }

  async function addHoliday(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    setBusy(true);
    setError("");
    setNotice("");
    const form = new FormData(event.currentTarget);
    try {
      const holiday = await apiRequest<Holiday>("/api/holidays", {
        method: "POST",
        body: JSON.stringify({
          holiday_date: form.get("holiday_date"),
          name: String(form.get("name") || "").trim(),
        }),
      });
      setHolidays((current) => [...current, holiday].sort((a, b) => a.holiday_date.localeCompare(b.holiday_date)));
      formElement.reset();
      setNotice("Holiday added to the schedule.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not add the holiday.");
    } finally {
      setBusy(false);
    }
  }

  async function removeHoliday(holiday: Holiday) {
    setError("");
    try {
      await apiRequest<null>(`/api/holidays/${holiday.id}`, { method: "DELETE" });
      setHolidays((current) => current.filter((item) => item.id !== holiday.id));
      setNotice(`${holiday.name} was removed.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not remove the holiday.");
    }
  }

  async function addBlackoutDate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    setBusy(true);
    setError("");
    setNotice("");
    const form = new FormData(formElement);
    try {
      let dates: string[];
      if (blackoutMode === "range") {
        const start = String(form.get("blackout_start"));
        const end = String(form.get("blackout_end"));
        if (end < start) throw new Error("The end date must be on or after the start date.");
        dates = [];
        for (let day = start; day <= end; day = addDays(day, 1)) {
          dates.push(day);
          if (dates.length > 366) throw new Error("Choose no more than 366 dates at once.");
        }
      } else {
        dates = selectedBlackoutDates;
      }
      if (new Set(dates).size !== dates.length) throw new Error("Choose each date only once.");
      const created = await apiRequest<BlackoutDate[]>("/api/blackout-dates/batch", {
        method: "POST",
        body: JSON.stringify({
          dates,
          name: String(form.get("blackout_name") || "").trim(),
        }),
      });
      setBlackoutDates((current) => [...current, ...created].sort((a, b) =>
        a.blackout_date.localeCompare(b.blackout_date),
      ));
      formElement.reset();
      setSelectedBlackoutDates([""]);
      setNotice(`${created.length} time-off blackout date${created.length === 1 ? "" : "s"} added.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not add the blackout date.");
    } finally {
      setBusy(false);
    }
  }

  async function removeBlackoutDate(blackout: BlackoutDate) {
    setError("");
    setNotice("");
    try {
      await apiRequest<null>(`/api/blackout-dates/${blackout.id}`, { method: "DELETE" });
      setBlackoutDates((current) => current.filter((item) => item.id !== blackout.id));
      setNotice(`${blackout.name} was removed.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not remove the blackout date.");
    }
  }

  return (
    <section className="space-y-6">
      <div>
        <p className="text-sm font-semibold uppercase tracking-wider text-redcinema-600">Schedule settings</p>
        <h1 className="mt-1 text-3xl font-bold">Operating hours & holidays</h1>
        <p className="mt-1 text-neutral-500">Set regular hours, holiday dates and holiday-week exceptions for the schedule.</p>
      </div>
      {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-800">{notice}</p>}
      <section className="rounded-xl border border-neutral-200 bg-white p-5">
        <h2 className="text-xl font-bold">Regular weekly operating hours</h2>
        <p className="mt-1 text-sm text-neutral-500">These repeat weekly unless a manager sets special hours for a particular schedule week.</p>
        {loading ? <p className="mt-5 text-sm text-neutral-500">Loading hours...</p> : (
          <form onSubmit={saveHours} className="mt-4">
            <div className="divide-y divide-neutral-100">
              {rules.map((rule) => (
                <div key={rule.weekday} className="grid items-center gap-3 py-3 sm:grid-cols-[130px_130px_1fr_1fr]">
                  <span className="font-semibold">{WEEKDAYS[rule.weekday]}</span>
                  <label className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={rule.is_closed} onChange={(event) => updateRule(rule.weekday, {
                      is_closed: event.target.checked,
                      opens_at: event.target.checked ? null : "11:00",
                      closes_at: event.target.checked ? null : "21:00",
                    })} className="accent-red-600" />
                    Closed
                  </label>
                  {rule.is_closed ? <span className="text-sm text-neutral-400 sm:col-span-2">Closed all day</span> : <>
                    <label className="text-xs font-semibold text-neutral-500">Opens<input type="time" required value={rule.opens_at || ""} onChange={(event) => updateRule(rule.weekday, { opens_at: event.target.value })} className="mt-1 block w-full rounded-md border border-neutral-300 px-2 py-2 text-sm text-neutral-900" /></label>
                    <label className="text-xs font-semibold text-neutral-500">Closes<input type="time" required value={rule.closes_at || ""} onChange={(event) => updateRule(rule.weekday, { closes_at: event.target.value })} className="mt-1 block w-full rounded-md border border-neutral-300 px-2 py-2 text-sm text-neutral-900" /></label>
                  </>}
                </div>
              ))}
            </div>
            <div className="mt-4 flex justify-end border-t border-neutral-100 pt-4">
              <button disabled={busy || loading} className="rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">{busy ? "Saving..." : "Save regular hours"}</button>
            </div>
          </form>
        )}
      </section>
      <section className="grid gap-5 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <form onSubmit={addHoliday} className="h-fit rounded-xl border border-neutral-200 bg-white p-5">
          <h2 className="text-xl font-bold">Add a holiday</h2>
          <p className="mt-1 text-sm text-neutral-500">Add a date-specific holiday label to the schedule.</p>
          <label className="mt-4 block text-sm font-semibold">Holiday name<input name="name" required maxLength={100} placeholder="e.g. Company event" className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal" /></label>
          <label className="mt-4 block text-sm font-semibold">Date<input name="holiday_date" type="date" required className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal" /></label>
          <button disabled={busy} className="mt-4 w-full rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">Add holiday</button>
        </form>
        <section className="overflow-hidden rounded-xl border border-neutral-200 bg-white">
          <h2 className="border-b border-neutral-100 p-5 text-xl font-bold">General holidays · {today.getFullYear()}–{today.getFullYear() + 1}</h2>
          {loading ? <p className="p-5 text-sm text-neutral-500">Loading holidays...</p>
            : holidays.length === 0 ? <p className="p-5 text-sm text-neutral-500">No holidays in this range.</p>
              : <ul className="max-h-[32rem] divide-y divide-neutral-100 overflow-y-auto">
                {holidays.map((holiday) => (
                  <li key={holiday.id} className="flex items-center justify-between gap-3 p-4">
                    <div><p className="font-semibold">{holiday.name}</p><p className="text-sm text-neutral-500">{displayDate(holiday.holiday_date)}</p></div>
                    {holiday.is_default
                      ? <span className="rounded-full bg-red-50 px-2.5 py-1 text-xs font-semibold text-redcinema-700">General holiday</span>
                      : <button onClick={() => void removeHoliday(holiday)} className="rounded-lg border border-neutral-300 px-3 py-1.5 text-sm font-semibold hover:bg-neutral-50">Remove</button>}
                  </li>
                ))}
              </ul>}
        </section>
      </section>
      <section className="grid gap-5 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <form onSubmit={addBlackoutDate} className="h-fit rounded-xl border border-amber-200 bg-white p-5">
          <h2 className="text-xl font-bold">Add a time-off blackout</h2>
          <p className="mt-1 text-sm leading-relaxed text-neutral-500">
            Employees won’t be able to submit a time-off request that includes this date.
          </p>
          <label className="mt-4 block text-sm font-semibold">
            Reason or event
            <input
              name="blackout_name"
              required
              maxLength={100}
              placeholder="e.g. Opening weekend"
              className="mt-1.5 min-h-11 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal"
            />
          </label>
          <fieldset className="mt-4">
            <legend className="text-sm font-semibold">Dates</legend>
            <div className="mt-2 flex gap-4 text-sm">
              <label><input type="radio" name="blackout_mode" checked={blackoutMode === "dates"} onChange={() => setBlackoutMode("dates")} /> Individual dates</label>
              <label><input type="radio" name="blackout_mode" checked={blackoutMode === "range"} onChange={() => setBlackoutMode("range")} /> Date range</label>
            </div>
            {blackoutMode === "dates" ? <>
              {selectedBlackoutDates.map((day, index) => (
                <div key={index} className="mt-2 flex gap-2">
                  <input aria-label={`Blackout date ${index + 1}`} type="date" required value={day} onChange={(event) => setSelectedBlackoutDates((current) => current.map((value, i) => i === index ? event.target.value : value))} className="min-h-11 min-w-0 flex-1 rounded-lg border border-neutral-300 px-3 py-2.5" />
                  {selectedBlackoutDates.length > 1 && <button type="button" aria-label={`Remove blackout date ${index + 1}`} onClick={() => setSelectedBlackoutDates((current) => current.filter((_, i) => i !== index))} className="min-h-11 px-2 text-sm font-semibold">Remove</button>}
                </div>
              ))}
              <button type="button" onClick={() => setSelectedBlackoutDates((current) => [...current, ""])} className="mt-2 min-h-11 text-sm font-semibold text-redcinema-700">+ Add another date</button>
            </> : <div className="mt-2 grid gap-2 sm:grid-cols-2">
              <label className="text-sm">Start date<input name="blackout_start" type="date" required className="mt-1 min-h-11 w-full rounded-lg border border-neutral-300 px-3 py-2.5" /></label>
              <label className="text-sm">End date<input name="blackout_end" type="date" required className="mt-1 min-h-11 w-full rounded-lg border border-neutral-300 px-3 py-2.5" /></label>
            </div>}
          </fieldset>
          <button disabled={busy} className="mt-4 min-h-11 w-full rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">
            {busy ? "Saving..." : "Add blackout date"}
          </button>
        </form>
        <section className="overflow-hidden rounded-xl border border-amber-200 bg-white">
          <h2 className="border-b border-neutral-100 p-5 text-xl font-bold">Time-off blackout dates</h2>
          {loading ? <p className="p-5 text-sm text-neutral-500">Loading blackout dates...</p>
            : blackoutDates.length === 0
              ? <p className="p-5 text-sm text-neutral-500">No blackout dates have been set.</p>
              : <ul className="max-h-[32rem] divide-y divide-neutral-100 overflow-y-auto">
                {blackoutDates.map((blackout) => (
                  <li key={blackout.id} className="flex items-center justify-between gap-3 p-4">
                    <div className="min-w-0">
                      <p className="truncate font-semibold">{blackout.name}</p>
                      <p className="text-sm text-neutral-500">{displayDate(blackout.blackout_date)}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void removeBlackoutDate(blackout)}
                      className="min-h-10 shrink-0 rounded-lg border border-neutral-300 px-3 py-1.5 text-sm font-semibold hover:bg-neutral-50"
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>}
        </section>
      </section>
    </section>
  );
}

export function ManagerTimeOffRequests() {
  const [requests, setRequests] = useState<TimeOffRequest[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function loadRequests() {
    const result = await apiRequest<TimeOffRequest[]>("/api/time-off");
    setRequests(result);
  }

  useEffect(() => {
    loadRequests()
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load requests."))
      .finally(() => setLoading(false));
  }, []);

  async function review(request: TimeOffRequest, status: "approved" | "denied") {
    setError("");
    try {
      const updated = await apiRequest<TimeOffRequest>(`/api/time-off/${request.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      setRequests((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not review this request.");
    }
  }

  async function remove(request: TimeOffRequest) {
    if (!window.confirm(`Delete ${request.employee_name}'s time-off request?`)) return;
    setError("");
    try {
      await apiRequest<null>(`/api/time-off/${request.id}`, { method: "DELETE" });
      setRequests((current) => current.filter((item) => item.id !== request.id));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not delete this request.");
    }
  }

  const pendingCount = requests.filter((request) => request.status === "pending").length;
  return (
    <section>
      <div className="mb-6">
        <p className="text-sm font-semibold uppercase tracking-wider text-redcinema-600">Team</p>
        <h1 className="mt-1 text-3xl font-bold">Time-off requests</h1>
        <p className="mt-1 text-neutral-500">{pendingCount} pending request{pendingCount === 1 ? "" : "s"} to review.</p>
      </div>
      {error && <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      <section className="divide-y divide-neutral-100 overflow-hidden rounded-xl border border-neutral-200 bg-white">
        {loading ? <p className="p-6 text-sm text-neutral-500">Loading requests...</p>
          : requests.length === 0 ? <p className="p-8 text-center text-sm text-neutral-500">No time-off requests yet.</p>
            : requests.map((request) => (
              <article key={request.id} className="flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
                <div>
                  <p className="font-bold">{request.employee_name}</p>
                  <p className="mt-1 text-sm text-neutral-600">{displayDate(request.start_date)} – {displayDate(request.end_date)}</p>
                  {request.note && <p className="mt-1 text-sm text-neutral-500">{request.note}</p>}
                </div>
                <div className="flex flex-wrap items-center gap-3">
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${request.status === "approved" ? "bg-green-50 text-green-700" : request.status === "denied" ? "bg-neutral-100 text-neutral-600" : "bg-amber-50 text-amber-800"}`}>{formatStatusLabel(request.status)}</span>
                  {request.status === "pending" && (
                    <>
                      <button onClick={() => void review(request, "denied")} className="rounded-lg border border-neutral-300 px-3 py-2 text-sm font-semibold hover:bg-neutral-50">Deny</button>
                      <button onClick={() => void review(request, "approved")} className="rounded-lg bg-redcinema-600 px-3 py-2 text-sm font-bold text-white hover:bg-redcinema-700">Approve</button>
                    </>
                  )}
                  <button onClick={() => void remove(request)} className="rounded-lg px-3 py-2 text-sm font-semibold text-red-700 hover:bg-red-50">Delete</button>
                </div>
              </article>
            ))}
      </section>
    </section>
  );
}

export function ManagerShiftTradeRequests() {
  const [requests, setRequests] = useState<ShiftTrade[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [workingId, setWorkingId] = useState<number | null>(null);

  useEffect(() => {
    apiRequest<ShiftTrade[]>("/api/shift-trades")
      .then(setRequests)
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load shift trades."))
      .finally(() => setLoading(false));
  }, []);

  async function review(request: ShiftTrade, status: "approved" | "denied") {
    setWorkingId(request.id);
    setError("");
    try {
      const updated = await reviewWithAvailability<ShiftTrade>(`/api/shift-trades/${request.id}`, status);
      if (!updated) return;
      setRequests((current) => current.filter((item) => item.id !== updated.id));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not review this shift trade.");
    } finally {
      setWorkingId(null);
    }
  }

  return (
    <section>
      <div className="mb-6">
        <p className="text-sm font-semibold uppercase tracking-wider text-redcinema-600">Team</p>
        <h1 className="mt-1 text-3xl font-bold">Shift-trade approvals</h1>
        <p className="mt-1 text-neutral-500">Review employee offers and swaps before assignments change.</p>
      </div>
      {error && <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      <section className="divide-y divide-neutral-100 overflow-hidden rounded-xl border border-neutral-200 bg-white">
        {loading ? <p className="p-6 text-sm text-neutral-500">Loading requests...</p>
          : requests.length === 0 ? <p className="p-8 text-center text-sm text-neutral-500">No shift trades are waiting for approval.</p>
            : requests.map((request) => (
              <article key={request.id} className="flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
                <div>
                  <p className="font-bold">{request.requester_name} {request.kind === "offer" ? `offered a shift to ${request.accepted_by_name || "a coworker"}` : `proposed a shift swap with ${request.accepted_by_name || "a coworker"}`}</p>
                  <p className="mt-1 text-sm text-neutral-600">{displayDate(request.starts_at.slice(0, 10))} · {displayTime(request.starts_at)}–{displayTime(request.ends_at)} · {displayPositionName(request.position_name)}</p>
                  {request.kind === "swap" && request.trade_starts_at && <p className="mt-1 text-sm text-neutral-500">Swap for {request.trade_employee_name || request.accepted_by_name}'s {displayDate(request.trade_starts_at.slice(0, 10))} shift, {displayTime(request.trade_starts_at)}–{displayTime(request.trade_ends_at || request.trade_starts_at)}.</p>}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button disabled={workingId === request.id} onClick={() => void review(request, "denied")} className="rounded-lg border border-neutral-300 px-3 py-2 text-sm font-semibold hover:bg-neutral-50 disabled:opacity-50">Deny</button>
                  <button disabled={workingId === request.id} onClick={() => void review(request, "approved")} className="rounded-lg bg-redcinema-600 px-3 py-2 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-50">Approve</button>
                </div>
              </article>
            ))}
      </section>
    </section>
  );
}

export function ManagerOpenShiftRequests() {
  const [requests, setRequests] = useState<OpenShiftRequest[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [workingId, setWorkingId] = useState<number | null>(null);

  useEffect(() => {
    apiRequest<OpenShiftRequest[]>("/api/open-shift-requests")
      .then(setRequests)
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load open-shift requests."))
      .finally(() => setLoading(false));
  }, []);

  async function review(request: OpenShiftRequest, status: "approved" | "denied") {
    setWorkingId(request.id);
    setError("");
    try {
      const updated = await reviewWithAvailability<OpenShiftRequest>(`/api/open-shift-requests/${request.id}`, status);
      if (!updated) return;
      setRequests((current) => current.filter((item) => item.id !== request.id));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not review this open-shift request.");
    } finally {
      setWorkingId(null);
    }
  }

  return (
    <section>
      <div className="mb-6">
        <p className="text-sm font-semibold uppercase tracking-wider text-redcinema-600">Team</p>
        <h1 className="mt-1 text-3xl font-bold">Open-shift requests</h1>
        <p className="mt-1 text-neutral-500">Approve one eligible employee to fill each open Concessions or Usher shift.</p>
      </div>
      {error && <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      <section className="divide-y divide-neutral-100 overflow-hidden rounded-xl border border-neutral-200 bg-white">
        {loading ? <p className="p-6 text-sm text-neutral-500">Loading requests...</p>
          : requests.length === 0 ? <p className="p-8 text-center text-sm text-neutral-500">No open-shift requests are waiting for approval.</p>
            : requests.map((request) => (
              <article key={request.id} className="flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
                <div>
                  <p className="font-bold">{request.employee_name} requested a {displayPositionName(request.position_name)} shift</p>
                  <p className="mt-1 text-sm text-neutral-600">{displayDate(request.starts_at.slice(0, 10))} · {displayTime(request.starts_at)}–{displayTime(request.ends_at)}</p>
                  {request.availability_warning && <p className="mt-1 text-sm font-semibold text-amber-700">Outside the employee’s stated availability</p>}
                </div>
                <div className="flex items-center gap-2">
                  <button disabled={workingId === request.id} onClick={() => void review(request, "denied")} className="rounded-lg border border-neutral-300 px-3 py-2 text-sm font-semibold hover:bg-neutral-50 disabled:opacity-50">Deny</button>
                  <button disabled={workingId === request.id} onClick={() => void review(request, "approved")} className="rounded-lg bg-redcinema-600 px-3 py-2 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-50">Approve</button>
                </div>
              </article>
            ))}
      </section>
    </section>
  );
}

export function ManagerAvailabilityRequests() {
  const [requests, setRequests] = useState<Array<{ id: number; employee_profile_id: number; employee_name: string; requested_at: string; version: number; rules: AvailabilityRule[] }>>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiRequest<typeof requests>("/api/availability-requests")
      .then(setRequests)
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load availability requests."))
      .finally(() => setLoading(false));
  }, []);

  async function review(request: typeof requests[number], status: "approved" | "denied") {
    setBusy(request.employee_profile_id);
    setError("");
    try {
      await apiRequest<null>(`/api/availability-requests/${request.employee_profile_id}`, { method: "PATCH", body: JSON.stringify({ status, request_id: request.id, version: request.version }) });
      setRequests((current) => current.filter((item) => item.employee_profile_id !== request.employee_profile_id));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not review availability.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section>
      <h1 className="text-2xl font-bold">Availability requests</h1>
      <p className="mt-1 text-sm text-neutral-500">Review changes requested after three availability changes in a month.</p>
      {error && <p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-red-700">{error}</p>}
      <div className="mt-4 space-y-3">
        {loading ? <p>Loading requests...</p> : requests.length === 0 ? <p className="text-neutral-500">No availability requests are waiting for approval.</p> : requests.map((request) => (
          <article key={request.employee_profile_id} className="rounded-lg border border-neutral-200 bg-white p-4">
            <h2 className="font-bold">{request.employee_name}</h2>
            <p className="text-xs text-neutral-500">Requested {new Date(request.requested_at).toLocaleString()}</p>
            <ul className="mt-3 space-y-1 text-sm">
              {request.rules.map((rule) => <li key={rule.weekday}><strong>{WEEKDAYS[rule.weekday]}:</strong> {!rule.available ? "Unavailable" : rule.start_time && rule.end_time ? `${displayOperatingTime(rule.start_time)}–${displayOperatingTime(rule.end_time)}` : "Any time"}</li>)}
            </ul>
            <div className="mt-4 flex gap-2">
              <button disabled={busy !== null} onClick={() => void review(request, "denied")} className="min-h-11 rounded-lg border border-neutral-300 px-4 font-semibold disabled:opacity-50">Deny</button>
              <button disabled={busy !== null} onClick={() => void review(request, "approved")} className="min-h-11 rounded-lg bg-redcinema-600 px-4 font-bold text-white disabled:opacity-50">Approve</button>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

export function EmployeeAvailability() {
  const [rules, setRules] = useState<AvailabilityRule[]>(WEEKDAYS.map((_, weekday) => ({
    weekday,
    available: false,
    start_time: "09:00",
    end_time: "17:00",
  })));
  const [configured, setConfigured] = useState(false);
  const [pending, setPending] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    apiRequest<{ configured: boolean; rules: AvailabilityRule[]; pending: boolean }>("/api/me/availability")
      .then((result) => {
        setConfigured(result.configured);
        setPending(result.pending);
        if (result.configured) {
          setRules(result.rules.map((rule) => ({
            ...rule,
            start_time: rule.start_time?.slice(0, 5) || (rule.available ? null : "09:00"),
            end_time: rule.end_time?.slice(0, 5) || (rule.available ? null : "17:00"),
          })));
        }
      })
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load availability."));
  }, []);

  function updateRule(weekday: number, patch: Partial<AvailabilityRule>) {
    setRules((current) => current.map((rule) => rule.weekday === weekday ? { ...rule, ...patch } : rule));
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await apiRequest<{ configured: boolean; rules: AvailabilityRule[]; pending: boolean }>("/api/me/availability", {
        method: "PUT",
        body: JSON.stringify({ rules }),
      });
      setConfigured(saved.configured);
      setPending(saved.pending);
      setNotice(saved.pending ? "Your request is waiting for manager approval. Your current availability stays in effect." : "Your weekly availability has been saved.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save availability.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded border border-neutral-300 bg-white p-4 sm:p-6 lg:rounded-2xl lg:border-[#e9e1d7] lg:shadow-sm">
      <h2 className="text-2xl font-bold tracking-tight">Weekly availability</h2>
      <p className="mt-1 text-sm text-neutral-500">Choose when you are normally available. Managers may override availability when building the schedule.</p>
      {pending && <p className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">An availability change is awaiting manager approval. You can submit a replacement request; saving your current availability cancels it.</p>}
      {!configured && <p className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">Availability is not set yet. Days left unchecked will be treated as unavailable after you save.</p>}
      {error && <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="mt-4 rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-800">{notice}</p>}
      <form onSubmit={save} className="mt-5">
        <div className="divide-y divide-neutral-100">
          {rules.map((rule) => (
            <div key={rule.weekday} className="grid grid-cols-2 items-center gap-x-3 gap-y-1 py-3 sm:grid-cols-[130px_130px_160px_1fr_1fr] sm:gap-3">
              <span className="font-semibold">{WEEKDAYS[rule.weekday]}</span>
              <label className="flex min-h-11 items-center gap-2 text-sm">
                <input type="checkbox" checked={rule.available} onChange={(event) => updateRule(rule.weekday, { available: event.target.checked })} className="h-5 w-5 accent-red-600" />
                Available
              </label>
              {rule.available ? (
                <>
                  <label className="col-span-2 flex min-h-11 items-center gap-2 text-sm sm:col-span-1">
                    <input
                      type="checkbox"
                      checked={rule.start_time === null && rule.end_time === null}
                      onChange={(event) => updateRule(rule.weekday, event.target.checked
                        ? { start_time: null, end_time: null }
                        : { start_time: "09:00", end_time: "17:00" })}
                      className="h-5 w-5 accent-red-600"
                    />
                    Open (any time)
                  </label>
                  {rule.start_time === null && rule.end_time === null ? (
                    <span className="col-span-2 text-sm text-neutral-500">Available all day</span>
                  ) : (
                    <>
                      <label className="min-w-0 text-xs font-semibold text-neutral-500">From<input aria-label={`${WEEKDAYS[rule.weekday]} available from`} type="time" required value={rule.start_time || ""} onChange={(event) => updateRule(rule.weekday, { start_time: event.target.value })} className="mt-1 block w-full min-w-0 rounded-md border border-neutral-300 px-2 py-2 text-sm text-neutral-900" /></label>
                      <label className="min-w-0 text-xs font-semibold text-neutral-500">Until<input aria-label={`${WEEKDAYS[rule.weekday]} available until`} type="time" required value={rule.end_time || ""} onChange={(event) => updateRule(rule.weekday, { end_time: event.target.value })} className="mt-1 block w-full min-w-0 rounded-md border border-neutral-300 px-2 py-2 text-sm text-neutral-900" /></label>
                    </>
                  )}
                </>
              ) : <span className="col-span-2 text-sm text-neutral-500 sm:col-span-3">Unavailable</span>}
            </div>
          ))}
        </div>
        <div className="mt-5 flex justify-end border-t border-neutral-100 pt-4">
          <button disabled={busy} className="min-h-11 w-full rounded-xl bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60 sm:w-auto">{busy ? "Saving..." : "Save availability"}</button>
        </div>
      </form>
    </section>
  );
}

function EmployeeTimeOff() {
  const [requests, setRequests] = useState<TimeOffRequest[]>([]);
  const [blackoutDates, setBlackoutDates] = useState<BlackoutDate[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest<TimeOffRequest[]>("/api/time-off"),
      apiRequest<BlackoutDate[]>("/api/blackout-dates"),
    ])
      .then(([nextRequests, nextBlackoutDates]) => {
        setRequests(nextRequests);
        setBlackoutDates(nextBlackoutDates);
      })
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load requests."));
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const startDate = String(form.get("start_date") || "");
    const endDate = String(form.get("end_date") || "");
    const conflict = blackoutDates.find((blackout) =>
      blackout.blackout_date >= startDate && blackout.blackout_date <= endDate,
    );
    if (conflict) {
      setError(`Time off is blocked on ${displayDate(conflict.blackout_date)} (${conflict.name}).`);
      setNotice("");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const created = await apiRequest<TimeOffRequest>("/api/time-off", {
        method: "POST",
        body: JSON.stringify({
          start_date: startDate,
          end_date: endDate,
          note: String(form.get("note") || "").trim() || null,
        }),
      });
      setRequests((current) => [created, ...current]);
      formElement.reset();
      setNotice("Your time-off request was sent to your manager.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not submit request.");
    } finally {
      setBusy(false);
    }
  }

  async function cancel(request: TimeOffRequest) {
    if (!window.confirm("Cancel this time-off request?")) return;
    setError("");
    setNotice("");
    try {
      await apiRequest<null>(`/api/time-off/${request.id}`, { method: "DELETE" });
      setRequests((current) => current.filter((item) => item.id !== request.id));
      setNotice("Your time-off request was canceled.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not cancel this request.");
    }
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      <form onSubmit={submit} className="h-fit rounded-xl border border-neutral-200 bg-white p-5">
        <h2 className="text-xl font-bold">Request time off</h2>
        <p className="mt-1 text-sm text-neutral-500">Your manager will review the request.</p>
        {error && <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        {notice && <p role="status" className="mt-4 rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-800">{notice}</p>}
        <label className="mt-4 block text-sm font-semibold">Start date<input name="start_date" type="date" required className="mt-1 block w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal" /></label>
        <label className="mt-4 block text-sm font-semibold">End date<input name="end_date" type="date" required className="mt-1 block w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal" /></label>
        <label className="mt-4 block text-sm font-semibold">Note <span className="font-normal text-neutral-500">(optional)</span><textarea name="note" maxLength={500} rows={3} className="mt-1 block w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal" /></label>
        {blackoutDates.some((blackout) => blackout.blackout_date >= dateString(new Date())) && (
          <section className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
            <h3 className="font-bold text-amber-950">Time-off blackout dates</h3>
            <p className="mt-1 text-sm text-amber-900">Requests that include these dates will be blocked.</p>
            <ul className="mt-3 space-y-2">
              {blackoutDates
                .filter((blackout) => blackout.blackout_date >= dateString(new Date()))
                .slice(0, 6)
                .map((blackout) => (
                  <li key={blackout.id} className="flex justify-between gap-3 text-sm text-amber-950">
                    <span className="font-semibold">{displayDate(blackout.blackout_date)}</span>
                    <span className="text-right">{blackout.name}</span>
                  </li>
                ))}
            </ul>
          </section>
        )}
        <button disabled={busy} className="mt-4 w-full rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">{busy ? "Sending..." : "Submit request"}</button>
      </form>
      <section className="overflow-hidden rounded-xl border border-neutral-200 bg-white">
        <h2 className="border-b border-neutral-100 p-5 font-bold">My requests</h2>
        {requests.length === 0 ? <p className="p-5 text-sm text-neutral-500">You have no time-off requests.</p> : (
          <ul className="divide-y divide-neutral-100">
            {requests.map((request) => (
              <li key={request.id} className="flex items-center justify-between gap-4 p-4">
                <div><p className="text-sm font-semibold">{displayDate(request.start_date)} – {displayDate(request.end_date)}</p>{request.note && <p className="mt-1 text-xs text-neutral-500">{request.note}</p>}</div>
                <div className="flex items-center gap-2">
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${request.status === "approved" ? "bg-green-50 text-green-700" : request.status === "denied" ? "bg-neutral-100 text-neutral-600" : "bg-amber-50 text-amber-800"}`}>{formatStatusLabel(request.status)}</span>
                  {request.status === "pending" && (
                    <button type="button" onClick={() => void cancel(request)} className="rounded-lg px-3 py-2 text-sm font-semibold text-red-700 hover:bg-red-50">Cancel</button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function EmployeePaycheckEstimate({
  hours,
  periodLabel,
  storageKey,
}: {
  hours: number;
  periodLabel: string;
  storageKey: string;
}) {
  const [hourlyRate, setHourlyRate] = useState("");
  const [isOpen, setIsOpen] = useState(false);

  useEffect(() => {
    setHourlyRate(localStorage.getItem(storageKey) || "");
  }, [storageKey]);

  function updateHourlyRate(value: string) {
    setHourlyRate(value);
    if (value) localStorage.setItem(storageKey, value);
    else localStorage.removeItem(storageKey);
  }

  const rate = Number(hourlyRate);
  const grossPay = hourlyRate.trim() && Number.isFinite(rate) && rate >= 0
    ? hours * rate
    : null;
  const money = new Intl.NumberFormat(undefined, { style: "currency", currency: "USD" });

  return (
    <section className="mb-5">
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls="paycheck-estimate-panel"
        onClick={() => setIsOpen((current) => !current)}
        className="min-h-11 w-full rounded-lg border border-redcinema-200 bg-white px-4 py-2.5 text-sm font-bold text-redcinema-700 hover:bg-red-50 sm:w-auto"
      >
        {isOpen ? "Close gross pay estimator" : "Estimate gross pay"}
      </button>
      {isOpen && (
        <div id="paycheck-estimate-panel" className="mt-3 rounded-xl border border-neutral-200 bg-white p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h3 className="font-bold">Gross pay estimate</h3>
              <p className="mt-1 text-sm text-neutral-500">Based on {hours.toFixed(2)} scheduled hours for {periodLabel}.</p>
            </div>
            <label className="w-full text-sm font-semibold sm:w-48">Hourly pay
              <div className="mt-1 flex items-center rounded-lg border border-neutral-300 px-3 focus-within:border-redcinema-500">
                <span className="text-neutral-500">$</span>
                <input
                  aria-label="Hourly pay rate"
                  type="number"
                  min="0"
                  step="0.01"
                  inputMode="decimal"
                  value={hourlyRate}
                  onChange={(event) => updateHourlyRate(event.target.value)}
                  className="w-full border-0 px-2 py-2 outline-none"
                  placeholder="0.00"
                />
              </div>
            </label>
          </div>
          <div className="mt-4 flex flex-wrap items-baseline justify-between gap-2 border-t border-neutral-100 pt-4">
            <span className="text-sm font-semibold text-neutral-600">Estimated gross pay</span>
            <span className="text-2xl font-bold text-neutral-950">{grossPay === null ? "Enter your hourly pay" : money.format(grossPay)}</span>
          </div>
          <p className="mt-3 text-[11px] leading-relaxed text-neutral-500">
            Estimate only. This is gross pay before taxes or other deductions and is not an official payroll statement. Your hourly rate is saved only in this browser.
          </p>
        </div>
      )}
    </section>
  );
}

function EmployeeScheduleCalendar({
  shifts,
  calendarDays,
  weekStart,
  viewMode,
}: {
  shifts: EmployeeScheduleShift[];
  calendarDays: CalendarDay[];
  weekStart: string;
  viewMode: "week" | "month";
}) {
  const days = viewMode === "week" ? weekDays(weekStart) : monthGridDates(weekStart);
  const currentMonth = monthBounds(weekStart);
  const calendarByDate = new Map(calendarDays.map((day) => [day.service_date, day]));
  const visibleShifts = viewMode === "week"
    ? shifts
    : shifts.filter((shift) => {
      const day = shift.starts_at.slice(0, 10);
      return day >= currentMonth.start && day <= currentMonth.end;
    });
  const shiftsByDate = new Map<string, EmployeeScheduleShift[]>();
  for (const shift of visibleShifts) {
    const day = shift.starts_at.slice(0, 10);
    shiftsByDate.set(day, [...(shiftsByDate.get(day) || []), shift]);
  }
  const scheduledHours = visibleShifts.reduce(
    (total, shift) => total + shiftDurationHours(shift.starts_at, shift.ends_at),
    0,
  );
  return (
    <>
      <div className="mb-3 flex items-baseline justify-between px-1">
        <p className="text-sm font-semibold text-neutral-800">
          <span className="text-lg font-bold text-neutral-950">{scheduledHours.toFixed(1)} hrs</span>
          <span className="ml-2 text-neutral-500">{viewMode === "week" ? "this week" : "this month"}</span>
        </p>
        <span className="text-sm text-neutral-500">{visibleShifts.length} {visibleShifts.length === 1 ? "shift" : "shifts"}</span>
      </div>
      {viewMode === "week" ? (
        <>
          <div className="overflow-hidden rounded border border-neutral-300 bg-white lg:hidden">
            {days.map((day) => {
              const calendarDay = calendarByDate.get(day);
              const dayShifts = shiftsByDate.get(day) || [];
              const dayHours = dayShifts.reduce(
                (total, shift) => total + shiftDurationHours(shift.starts_at, shift.ends_at),
                0,
              );
              const date = dateFromString(day);
              const isToday = day === dateString(new Date());
              return (
                <section key={day} className="border-b border-neutral-200 bg-white last:border-b-0">
                  <header className={`${dayShifts.length ? "border-b" : ""} border-l-[3px] px-4 py-3 ${calendarDay?.holiday_name || isToday ? "border-l-redcinema-600 bg-red-50" : "border-l-transparent bg-white"} border-b-neutral-200`}>
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className={`text-xs font-bold uppercase tracking-wide ${isToday ? "text-redcinema-700" : "text-neutral-500"}`}>{isToday ? "Today · " : ""}{WEEKDAYS[date.getDay()]}</p>
                        <p className="font-bold text-neutral-900">{date.toLocaleDateString([], { month: "long", day: "numeric" })}</p>
                        {calendarDay?.holiday_name && <p className="mt-1 text-sm font-bold text-red-700">{calendarDay.holiday_name}</p>}
                      </div>
                      <span className="py-1 text-xs font-semibold text-neutral-500">{dayShifts.length === 0 ? "Day off" : `${dayShifts.length} ${dayShifts.length === 1 ? "shift" : "shifts"}`}</span>
                    </div>
                  </header>
                  {dayShifts.length > 0 && <div className="space-y-2 p-2">
                    {dayShifts.map((shift) => (
                      <article key={shift.id} className={`border-l-4 px-3 py-2 text-sm ${phoneShiftCardColors(shift.position_name, false, false)}`}>
                        <p className="text-base font-bold">{displayTime(shift.starts_at)}–{displayTime(shift.ends_at)}</p>
                        <p className="font-semibold">{displayPositionName(shift.position_name)} · {shiftDurationHours(shift.starts_at, shift.ends_at).toFixed(2)} hrs</p>
                        {shift.coworkers.length > 0 && (
                          <details className="mt-1 border-t border-current/15 pt-1">
                            <summary className="cursor-pointer py-1 font-semibold">Working with {shift.coworkers.length}</summary>
                            <ul className="mt-1 space-y-1">
                              {[...shift.coworkers].sort(managersFirst).map((coworker, coworkerIndex) => (
                                <li key={`${coworker.employee_name}-${coworker.starts_at}-${coworkerIndex}`}>
                                  {coworker.employee_name} · {displayPositionName(coworker.position_name)}, {displayTime(coworker.starts_at)}–{displayTime(coworker.ends_at)}
                                </li>
                              ))}
                            </ul>
                          </details>
                        )}
                      </article>
                    ))}
                  </div>}
                  {dayShifts.length > 1 && <footer className="border-t border-neutral-200 bg-neutral-50 px-4 py-2 text-right text-sm font-semibold text-neutral-600">Day total · {dayHours.toFixed(2)} hours</footer>}
                </section>
              );
            })}
          </div>
          <div className="hidden lg:block">
            <div className="grid grid-cols-2 gap-3 2xl:grid-cols-3">
              {days.map((day, index) => {
              const calendarDay = calendarByDate.get(day);
              const dayShifts = shiftsByDate.get(day) || [];
              const dayHours = dayShifts.reduce(
                (total, shift) => total + shiftDurationHours(shift.starts_at, shift.ends_at),
                0,
              );
              const date = dateFromString(day);
              const isToday = day === dateString(new Date());
              return (
                <section key={day} className={`flex min-h-40 flex-col overflow-hidden rounded-xl border bg-white ${calendarDay?.holiday_name ? "border-red-300" : "border-neutral-200"}`}>
                  <header className={`border-b px-4 py-3 ${calendarDay?.holiday_name ? "border-red-100 bg-red-50" : isToday ? "border-sky-100 bg-sky-50" : "border-neutral-100 bg-neutral-50"}`}>
                    <p className={`text-xs font-bold uppercase tracking-wide ${isToday ? "text-sky-700" : "text-neutral-500"}`}>{isToday ? "Today · " : ""}{WEEKDAYS[index]}</p>
                    <p className="mt-1 flex items-baseline gap-1 font-bold text-neutral-900">
                      <span className="text-2xl leading-none">{date.getDate()}</span>
                      <span className="text-sm font-medium text-neutral-500">{date.toLocaleDateString([], { month: "short" })}</span>
                    </p>
                    {calendarDay?.holiday_name && <p className="mt-1 truncate text-xs font-bold text-red-700" title={calendarDay.holiday_name}>{calendarDay.holiday_name}</p>}
                  </header>
                  <div className="flex-1 space-y-2 p-3">
                    {dayShifts.length === 0 ? <p className="py-3 text-center text-sm text-neutral-400">Day off</p>
                      : dayShifts.map((shift) => (
                        <article key={shift.id} className={`rounded-lg border-l-4 px-3 py-3 text-sm leading-relaxed ${shiftCardColors(shift.position_name, false, false)}`}>
                          <p className="font-bold">{displayTime(shift.starts_at)}–{displayTime(shift.ends_at)}</p>
                          <p className="mt-1 font-semibold">{displayPositionName(shift.position_name)}</p>
                          <p className="mt-1">{shiftDurationHours(shift.starts_at, shift.ends_at).toFixed(2)} hours</p>
                          {shift.coworkers.length > 0 && (
                            <details className="mt-1 border-t border-current/15 pt-1">
                              <summary className="cursor-pointer font-semibold">Working with {shift.coworkers.length}</summary>
                              <ul className="mt-1 space-y-1">
                                {[...shift.coworkers].sort(managersFirst).map((coworker, index) => (
                                  <li key={`${coworker.employee_name}-${coworker.starts_at}-${index}`}>
                                    {coworker.employee_name} · {displayPositionName(coworker.position_name)}, {displayTime(coworker.starts_at)}–{displayTime(coworker.ends_at)}
                                  </li>
                                ))}
                              </ul>
                            </details>
                          )}
                        </article>
                      ))}
                  </div>
                  {dayShifts.length > 0 && <footer className="border-t border-neutral-100 px-4 py-2 text-right text-xs font-bold text-neutral-600">{dayHours.toFixed(1)} hrs total</footer>}
                </section>
              );
            })}
            </div>
          </div>
        </>
      ) : (
        <>
          <div className="space-y-3 lg:hidden">
            {days.filter((day) => day >= currentMonth.start && day <= currentMonth.end).map((day) => {
              const calendarDay = calendarByDate.get(day);
              const dayShifts = shiftsByDate.get(day) || [];
              const dayHours = dayShifts.reduce(
                (total, shift) => total + shiftDurationHours(shift.starts_at, shift.ends_at),
                0,
              );
              return (
                <section key={day} className={`overflow-hidden rounded-xl border ${calendarDay?.holiday_name ? "border-red-300 bg-red-50/40" : "border-neutral-200 bg-white"}`}>
                  <header className="flex items-start justify-between gap-3 border-b border-neutral-100 px-4 py-3">
                    <div>
                      <p className="text-sm font-bold text-neutral-900">{dateFromString(day).toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" })}</p>
                      {calendarDay?.holiday_name && <p className="mt-1 text-sm font-bold text-red-700">{calendarDay.holiday_name}</p>}
                    </div>
                    <p className="text-right text-xs font-medium text-neutral-500">{calendarDay?.is_closed ? "Closed" : calendarDay?.opens_at && calendarDay.closes_at ? `${displayOperatingTime(calendarDay.opens_at)}–${displayOperatingTime(calendarDay.closes_at)}` : "Hours not set"}</p>
                  </header>
                  {dayShifts.length > 0 ? (
                    <div className="space-y-2 p-3">
                      {dayShifts.map((shift) => (
                        <article key={shift.id} className={`rounded-md border-l-4 px-3 py-3 text-sm leading-tight ${shiftCardColors(shift.position_name, false, false)}`}>
                          <p className="font-bold">{displayTime(shift.starts_at)}–{displayTime(shift.ends_at)}</p>
                          <p className="mt-1 font-semibold">{displayPositionName(shift.position_name)} · {shiftDurationHours(shift.starts_at, shift.ends_at).toFixed(2)} hrs</p>
                        </article>
                      ))}
                    </div>
                  ) : <p className="px-4 py-3 text-sm text-neutral-400">No shift</p>}
                  {dayHours > 0 && <footer className="border-t border-neutral-100 px-4 py-2 text-right text-sm font-bold text-neutral-600">{dayHours.toFixed(2)} hrs total</footer>}
                </section>
              );
            })}
          </div>
          <div className="hidden overflow-x-auto pb-2 lg:block">
            <div className="min-w-[690px] overflow-hidden rounded-xl border border-neutral-200 bg-white">
            <div className="grid grid-cols-7 border-b border-neutral-200 bg-neutral-50">
              {WEEKDAYS.map((weekday) => <p key={weekday} className="px-2 py-3 text-center text-xs font-bold uppercase text-neutral-500">{weekday}</p>)}
            </div>
            <div className="grid grid-cols-7">
              {days.map((day) => {
                const calendarDay = calendarByDate.get(day);
                const dayShifts = shiftsByDate.get(day) || [];
                const isCurrentMonth = day >= currentMonth.start && day <= currentMonth.end;
                const dayHours = dayShifts.reduce(
                  (total, shift) => total + shiftDurationHours(shift.starts_at, shift.ends_at),
                  0,
                );
                return (
                  <section key={day} className={`min-h-36 border-b border-r border-neutral-100 p-2 ${calendarDay?.holiday_name ? "bg-red-50/70" : "bg-white"} ${isCurrentMonth ? "" : "opacity-50"}`}>
                    <div className="flex items-start justify-between gap-1">
                      <span className="text-sm font-bold text-neutral-800">{dateFromString(day).getDate()}</span>
                      {calendarDay?.holiday_name && <span className="rounded bg-red-100 px-1.5 py-0.5 text-[9px] font-bold text-red-700">{calendarDay.holiday_name}</span>}
                    </div>
                    <p className="mt-1 text-[10px] font-medium text-neutral-500">{calendarDay?.is_closed ? "Closed" : calendarDay?.opens_at && calendarDay.closes_at ? `${displayOperatingTime(calendarDay.opens_at)}–${displayOperatingTime(calendarDay.closes_at)}` : "Hours not set"}</p>
                    <div className="mt-2 space-y-1">
                      {dayShifts.map((shift) => (
                        <div key={shift.id} className={`rounded border-l-[3px] px-1.5 py-1 text-[10px] leading-tight ${shiftCardColors(shift.position_name, false, false)}`}>
                          <p className="font-bold">{displayTime(shift.starts_at)}–{displayTime(shift.ends_at)}</p>
                          <p className="font-semibold">{displayPositionName(shift.position_name)} · {shiftDurationHours(shift.starts_at, shift.ends_at).toFixed(2)} hrs</p>
                        </div>
                      ))}
                    </div>
                    {dayHours > 0 && <p className="mt-2 text-right text-[10px] font-bold text-neutral-600">{dayHours.toFixed(2)} hrs total</p>}
                  </section>
                );
              })}
            </div>
          </div>
          </div>
        </>
      )}
    </>
  );
}

function EmployeePublishedSchedule({ username }: { username: string }) {
  const [weekStart, setWeekStart] = useState(() => sundayOf(new Date()));
  const [month, setMonth] = useState(() => dateString(new Date()));
  const [viewMode, setViewMode] = useState<"week" | "month">("week");
  const [shifts, setShifts] = useState<EmployeeScheduleShift[]>([]);
  const [calendarDays, setCalendarDays] = useState<CalendarDay[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const bounds = viewMode === "week"
      ? { start: weekStart, end: addDays(weekStart, 6) }
      : monthGridBounds(month);
    const weeks: string[] = [];
    for (let week = bounds.start; week <= bounds.end; week = addDays(week, 7)) weeks.push(week);
    Promise.all([
      apiRequest<CalendarDay[]>(`/api/calendar?start_date=${bounds.start}&end_date=${bounds.end}`),
      Promise.all(weeks.map((week) => apiRequest<{ shifts: EmployeeScheduleShift[] }>(`/api/me/schedule?week_start=${week}`))),
    ])
      .then(([nextCalendarDays, schedules]) => {
        if (cancelled) return;
        setCalendarDays(nextCalendarDays);
        setShifts(schedules.flatMap((schedule) => schedule.shifts));
        setError("");
      })
      .catch((caught) => { if (!cancelled) setError(caught instanceof Error ? caught.message : "Could not load your schedule."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [weekStart, month, viewMode]);

  const visibleShifts = viewMode === "week" ? shifts : shifts.filter((shift) => {
    const bounds = monthBounds(month);
    const day = shift.starts_at.slice(0, 10);
    return day >= bounds.start && day <= bounds.end;
  });
  const scheduledHours = visibleShifts.reduce(
    (total, shift) => total + shiftDurationHours(shift.starts_at, shift.ends_at),
    0,
  );

  return (
    <section>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="hidden text-xs font-bold uppercase tracking-wider text-redcinema-600 lg:block">Your schedule</p>
          <h2 className="mt-1 text-[1.7rem] font-bold tracking-tight text-neutral-950">My shifts</h2>
          <p className="mt-1 hidden text-sm text-neutral-500 lg:block">Your shifts, hours and coworkers for the selected week.</p>
        </div>
        <div className="flex w-full flex-wrap gap-2 sm:w-auto">
          <div className="flex w-full rounded border border-neutral-300 bg-white p-1 sm:w-auto">
            {(["week", "month"] as const).map((mode) => (
              <button key={mode} type="button" aria-pressed={viewMode === mode} onClick={() => { if (mode === "month" && viewMode !== "month") setMonth(monthForWeek(weekStart)); if (mode === "week" && viewMode !== "week") setWeekStart(sundayOf(dateFromString(month))); setViewMode(mode); }} className={`min-h-11 flex-1 rounded px-3 text-sm font-semibold ${viewMode === mode ? "bg-neutral-800 text-white" : "text-neutral-600"}`}>View {mode}</button>
            ))}
          </div>
          <div className="flex w-full items-center gap-2 rounded border border-neutral-300 bg-white p-1 sm:w-auto lg:rounded-xl lg:border-neutral-200">
          <button type="button" onClick={() => viewMode === "week" ? setWeekStart(addDays(weekStart, -7)) : setMonth(moveMonth(month, -1))} aria-label={viewMode === "week" ? "Previous week" : "Previous month"} className="grid h-11 w-11 shrink-0 place-items-center rounded-lg text-xl font-semibold text-neutral-600 hover:bg-neutral-100">‹</button>
          <span className="min-w-0 flex-1 text-center text-sm font-bold text-neutral-800 sm:min-w-[145px]">{viewMode === "week" ? weekRange(weekStart) : monthLabel(month)}</span>
          <button type="button" onClick={() => viewMode === "week" ? setWeekStart(addDays(weekStart, 7)) : setMonth(moveMonth(month, 1))} aria-label={viewMode === "week" ? "Next week" : "Next month"} className="grid h-11 w-11 shrink-0 place-items-center rounded-lg text-xl font-semibold text-neutral-600 hover:bg-neutral-100">›</button>
          </div>
        </div>
      </div>
      {error && <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {loading ? <div className="rounded-xl border border-neutral-200 bg-white p-8 text-center text-neutral-500">Loading schedule...</div> : (
        <>
        <EmployeePaycheckEstimate
          hours={scheduledHours}
          periodLabel={viewMode === "week" ? "this week" : "this month"}
          storageKey={`red_cinemas_hourly_pay_${username}`}
        />
        <EmployeeScheduleCalendar
          shifts={shifts}
          calendarDays={calendarDays}
          weekStart={viewMode === "week" ? weekStart : month}
          viewMode={viewMode}
        />
        </>
      )}
    </section>
  );
}

export function ManagerOwnSchedule({
  username,
  managerProfile,
  employees,
}: {
  username: string;
  managerProfile: Employee | null;
  employees: Employee[];
}) {
  const [linkedProfile, setLinkedProfile] = useState(managerProfile);
  const [selectedProfileId, setSelectedProfileId] = useState("");
  const [linking, setLinking] = useState(false);
  const [error, setError] = useState("");
  const managerProfiles = employees.filter((employee) =>
    employee.active
    && !employee.has_account
    && employee.positions.some((position) =>
      position.active && position.name.toLowerCase() === "manager",
    ),
  );

  async function linkProfile() {
    if (!selectedProfileId) return;
    setLinking(true);
    setError("");
    try {
      const result = await apiRequest<{ employee_profile: Employee }>(
        "/api/auth/me/manager-profile",
        {
          method: "POST",
          body: JSON.stringify({ employee_profile_id: Number(selectedProfileId) }),
        },
      );
      setLinkedProfile(result.employee_profile);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not link this manager profile.");
    } finally {
      setLinking(false);
    }
  }

  if (!linkedProfile) {
    return (
      <section className="mx-auto max-w-2xl rounded-2xl border border-[#e9e1d7] bg-white p-6 shadow-sm sm:p-8">
        <p className="text-sm font-semibold text-redcinema-700">Your manager account</p>
        <h1 className="mt-1 text-2xl font-bold text-neutral-950">Set up your own schedule</h1>
        <p className="mt-2 text-sm leading-relaxed text-neutral-600">
          Link your account to your Manager employee profile once. Your schedule, coworker list, and shift-trade requests will then stay connected to you.
        </p>
        {error && <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        {managerProfiles.length > 0 ? (
          <div className="mt-5 flex flex-col gap-3 sm:flex-row">
            <label className="min-w-0 flex-1 text-sm font-semibold">
              Your Manager profile
              <select
                value={selectedProfileId}
                onChange={(event) => setSelectedProfileId(event.target.value)}
                className="mt-1.5 min-h-11 w-full rounded-lg border border-neutral-300 bg-white px-3 py-2.5 font-normal"
              >
                <option value="">Choose your profile</option>
                {managerProfiles.map((employee) => (
                  <option key={employee.id} value={employee.id}>
                    {employee.first_name} {employee.last_name}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              disabled={!selectedProfileId || linking}
              onClick={() => void linkProfile()}
              className="min-h-11 self-end rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-50"
            >
              {linking ? "Linking..." : "Link my profile"}
            </button>
          </div>
        ) : (
          <p className="mt-5 rounded-xl bg-[#faf8f5] p-4 text-sm text-neutral-600">
            There are no unlinked Manager profiles available. Add your profile with the Manager position in Employees, then return here.
          </p>
        )}
        <p className="mt-4 text-xs text-neutral-500">A profile can be linked to one account, and the link cannot be changed here later.</p>
      </section>
    );
  }

  return (
    <section className="space-y-4">
      <p className="text-sm font-semibold text-redcinema-700">
        Manager account · {linkedProfile.first_name} {linkedProfile.last_name}
      </p>
      <EmployeePublishedSchedule username={username} />
    </section>
  );
}

export function EmployeeOpenShifts() {
  const [shifts, setShifts] = useState<OpenShift[]>([]);
  const [requests, setRequests] = useState<OpenShiftRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [workingId, setWorkingId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function reload() {
    const [nextShifts, nextRequests] = await Promise.all([
      apiRequest<OpenShift[]>("/api/me/open-shifts"),
      apiRequest<OpenShiftRequest[]>("/api/me/open-shift-requests"),
    ]);
    setShifts(nextShifts);
    setRequests(nextRequests);
  }

  useEffect(() => {
    reload()
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load open shifts."))
      .finally(() => setLoading(false));
  }, []);

  async function requestShift(shift: OpenShift) {
    setWorkingId(shift.id);
    setError("");
    setNotice("");
    try {
      await apiRequest<OpenShiftRequest>(`/api/open-shifts/${shift.id}/requests`, {
        method: "POST",
      });
      setNotice("Your request was sent to a manager for approval.");
      await reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not request this shift.");
    } finally {
      setWorkingId(null);
    }
  }

  return (
    <section className="space-y-6">
      <div>
        <p className="text-sm font-semibold uppercase tracking-wider text-redcinema-600">Schedule</p>
        <h1 className="mt-1 text-3xl font-bold">Open shifts</h1>
        <p className="mt-1 text-neutral-500">Request an available Concessions or Usher shift. A manager must approve it before it is added to your schedule.</p>
      </div>
      {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-800">{notice}</p>}
      <section className="rounded-xl border border-neutral-200 bg-white p-5">
        <h2 className="text-lg font-bold">Available for you</h2>
        {loading ? <p className="mt-4 text-sm text-neutral-500">Loading open shifts...</p>
          : shifts.length === 0 ? <p className="mt-4 text-sm text-neutral-500">There are no open shifts matching your positions right now.</p>
            : <div className="mt-4 divide-y divide-neutral-100">
              {shifts.map((shift) => (
                <article key={shift.id} className="flex flex-col justify-between gap-3 py-4 sm:flex-row sm:items-center">
                  <div>
                    <p className="font-semibold">{displayDate(shift.starts_at.slice(0, 10))} · {displayTime(shift.starts_at)}–{displayTime(shift.ends_at)}</p>
                    <p className="text-sm text-neutral-500">{displayPositionName(shift.position_name)}</p>
                  </div>
                  <button
                    disabled={workingId === shift.id || shift.request_status === "pending"}
                    onClick={() => void requestShift(shift)}
                    className="rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-50"
                  >
                    {shift.request_status === "pending" ? "Request pending" : "Request shift"}
                  </button>
                </article>
              ))}
            </div>}
      </section>
      <section className="rounded-xl border border-neutral-200 bg-white p-5">
        <h2 className="text-lg font-bold">Your open-shift requests</h2>
        {loading ? <p className="mt-4 text-sm text-neutral-500">Loading requests...</p>
          : requests.length === 0 ? <p className="mt-4 text-sm text-neutral-500">You have not requested an open shift.</p>
            : <div className="mt-4 divide-y divide-neutral-100">
              {requests.map((request) => (
                <article key={request.id} className="flex flex-col justify-between gap-3 py-4 sm:flex-row sm:items-center">
                  <div>
                    <p className="font-semibold">{displayDate(request.starts_at.slice(0, 10))} · {displayTime(request.starts_at)}–{displayTime(request.ends_at)}</p>
                    <p className="text-sm text-neutral-500">{displayPositionName(request.position_name)}</p>
                  </div>
                  <span className="w-fit rounded-full bg-neutral-100 px-2.5 py-1 text-xs font-semibold">{formatStatusLabel(request.status)}</span>
                </article>
              ))}
            </div>}
      </section>
    </section>
  );
}

export function EmployeeShiftTrades() {
  const [trades, setTrades] = useState<ShiftTrade[]>([]);
  const [availableShifts, setAvailableShifts] = useState<TradeShiftOption[]>([]);
  const [swapOptions, setSwapOptions] = useState<Record<number, TradeShiftOption[]>>({});
  const [selectedSwap, setSelectedSwap] = useState<Record<number, number>>({});
  const [loading, setLoading] = useState(true);
  const [loadingSwapId, setLoadingSwapId] = useState<number | null>(null);
  const [workingId, setWorkingId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function reload() {
    const [nextTrades, nextShifts] = await Promise.all([
      apiRequest<ShiftTrade[]>("/api/me/shift-trades"),
      apiRequest<TradeShiftOption[]>("/api/me/shift-trades/available-shifts"),
    ]);
    setTrades(nextTrades);
    setAvailableShifts(nextShifts);
  }

  useEffect(() => {
    reload()
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load shift trades."))
      .finally(() => setLoading(false));
  }, []);

  async function createTrade(shift: TradeShiftOption, kind: "offer" | "swap") {
    setWorkingId(shift.id);
    setError("");
    setNotice("");
    try {
      await apiRequest<ShiftTrade>("/api/me/shift-trades", {
        method: "POST",
        body: JSON.stringify({ shift_id: shift.id, kind }),
      });
      setNotice(kind === "offer" ? "Your shift was offered to coworkers." : "Your swap request was posted.");
      await reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not post this shift trade.");
    } finally {
      setWorkingId(null);
    }
  }

  async function loadSwapOptions(trade: ShiftTrade) {
    setLoadingSwapId(trade.id);
    setError("");
    try {
      const options = await apiRequest<TradeShiftOption[]>(
        `/api/me/shift-trades/${trade.id}/swap-options`,
      );
      setSwapOptions((current) => ({ ...current, [trade.id]: options }));
      if (options.length === 1) {
        setSelectedSwap((current) => ({ ...current, [trade.id]: options[0].id }));
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load your eligible shifts.");
    } finally {
      setLoadingSwapId(null);
    }
  }

  async function respond(trade: ShiftTrade, accepted: boolean) {
    setWorkingId(trade.id);
    setError("");
    setNotice("");
    try {
      const tradeShiftId = selectedSwap[trade.id];
      if (accepted && trade.kind === "swap" && !tradeShiftId) {
        setError("Choose one of your shifts to swap.");
        return;
      }
      await apiRequest<ShiftTrade>(`/api/me/shift-trades/${trade.id}/response`, {
        method: "PATCH",
        body: JSON.stringify({
          accepted,
          ...(accepted && trade.kind === "swap" ? { trade_shift_id: tradeShiftId } : {}),
        }),
      });
      setNotice(accepted ? "Your response was sent to the manager for approval." : "You declined the request.");
      await reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not respond to this shift trade.");
    } finally {
      setWorkingId(null);
    }
  }

  async function cancel(trade: ShiftTrade) {
    setWorkingId(trade.id);
    setError("");
    setNotice("");
    try {
      await apiRequest<ShiftTrade>(`/api/me/shift-trades/${trade.id}/cancel`, { method: "PATCH" });
      setNotice("Your request was cancelled.");
      await reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not cancel this request.");
    } finally {
      setWorkingId(null);
    }
  }

  const board = trades.filter((trade) => trade.can_respond);
  const myRequests = trades.filter((trade) => !trade.can_respond);
  return (
    <section className="space-y-6">
      <div>
        <p className="text-sm font-semibold uppercase tracking-wider text-redcinema-600">Schedule</p>
        <h1 className="mt-1 text-3xl font-bold">Shift trades</h1>
        <p className="mt-1 text-neutral-500">Offer a shift or request a swap. A manager approves all changes before the schedule updates.</p>
      </div>
      {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-800">{notice}</p>}
      <section className="rounded-xl border border-neutral-200 bg-white p-5">
        <h2 className="text-lg font-bold">Your upcoming shifts</h2>
        <p className="mt-1 text-sm text-neutral-500">Only future shifts without another pending request are available.</p>
        {loading ? <p className="mt-4 text-sm text-neutral-500">Loading shifts...</p>
          : availableShifts.length === 0 ? <p className="mt-4 text-sm text-neutral-500">No available upcoming shifts to trade.</p>
            : <div className="mt-4 divide-y divide-neutral-100">
              {availableShifts.map((shift) => (
                <article key={shift.id} className="flex flex-col justify-between gap-3 py-4 sm:flex-row sm:items-center">
                  <div>
                    <p className="font-semibold">{displayDate(shift.starts_at.slice(0, 10))} · {displayTime(shift.starts_at)}–{displayTime(shift.ends_at)}</p>
                    <p className="text-sm text-neutral-500">{displayPositionName(shift.position_name)}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button disabled={workingId === shift.id} onClick={() => void createTrade(shift, "offer")} className="rounded-lg border border-neutral-300 px-3 py-2 text-sm font-semibold hover:bg-neutral-50 disabled:opacity-60">Offer for coverage</button>
                    <button disabled={workingId === shift.id} onClick={() => void createTrade(shift, "swap")} className="rounded-lg bg-redcinema-600 px-3 py-2 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">Request a swap</button>
                  </div>
                </article>
              ))}
            </div>}
      </section>
      <section className="rounded-xl border border-neutral-200 bg-white p-5">
        <h2 className="text-lg font-bold">Available from coworkers</h2>
        {loading ? <p className="mt-4 text-sm text-neutral-500">Loading requests...</p>
          : board.length === 0 ? <p className="mt-4 text-sm text-neutral-500">No coworker shift requests are available.</p>
            : <div className="mt-4 divide-y divide-neutral-100">
              {board.map((trade) => (
                <article key={trade.id} className="py-4">
                  <p className="font-semibold">{trade.requester_name} {trade.kind === "offer" ? "offered a shift" : "requested a swap"}</p>
                  <p className="mt-1 text-sm text-neutral-600">{displayDate(trade.starts_at.slice(0, 10))} · {displayTime(trade.starts_at)}–{displayTime(trade.ends_at)} · {displayPositionName(trade.position_name)}</p>
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    {trade.kind === "swap" && swapOptions[trade.id] === undefined && (
                      <button disabled={loadingSwapId === trade.id} onClick={() => void loadSwapOptions(trade)} className="rounded-lg border border-neutral-300 px-3 py-2 text-sm font-semibold hover:bg-neutral-50 disabled:opacity-60">{loadingSwapId === trade.id ? "Loading..." : "Choose your shift"}</button>
                    )}
                    {trade.kind === "swap" && swapOptions[trade.id] && (
                      <select
                        aria-label={`Choose your shift for swap ${trade.id}`}
                        value={selectedSwap[trade.id] || ""}
                        onChange={(event) => setSelectedSwap((current) => ({ ...current, [trade.id]: Number(event.target.value) }))}
                        className="rounded-lg border border-neutral-300 px-3 py-2 text-sm"
                      >
                        <option value="">Choose your shift</option>
                        {swapOptions[trade.id].map((option) => (
                          <option key={option.id} value={option.id}>{displayDate(option.starts_at.slice(0, 10))} · {displayTime(option.starts_at)}–{displayTime(option.ends_at)} · {displayPositionName(option.position_name)}</option>
                        ))}
                      </select>
                    )}
                    {trade.kind === "swap" && swapOptions[trade.id]?.length === 0 && <span className="text-sm text-neutral-500">No eligible shifts to swap this week.</span>}
                    <button disabled={workingId === trade.id || (trade.kind === "swap" && !selectedSwap[trade.id])} onClick={() => void respond(trade, true)} className="rounded-lg bg-redcinema-600 px-3 py-2 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-50">{trade.kind === "offer" ? "Take shift" : "Accept swap"}</button>
                    <button disabled={workingId === trade.id} onClick={() => void respond(trade, false)} className="rounded-lg border border-neutral-300 px-3 py-2 text-sm font-semibold hover:bg-neutral-50 disabled:opacity-50">Decline</button>
                  </div>
                </article>
              ))}
            </div>}
      </section>
      <section className="rounded-xl border border-neutral-200 bg-white p-5">
        <h2 className="text-lg font-bold">Your requests</h2>
        {loading ? <p className="mt-4 text-sm text-neutral-500">Loading requests...</p>
          : myRequests.length === 0 ? <p className="mt-4 text-sm text-neutral-500">You have no shift-trade requests.</p>
            : <div className="mt-4 divide-y divide-neutral-100">
              {myRequests.map((trade) => (
                <article key={trade.id} className="flex flex-col justify-between gap-3 py-4 sm:flex-row sm:items-center">
                  <div>
                    <p className="font-semibold">{trade.kind === "offer" ? "Shift offered for coverage" : "Swap requested"} · {displayDate(trade.starts_at.slice(0, 10))}</p>
                    <p className="mt-1 text-sm text-neutral-600">{displayTime(trade.starts_at)}–{displayTime(trade.ends_at)} · {displayPositionName(trade.position_name)}</p>
                    {trade.status === "pending_manager" && trade.accepted_by_name && <p className="mt-1 text-sm text-neutral-500">Accepted by {trade.accepted_by_name}; waiting for manager approval.</p>}
                    {trade.kind === "swap" && trade.trade_starts_at && <p className="mt-1 text-sm text-neutral-500">Proposed swap: {displayDate(trade.trade_starts_at.slice(0, 10))} · {displayTime(trade.trade_starts_at)}–{displayTime(trade.trade_ends_at || trade.trade_starts_at)}.</p>}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="rounded-full bg-neutral-100 px-2.5 py-1 text-xs font-semibold">{formatStatusLabel(trade.status)}</span>
                    {trade.can_cancel && <button disabled={workingId === trade.id} onClick={() => void cancel(trade)} className="rounded-lg border border-neutral-300 px-3 py-2 text-sm font-semibold hover:bg-neutral-50 disabled:opacity-50">Cancel</button>}
                  </div>
                </article>
              ))}
            </div>}
      </section>
    </section>
  );
}

export function EmployeeScheduling({ username }: { username: string }) {
  type EmployeeSection = "schedule" | "open-shifts" | "availability" | "time-off" | "shift-trades" | "messages";
  const [section, setSection] = useState<EmployeeSection>("schedule");
  const navigation = [
    { value: "schedule", label: "My shifts" },
    { value: "open-shifts", label: "Open shifts" },
    { value: "availability", label: "Availability" },
    { value: "shift-trades", label: "Shift trades" },
    { value: "time-off", label: "Time off" },
    { value: "messages", label: "Team messages" },
  ] as const;
  return (
    <>
      <WorkspaceSidebar
        workspaceLabel="Employee workspace"
        username={username}
        items={navigation}
        mobileShortcuts={["schedule", "availability", "messages"]}
        activeSection={section}
        onSelect={setSection}
        onSignOut={() => {
          localStorage.removeItem("red_cinemas_token");
          localStorage.removeItem("red_cinemas_role");
          window.location.reload();
        }}
      />
      <main className="min-h-screen bg-neutral-100 pb-[calc(6rem+env(safe-area-inset-bottom))] lg:ml-64 lg:pb-0">
        <div className="mx-auto max-w-5xl px-4 py-5 sm:px-6 sm:py-6">
        {section === "schedule" ? <EmployeePublishedSchedule username={username} />
          : section === "open-shifts" ? <EmployeeOpenShifts />
            : section === "availability" ? <EmployeeAvailability />
            : section === "shift-trades" ? <EmployeeShiftTrades />
            : section === "messages" ? <TeamMessages isManager={false} />
              : <EmployeeTimeOff />}
        </div>
      </main>
    </>
  );
}
