import { cache } from "react";
import type { EventCardData, EventDetailsData } from "./model";

const apiBase = () => process.env.DJANGO_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export async function fetchEvents(): Promise<EventCardData[] | null> {
  try {
    const url = new URL("/api/events/?limit=10", apiBase());
    const response = await fetch(url, { signal: AbortSignal.timeout(10000), cache: "no-store" });
    if (response.ok) return await response.json();
    console.error("Ошибка загрузки мероприятий", response.status);
  } catch (error) {
    console.error("Ошибка загрузки мероприятий", error);
  }
  return null;
}

export type EventLoadResult =
  | { status: "found"; event: EventDetailsData }
  | { status: "not-found" }
  | { status: "failed" };

export const fetchEvent = cache(async (id: string): Promise<EventLoadResult> => {
  try {
    const url = new URL(`/api/events/${encodeURIComponent(id)}/`, apiBase());
    const response = await fetch(url, { signal: AbortSignal.timeout(10000), cache: "no-store" });
    if (response.ok) return { status: "found", event: await response.json() };
    if (response.status === 404) return { status: "not-found" };
    console.error("Ошибка загрузки мероприятия", response.status);
  } catch (error) {
    console.error("Ошибка загрузки мероприятия", error);
  }
  return { status: "failed" };
});
