import { describe, expect, it } from "vitest";
import {
  formatBubbleTime,
  formatDaySeparatorLabel,
  formatFullDateTime,
  formatSidebarActivityTime,
  getLocalDayKey,
} from "@/features/messaging/date-format";

describe("date-format", () => {
  it("groups timestamps by local calendar day key", () => {
    const morning = new Date(2026, 11, 21, 0, 5, 0);
    const night = new Date(2026, 11, 21, 23, 59, 59);
    const nextDay = new Date(2026, 11, 22, 0, 0, 0);

    expect(getLocalDayKey(morning)).toBe("2026-12-21");
    expect(getLocalDayKey(night)).toBe("2026-12-21");
    expect(getLocalDayKey(nextDay)).toBe("2026-12-22");
    expect(getLocalDayKey(morning.toISOString())).toBe("2026-12-21");
  });

  it("formats Today, Yesterday, and explicit date labels across local midnight boundaries", () => {
    const now = new Date(2026, 11, 26, 10, 30, 0);
    const todayEarly = new Date(2026, 11, 26, 0, 1, 0);
    const yesterdayLate = new Date(2026, 11, 25, 23, 59, 0);
    const yesterdayEarly = new Date(2026, 11, 25, 0, 0, 0);
    const olderDate = new Date(2026, 11, 21, 14, 5, 0);

    expect(formatDaySeparatorLabel(todayEarly, now)).toBe("Today");
    expect(formatDaySeparatorLabel(yesterdayLate, now)).toBe("Yesterday");
    expect(formatDaySeparatorLabel(yesterdayEarly, now)).toBe("Yesterday");
    expect(formatDaySeparatorLabel(olderDate, now)).toBe("21 December 2026");
  });

  it("handles Yesterday correctly across month and year boundaries", () => {
    const janFirst = new Date(2027, 0, 1, 0, 15, 0);
    const decThirtyFirst = new Date(2026, 11, 31, 23, 45, 0);
    const decThirtieth = new Date(2026, 11, 30, 12, 0, 0);

    expect(formatDaySeparatorLabel(decThirtyFirst, janFirst)).toBe("Yesterday");
    expect(formatDaySeparatorLabel(decThirtieth, janFirst)).toBe("30 December 2026");
  });

  it("formats 24-hour bubble times with h23 so midnight is 00:05 and never 24:05", () => {
    const midnight = new Date(2026, 11, 21, 0, 5, 0);
    const afternoon = new Date(2026, 11, 21, 14, 5, 0);
    const lateNight = new Date(2026, 11, 21, 23, 59, 0);

    expect(formatBubbleTime(midnight)).toBe("00:05");
    expect(formatBubbleTime(afternoon)).toBe("14:05");
    expect(formatBubbleTime(lateNight)).toBe("23:59");
    expect(formatBubbleTime(afternoon.toISOString())).toBe("14:05");
  });

  it("formats full inspectable date and 24-hour time string", () => {
    const afternoon = new Date(2026, 11, 21, 14, 5, 0);
    const midnight = new Date(2026, 0, 3, 0, 5, 0);

    expect(formatFullDateTime(afternoon)).toBe("21 December 2026, 14:05");
    expect(formatFullDateTime(midnight)).toBe("3 January 2026, 00:05");
  });

  it("formats sidebar activity time as HH:MM today, Yesterday, or full date", () => {
    const now = new Date(2026, 11, 26, 15, 30, 0);
    const todayMidnight = new Date(2026, 11, 26, 0, 5, 0);
    const todayAfternoon = new Date(2026, 11, 26, 14, 5, 0);
    const yesterdayLate = new Date(2026, 11, 25, 23, 59, 0);
    const olderDate = new Date(2026, 11, 21, 14, 5, 0);

    expect(formatSidebarActivityTime(todayMidnight, now)).toBe("00:05");
    expect(formatSidebarActivityTime(todayAfternoon, now)).toBe("14:05");
    expect(formatSidebarActivityTime(todayAfternoon.toISOString(), now)).toBe("14:05");
    expect(formatSidebarActivityTime(yesterdayLate, now)).toBe("Yesterday");
    expect(formatSidebarActivityTime(olderDate, now)).toBe("21 December 2026");
  });
});
