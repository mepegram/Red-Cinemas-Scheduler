import { FormEvent, useEffect, useState } from "react";
import { apiRequest } from "./lib/api";
import { displayPositionName } from "./lib/presentation";
import { ManagerChecklists } from "./ManagerChecklists";
import {
  EmployeeAvailability,
  EmployeeScheduling,
  ManagerCalendarSettings,
  ManagerAvailabilityRequests,
  ManagerOwnSchedule,
  ManagerOpenShiftRequests,
  ManagerScheduling,
  ManagerShiftTradeRequests,
  ManagerTimeOffRequests,
} from "./Scheduling";
import { WorkspaceSidebar } from "./WorkspaceSidebar";
import { TeamMessages } from "./TeamMessages";

type Role = "MANAGER" | "EMPLOYEE";
type ManagerSection = "schedule" | "my-shifts" | "availability" | "availability-requests" | "employees" | "checklists" | "time-off" | "shift-trades" | "open-shifts" | "hours-holidays" | "messages";

const MANAGER_NAVIGATION = [
  { value: "schedule", label: "Schedule" },
  { value: "my-shifts", label: "My shifts" },
  { value: "availability", label: "Availability" },
  { value: "availability-requests", label: "Availability requests" },
  { value: "employees", label: "Employees" },
  { value: "checklists", label: "Checklists" },
  { value: "hours-holidays", label: "Hours & holidays" },
  { value: "open-shifts", label: "Open shifts" },
  { value: "shift-trades", label: "Shift trades" },
  { value: "time-off", label: "Time off" },
  { value: "messages", label: "Team messages" },
] as const;

type Session = {
  access_token: string;
  role: Role;
};

type Employee = {
  id: number;
  first_name: string;
  last_name: string;
  employee_id?: string | null;
  phone?: string | null;
  active: boolean;
  has_account?: boolean;
  positions: Position[];
};

type Position = {
  id: number;
  name: string;
  active: boolean;
};

type User = {
  id: number;
  username: string;
  email?: string | null;
  role: Role;
  employee_profile: Employee | null;
};

function setSession(session: Session) {
  localStorage.setItem("red_cinemas_token", session.access_token);
  localStorage.setItem("red_cinemas_role", session.role);
}

function clearSession() {
  localStorage.removeItem("red_cinemas_token");
  localStorage.removeItem("red_cinemas_role");
}

function signOut() {
  clearSession();
  window.location.reload();
}

