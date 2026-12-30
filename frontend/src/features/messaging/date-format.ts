const DAY_SEPARATOR_FORMATTER = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "long",
  year: "numeric",
});

const BUBBLE_TIME_FORMATTER = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function toDate(value: string | Date): Date {
  return value instanceof Date ? value : new Date(value);
}

function padTwo(value: number): string {
  return String(value).padStart(2, "0");
}

export function getLocalDayKey(value: string | Date): string {
  const date = toDate(value);
  return `${date.getFullYear()}-${padTwo(date.getMonth() + 1)}-${padTwo(date.getDate())}`;
}

export function formatDaySeparatorLabel(value: string | Date, now: Date = new Date()): string {
  const date = toDate(value);
  const targetKey = getLocalDayKey(date);
  const todayKey = getLocalDayKey(now);

  if (targetKey === todayKey) {
    return "Today";
  }

  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  if (targetKey === getLocalDayKey(yesterday)) {
    return "Yesterday";
  }

  return DAY_SEPARATOR_FORMATTER.format(date);
}

export function formatBubbleTime(value: string | Date): string {
  return BUBBLE_TIME_FORMATTER.format(toDate(value));
}

export function formatFullDateTime(value: string | Date): string {
  const date = toDate(value);
  return `${DAY_SEPARATOR_FORMATTER.format(date)}, ${BUBBLE_TIME_FORMATTER.format(date)}`;
}

export function formatRelativeDateTime(value: string | Date, now: Date = new Date()): string {
  const date = toDate(value);
  return `${formatDaySeparatorLabel(date, now)}, ${formatBubbleTime(date)}`;
}

export function formatLastSeenLabel(value: string | Date, now: Date = new Date()): string {
  return `Last seen ${formatRelativeDateTime(value, now)}`;
}

export function formatTypingLabel(
  typers: readonly { readonly displayName: string }[],
): string | null {
  const [first, second] = typers;
  if (!first) {
    return null;
  }
  if (!second) {
    return `${first.displayName} is typing...`;
  }
  if (typers.length === 2) {
    return `${first.displayName} and ${second.displayName} are typing...`;
  }
  return "Several people are typing...";
}

export function formatSidebarActivityTime(value: string | Date, now: Date = new Date()): string {
  const date = toDate(value);
  const label = formatDaySeparatorLabel(date, now);
  if (label === "Today") {
    return formatBubbleTime(date);
  }
  return label;
}
