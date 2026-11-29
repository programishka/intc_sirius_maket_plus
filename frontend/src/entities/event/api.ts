import type { EventCardData } from "./model";

export async function fetchEvents(): Promise<EventCardData[] | null> {
  const base = process.env.DJANGO_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
  try {
    const url = new URL("/api/events/?limit=10", base);
    const response = await fetch(url, { signal: AbortSignal.timeout(10000), cache: "no-store" });
    if (response.ok) return await response.json();
    console.error("Ошибка загрузки мероприятий", response.status);
  } catch (error) {
    console.error("Ошибка загрузки мероприятий", error);
  }
  return null;
}
