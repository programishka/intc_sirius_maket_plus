import type { EventCardData } from "./model";

export async function fetchEvents(signal: AbortSignal): Promise<EventCardData[]> {
  const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
  const url = new URL("/api/events/?limit=10", base);
  const response = await fetch(url, { signal, cache: "no-store" });
  if (!response.ok) throw new Error(`Ошибка загрузки мероприятий (${response.status})`);
  return response.json();
}
