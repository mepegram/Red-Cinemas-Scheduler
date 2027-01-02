import { describe, expect, it } from "vitest";
import { copyShiftToDay, moveMonth } from "./Scheduling";

describe("copyShiftToDay", () => {
  it("preserves the assigned employee, position and exact times", () => {
    expect(copyShiftToDay({
      employee_profile_id: 7,
      position_id: 2,
      starts_at: "2026-12-30T13:15:12",
      ends_at: "2026-12-30T21:15:12",
    }, "2027-01-02")).toEqual({
      employee_profile_id: 7,
      position_id: 2,
      starts_at: "2027-01-02T13:15:12",
      ends_at: "2027-01-02T21:15:12",
    });

  });

  it("keeps an open overnight shift ending the next day", () => {
    expect(copyShiftToDay({
      employee_profile_id: null,
      position_id: 1,
      starts_at: "2026-03-07T22:30:00",
      ends_at: "2026-03-08T01:15:00",
    }, "2026-03-14")).toEqual({
      employee_profile_id: null,
      position_id: 1,
      starts_at: "2026-03-14T22:30:00",
      ends_at: "2026-03-15T01:15:00",
    });
  });
});

it("navigates through months whose first day is not Sunday", () => {
  expect(moveMonth("2027-01-31", 1)).toBe("2027-02-01");
  expect(moveMonth("2027-02-01", 1)).toBe("2027-03-01");
  expect(moveMonth("2027-01-01", -1)).toBe("2026-12-01");
});