function AuthPage({ onAuthenticated }: { onAuthenticated: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      const path = mode === "login" ? "/api/auth/login" : "/api/auth/register";
      const payload = mode === "login"
        ? { username: form.get("username"), password: form.get("password") }
        : {
            invitation_code: form.get("invitation"),
            username: form.get("username"),
            password: form.get("password"),
          };
      const session = await apiRequest<Session>(path, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setSession(session);
      onAuthenticated();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-screen lg:grid-cols-[1fr_420px]">
      <section className="hidden bg-neutral-950 text-white lg:flex lg:flex-col lg:justify-between lg:p-12">
        <div className="flex items-center gap-3">
          <img src="/red-cinemas-logo.png" alt="Red Cinemas" className="h-20 w-20 rounded-md object-contain" />
          <p className="text-sm text-neutral-400">Workforce platform</p>
        </div>
        <div>
          <p className="mb-3 text-sm font-semibold uppercase tracking-[0.2em] text-redcinema-500">Scheduling, simplified</p>
          <h1 className="max-w-xl text-5xl font-bold leading-tight">Every shift, every team member, clearly managed.</h1>
        </div>
        <p className="text-sm text-neutral-500">Manager and employee access</p>
      </section>
      <section className="flex items-center justify-center bg-white px-6 py-12">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <img src="/red-cinemas-logo.png" alt="Red Cinemas" className="h-16 w-16 rounded-md object-contain" />
            <p className="text-sm text-neutral-500">Workforce platform</p>
          </div>
          <h2 className="text-3xl font-bold text-neutral-950">
            {mode === "login" ? "Welcome back" : "Create your account"}
          </h2>
          <p className="mt-2 text-sm text-neutral-500">
            {mode === "login" ? "Sign in to manage or view schedules." : "Use an invitation code and create a username and password."}
          </p>
          <form className="mt-8 space-y-5" onSubmit={submit}>
            {mode === "register" && (
              <>
                <label className="block text-sm font-semibold">Invitation code
                  <input name="invitation" required className="mt-2 w-full rounded-lg border border-neutral-300 px-3 py-3 outline-none focus:border-redcinema-500" />
                </label>
              </>
            )}
            <label className="block text-sm font-semibold">Username
              <input name="username" required className="mt-2 w-full rounded-lg border border-neutral-300 px-3 py-3 outline-none focus:border-redcinema-500" />
            </label>
            <label className="block text-sm font-semibold">Password
              <input name="password" type="password" minLength={8} required className="mt-2 w-full rounded-lg border border-neutral-300 px-3 py-3 outline-none focus:border-redcinema-500" />
            </label>
            {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
            <button disabled={busy} className="w-full rounded-lg bg-redcinema-600 px-4 py-3 font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">
              {busy ? "Please wait..." : mode === "login" ? "Sign in" : "Register"}
            </button>
          </form>
          <button className="mt-6 text-sm font-semibold text-redcinema-600" onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? "Have an invitation? Create an account" : "Already registered? Sign in"}
          </button>
        </div>
      </section>
    </main>
  );
}

function ManagerDashboard({ user }: { user: User }) {
  const [section, setSection] = useState<ManagerSection>("schedule");
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [filter, setFilter] = useState<"all" | "active" | "inactive">("all");
  const [search, setSearch] = useState("");
  const [showAddEmployee, setShowAddEmployee] = useState(false);
  const [editingEmployee, setEditingEmployee] = useState<Employee | null>(null);
  const [invitation, setInvitation] = useState<{ employeeName: string; role: Role; code: string; expiresAt: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest<Employee[]>("/api/employees"),
      apiRequest<Position[]>("/api/employees/positions"),
    ])
      .then(([nextEmployees, nextPositions]) => {
        setEmployees(nextEmployees);
        setPositions(nextPositions);
      })
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load employees."));
  }, []);

  const activeCount = employees.filter((employee) => employee.active).length;
  const visibleEmployees = employees.filter((employee) => {
    const matchesFilter = filter === "all"
      || (filter === "active" && employee.active)
      || (filter === "inactive" && !employee.active);
    const query = search.trim().toLowerCase();
    const matchesSearch = !query || [
      employee.first_name,
      employee.last_name,
      employee.employee_id || "",
      employee.phone || "",
      ...employee.positions.map((position) => position.name),
    ].some((value) => value.toLowerCase().includes(query));
    return matchesFilter && matchesSearch;
  });

  async function addEmployee(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    const form = new FormData(event.currentTarget);
    const payload = {
      first_name: String(form.get("first_name") || "").trim(),
      last_name: String(form.get("last_name") || "").trim(),
      phone: String(form.get("phone") || "").trim() || null,
      position_ids: form.getAll("position_ids").map(Number),
    };
    try {
      const employee = await apiRequest<Employee>("/api/employees", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setEmployees((current) => [...current, employee].sort((a, b) =>
        a.last_name.localeCompare(b.last_name) || a.first_name.localeCompare(b.first_name),
      ));
      setShowAddEmployee(false);
      setNotice(`${employee.first_name} ${employee.last_name} was added to the team.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not add employee.");
    } finally {
      setBusy(false);
    }
  }

  async function updateEmployeeName(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editingEmployee) return;
    setBusy(true);
    setError("");
    setNotice("");
    const form = new FormData(event.currentTarget);
    const payload = {
      first_name: String(form.get("first_name") || "").trim(),
      last_name: String(form.get("last_name") || "").trim(),
    };
    try {
      const updated = await apiRequest<Employee>(`/api/employees/${editingEmployee.id}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setEmployees((current) => current
        .map((employee) => employee.id === updated.id ? { ...employee, ...updated } : employee)
        .sort((a, b) =>
          a.last_name.localeCompare(b.last_name) || a.first_name.localeCompare(b.first_name),
        ));
      setEditingEmployee(null);
      setNotice(`Updated the name to ${updated.first_name} ${updated.last_name}.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update employee name.");
    } finally {
      setBusy(false);
    }
  }

  async function setEmployeeActive(employee: Employee, active: boolean) {
    setError("");
    setNotice("");
    try {
      if (!active && !window.confirm(`Remove ${employee.first_name} ${employee.last_name} from active employees? Their account access will be disabled.`)) {
        return;
      }
      if (!active) {
        await apiRequest<null>(`/api/employees/${employee.id}`, { method: "DELETE" });
      } else {
        await apiRequest<Employee>(`/api/employees/${employee.id}`, {
          method: "PATCH",
          body: JSON.stringify({ active: true }),
        });
      }
      setEmployees((current) => current.map((item) =>
        item.id === employee.id ? { ...item, active } : item,
      ));
      if (!active && filter === "active") setFilter("inactive");
      if (active && filter === "inactive") setFilter("active");
      setNotice(active
        ? `${employee.first_name} ${employee.last_name} was reactivated.`
        : `${employee.first_name} ${employee.last_name} was removed from active employees.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update employee status.");
    }
  }

  async function createInvitation(employee: Employee, role: Role = "EMPLOYEE") {
    setError("");
    setNotice("");
    try {
      const result = await apiRequest<{ code: string; expires_at: string }>(
        `/api/employees/${employee.id}/invitations`,
        { method: "POST", body: JSON.stringify({ role }) },
      );
      setInvitation({
        employeeName: `${employee.first_name} ${employee.last_name}`,
        role,
        code: result.code,
        expiresAt: result.expires_at,
      });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not create an invitation.");
    }
  }

  async function copyInvitationCode() {
    if (!invitation) return;
    try {
      await navigator.clipboard.writeText(invitation.code);
      setNotice("Invitation code copied.");
    } catch {
      setError("Could not copy the invitation code. Select and copy it manually.");
    }
  }

  function employeeActions(employee: Employee) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setEditingEmployee(employee)}
          className="min-h-10 rounded-lg border border-neutral-200 px-3 py-2 text-xs font-semibold text-neutral-700 hover:bg-neutral-50"
        >
          Edit name
        </button>
        {employee.active && !employee.has_account && (
          <>
            <button onClick={() => void createInvitation(employee)} className="min-h-10 rounded-lg px-3 py-2 text-xs font-semibold text-redcinema-700 hover:bg-red-50">
              {employee.positions.some((position) => position.name.toLowerCase() === "manager") ? "Invite employee" : "Invite"}
            </button>
            {employee.positions.some((position) => position.name.toLowerCase() === "manager") && (
              <button onClick={() => void createInvitation(employee, "MANAGER")} className="min-h-10 rounded-lg px-3 py-2 text-xs font-semibold text-neutral-700 hover:bg-neutral-100">Invite manager</button>
            )}
          </>
        )}
        {employee.active && employee.has_account && <span className="px-2 text-xs text-neutral-400">Account ready</span>}
        {employee.active ? (
          <button onClick={() => void setEmployeeActive(employee, false)} className="min-h-10 rounded-lg px-3 py-2 text-xs font-semibold text-neutral-500 hover:bg-red-50 hover:text-red-700">Remove</button>
        ) : (
          <button onClick={() => void setEmployeeActive(employee, true)} className="min-h-10 rounded-lg px-3 py-2 text-xs font-semibold text-redcinema-700 hover:bg-red-50">Reactivate</button>
        )}
      </div>
    );
  }

  return (
    <>
      <WorkspaceSidebar
        workspaceLabel="Manager workspace"
        username={user.username}
        items={MANAGER_NAVIGATION}
        mobileShortcuts={["schedule", "my-shifts", "messages"]}
        activeSection={section}
        onSelect={setSection}
        onSignOut={signOut}
      />
      <main className="min-h-screen bg-neutral-100 pb-[calc(6rem+env(safe-area-inset-bottom))] lg:ml-64 lg:pb-0">
        <div className={`mx-auto px-4 py-5 sm:px-6 sm:py-8 ${section === "schedule" ? "w-full" : "max-w-6xl"}`}>
        {section === "schedule" ? <ManagerScheduling />
          : section === "my-shifts" ? (
            <ManagerOwnSchedule
              username={user.username}
              managerProfile={user.employee_profile}
              employees={employees}
            />
          )
          : section === "availability" ? <EmployeeAvailability />
          : section === "availability-requests" ? <ManagerAvailabilityRequests />
          : section === "checklists" ? <ManagerChecklists />
          : section === "time-off" ? <ManagerTimeOffRequests />
            : section === "hours-holidays" ? <ManagerCalendarSettings />
            : section === "open-shifts" ? <ManagerOpenShiftRequests />
            : section === "shift-trades" ? <ManagerShiftTradeRequests />
            : section === "messages" ? <TeamMessages isManager />
              : <>
        <div className="mb-8">
          <p className="text-sm font-semibold uppercase tracking-wider text-redcinema-600">Team</p>
          <div className="mt-2 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div>
              <h1 className="text-3xl font-bold text-neutral-950">Employees</h1>
              <p className="mt-1 text-neutral-500">Manage your cinema team and employee access.</p>
              </div>
            <button onClick={() => { setError(""); setShowAddEmployee(true); }} className="rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-redcinema-700">
              + Add employee
            </button>
          </div>
        </div>
        {error && <p role="alert" className="mb-5 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        {notice && <p role="status" className="mb-5 rounded-lg border border-green-200 bg-green-50 p-3 text-sm text-green-800">{notice}</p>}
        <section className="mb-6 grid grid-cols-3 gap-2 sm:gap-4">
          <article className="rounded-xl border border-neutral-200 bg-white p-3 sm:p-5">
            <p className="text-[11px] font-medium leading-tight text-neutral-500 sm:text-sm">Active</p>
            <p className="mt-2 text-2xl font-bold sm:text-3xl">{activeCount}</p>
          </article>
          <article className="rounded-xl border border-neutral-200 bg-white p-3 sm:p-5">
            <p className="text-[11px] font-medium leading-tight text-neutral-500 sm:text-sm">Inactive</p>
            <p className="mt-2 text-2xl font-bold sm:text-3xl">{employees.length - activeCount}</p>
          </article>
          <article className="rounded-xl border border-neutral-200 bg-white p-3 sm:p-5">
            <p className="text-[11px] font-medium leading-tight text-neutral-500 sm:text-sm">Positions</p>
            <p className="mt-2 text-2xl font-bold sm:text-3xl">{positions.length}</p>
          </article>
        </section>
        <section className="overflow-hidden rounded-xl border border-neutral-200 bg-white shadow-sm">
          <div className="flex flex-col gap-3 border-b border-neutral-200 p-3 sm:p-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap gap-1" aria-label="Employee status filter">
              {(["all", "active", "inactive"] as const).map((value) => (
                <button
                  key={value}
                  onClick={() => setFilter(value)}
                  aria-pressed={filter === value}
                  className={`rounded-lg px-3 py-2 text-sm font-semibold capitalize ${filter === value ? "bg-red-50 text-redcinema-700" : "text-neutral-500 hover:bg-neutral-50"}`}
                >
                  {value}
                </button>
              ))}
            </div>
            <label className="relative block sm:w-72">
              <span className="sr-only">Search employees</span>
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search name, phone, or position"
                className="min-h-11 w-full rounded-lg border border-neutral-300 px-3 py-2.5 text-sm outline-none focus:border-redcinema-500 focus:ring-2 focus:ring-redcinema-100"
              />
            </label>
          </div>
          {visibleEmployees.length === 0 ? (
            <div className="p-12 text-center">
              <div className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-red-50 text-xl font-bold text-redcinema-600">+</div>
              <h2 className="mt-4 font-bold text-neutral-900">{employees.length === 0 ? "Build your team" : "No employees found"}</h2>
              <p className="mt-1 text-sm text-neutral-500">
                {employees.length === 0 ? "Add your first employee to get started." : "Try another search or status filter."}
              </p>
              {employees.length === 0 && (
                <button onClick={() => setShowAddEmployee(true)} className="mt-4 text-sm font-bold text-redcinema-700 hover:underline">Add an employee</button>
              )}
            </div>
          ) : (
            <>
            <div className="grid grid-cols-1 gap-3 p-3 sm:hidden">
              {visibleEmployees.map((employee) => (
                <article key={employee.id} className="rounded-xl border border-neutral-200 bg-white p-4 shadow-sm">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex min-w-0 items-center gap-3">
                      <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-[#f4eee7] font-bold text-neutral-600">
                        {employee.first_name[0]}{employee.last_name[0]}
                      </span>
                      <div className="min-w-0">
                        <p className="truncate font-bold text-neutral-900">{employee.first_name} {employee.last_name}</p>
                        <p className="mt-0.5 truncate text-xs text-neutral-500">{employee.phone || "No phone number"}</p>
                      </div>
                    </div>
                    <span className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-bold ${employee.active ? "bg-green-50 text-green-700" : "bg-neutral-100 text-neutral-600"}`}>
                      {employee.active ? "Active" : "Inactive"}
                    </span>
                  </div>
                  <p className="mt-3 text-xs font-medium text-neutral-600">
                    {employee.positions.map((position) => displayPositionName(position.name)).join(", ") || "No position"}
                  </p>
                  <div className="mt-3 border-t border-neutral-100 pt-3">
                    {employeeActions(employee)}
                  </div>
                </article>
              ))}
            </div>
            <div className="hidden overflow-x-auto sm:block">
              <table className="w-full text-left text-sm">
                <thead className="bg-neutral-50 text-xs uppercase tracking-wide text-neutral-500">
                  <tr><th className="px-5 py-3 font-semibold">Employee</th><th className="px-5 py-3 font-semibold">Position</th><th className="px-5 py-3 font-semibold">Status</th><th className="px-5 py-3 text-right font-semibold">Action</th></tr>
                </thead>
                <tbody className="divide-y divide-neutral-100">
                  {visibleEmployees.map((employee) => (
                    <tr key={employee.id} className="hover:bg-neutral-50/70">
                      <td className="whitespace-nowrap px-5 py-4">
                        <div className="flex items-center gap-3">
                          <span className="grid h-10 w-10 place-items-center rounded-full bg-neutral-100 font-bold text-neutral-600">{employee.first_name[0]}{employee.last_name[0]}</span>
                          <div><p className="font-semibold text-neutral-900">{employee.first_name} {employee.last_name}</p><p className="text-xs text-neutral-500">{employee.phone || "No phone number"}</p></div>
                        </div>
                      </td>
                      <td className="px-5 py-4 text-neutral-600">{employee.positions.map((position) => displayPositionName(position.name)).join(", ") || "No position"}</td>
                      <td className="px-5 py-4">
                        <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${employee.active ? "bg-green-50 text-green-700" : "bg-neutral-100 text-neutral-600"}`}>
                          {employee.active ? "Active" : "Inactive"}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-5 py-4 text-right">
                        <div className="flex justify-end">{employeeActions(employee)}</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            </>
          )}
        </section>
            </>}
        </div>
      </main>
      {section === "employees" && showAddEmployee && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center overflow-y-auto bg-neutral-950/50 p-4" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setShowAddEmployee(false);
        }}>
          <section role="dialog" aria-modal="true" aria-labelledby="add-employee-heading" className="my-auto w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <div><h2 id="add-employee-heading" className="text-xl font-bold">Add employee</h2><p className="mt-1 text-sm text-neutral-500">Add their details and assign their team position.</p></div>
              <button type="button" aria-label="Close" onClick={() => setShowAddEmployee(false)} className="rounded-md px-2 py-1 text-xl text-neutral-400 hover:bg-neutral-100">×</button>
            </div>
            <form onSubmit={addEmployee} className="mt-6 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-sm font-semibold">First name<input name="first_name" required maxLength={100} className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal outline-none focus:border-redcinema-500 focus:ring-2 focus:ring-redcinema-100" /></label>
                <label className="block text-sm font-semibold">Last name<input name="last_name" required maxLength={100} className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal outline-none focus:border-redcinema-500 focus:ring-2 focus:ring-redcinema-100" /></label>
              </div>
              <label className="block text-sm font-semibold">Phone number <span className="font-normal text-neutral-500">(optional)</span><input name="phone" type="tel" autoComplete="tel" maxLength={30} className="mt-1.5 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal outline-none focus:border-redcinema-500 focus:ring-2 focus:ring-redcinema-100" /></label>
              <fieldset>
                <legend className="text-sm font-semibold">Positions <span className="font-normal text-neutral-500">(optional)</span></legend>
                <div className="mt-2 flex flex-wrap gap-2">
                  {positions.map((position) => (
                    <label key={position.id} className="flex cursor-pointer items-center gap-2 rounded-lg border border-neutral-200 px-3 py-2 text-sm hover:bg-neutral-50">
                      <input type="checkbox" name="position_ids" value={position.id} className="accent-red-600" />
                      {displayPositionName(position.name)}
                    </label>
                  ))}
                  {positions.length === 0 && <p className="text-sm text-neutral-500">No positions available.</p>}
                </div>
              </fieldset>
              {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
              <div className="flex justify-end gap-3 border-t border-neutral-100 pt-4">
                <button type="button" onClick={() => setShowAddEmployee(false)} className="rounded-lg px-4 py-2.5 text-sm font-semibold text-neutral-600 hover:bg-neutral-100">Cancel</button>
                <button disabled={busy} className="rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">{busy ? "Adding..." : "Add employee"}</button>
              </div>
            </form>
          </section>
        </div>
      )}
      {section === "employees" && editingEmployee && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center overflow-y-auto bg-neutral-950/50 p-4" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setEditingEmployee(null);
        }}>
          <section role="dialog" aria-modal="true" aria-labelledby="edit-employee-heading" className="my-auto w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <div>
                <h2 id="edit-employee-heading" className="text-xl font-bold">Correct employee name</h2>
                <p className="mt-1 text-sm text-neutral-500">This updates their team profile and schedule display.</p>
              </div>
              <button type="button" aria-label="Close" onClick={() => setEditingEmployee(null)} className="rounded-md px-2 py-1 text-xl text-neutral-400 hover:bg-neutral-100">×</button>
            </div>
            <form onSubmit={updateEmployeeName} className="mt-6 space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block text-sm font-semibold">
                  First name
                  <input key={`${editingEmployee.id}-first`} name="first_name" required maxLength={100} defaultValue={editingEmployee.first_name} className="mt-1.5 min-h-11 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal outline-none focus:border-redcinema-500 focus:ring-2 focus:ring-redcinema-100" />
                </label>
                <label className="block text-sm font-semibold">
                  Last name
                  <input key={`${editingEmployee.id}-last`} name="last_name" required maxLength={100} defaultValue={editingEmployee.last_name} className="mt-1.5 min-h-11 w-full rounded-lg border border-neutral-300 px-3 py-2.5 font-normal outline-none focus:border-redcinema-500 focus:ring-2 focus:ring-redcinema-100" />
                </label>
              </div>
              {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
              <div className="flex justify-end gap-3 border-t border-neutral-100 pt-4">
                <button type="button" onClick={() => setEditingEmployee(null)} className="min-h-11 rounded-lg px-4 py-2.5 text-sm font-semibold text-neutral-600 hover:bg-neutral-100">Cancel</button>
                <button disabled={busy} className="min-h-11 rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700 disabled:opacity-60">
                  {busy ? "Saving..." : "Save name"}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
      {section === "employees" && invitation && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-neutral-950/50 p-4">
          <section role="dialog" aria-modal="true" aria-labelledby="invitation-heading" className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h2 id="invitation-heading" className="text-xl font-bold">Invite {invitation.employeeName}</h2>
            <p className="mt-2 text-sm text-neutral-600">
              Share this single-use code with them. They can choose <strong>Have an invitation? Create an account</strong> on the sign-in screen to register.
              {invitation.role === "MANAGER" && " Their manager access will be connected to this profile."}
            </p>
            <label className="mt-5 block text-sm font-semibold">Invitation code
              <input readOnly value={invitation.code} onFocus={(event) => event.currentTarget.select()} className="mt-1.5 w-full rounded-lg border border-neutral-300 bg-neutral-50 px-3 py-3 font-mono text-sm" />
            </label>
            <p className="mt-2 text-xs text-neutral-500">Expires {new Date(invitation.expiresAt).toLocaleString()}.</p>
            <div className="mt-6 flex justify-end gap-3">
              <button onClick={() => setInvitation(null)} className="rounded-lg px-4 py-2.5 text-sm font-semibold text-neutral-600 hover:bg-neutral-100">Close</button>
              <button onClick={() => void copyInvitationCode()} className="rounded-lg bg-redcinema-600 px-4 py-2.5 text-sm font-bold text-white hover:bg-redcinema-700">Copy code</button>
            </div>
          </section>
        </div>
      )}
    </>
  );
}

function EmployeeDashboard({ user }: { user: User }) {
  return <EmployeeScheduling username={user.username} />;
}

export default function App() {
  const [role, setRole] = useState<Role | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    function reloadAfterSessionChange(event: StorageEvent) {
      if (event.key === "red_cinemas_token" || event.key === null) {
        window.location.reload();
      }
    }
    window.addEventListener("storage", reloadAfterSessionChange);
    return () => window.removeEventListener("storage", reloadAfterSessionChange);
  }, []);

  useEffect(() => {
    const token = localStorage.getItem("red_cinemas_token");
    if (!token) {
      setLoading(false);
      return;
    }
    apiRequest<User>("/api/auth/me")
      .then((nextUser) => {
        setUser(nextUser);
        setRole(nextUser.role);
      })
      .catch(() => {
        clearSession();
        setRole(null);
      })
      .finally(() => setLoading(false));
  }, []);

  function authenticated() {
    apiRequest<User>("/api/auth/me")
      .then((nextUser) => {
        setUser(nextUser);
        setRole(nextUser.role);
      })
      .catch(() => {
        clearSession();
        setUser(null);
        setRole(null);
      });
  }

  if (loading) return <main className="grid min-h-screen place-items-center text-neutral-500">Loading...</main>;
  if (!role || !user) {
    return <AuthPage onAuthenticated={authenticated} />;
  }
  if (role === "MANAGER") return <ManagerDashboard user={user} />;
  return <EmployeeDashboard user={user} />;
}
