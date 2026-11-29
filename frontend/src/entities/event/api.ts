import { cache } from "react";
import { emptyEventFilter, eventFilterSearchParams, fixedFilterValues, type EventFilter, type FilterOptions } from "./filter";
import { eventCategoryColors, type EventCardData, type EventCategory, type EventDetailsData } from "./model";

const apiBase = () => process.env.DJANGO_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const categorySlug = /^[A-Za-z0-9_-]{1,50}$/;

/** Подборка событий по фильтру афиши; без фильтра — ближайшие предстоящие. */
export async function fetchEvents(filter: EventFilter = emptyEventFilter, limit = 10): Promise<EventCardData[] | null> {
  try {
    const params = eventFilterSearchParams(filter);
    params.append("limit", String(limit));
    const url = new URL(`/api/events/?${params}`, apiBase());
    const response = await fetch(url, { signal: AbortSignal.timeout(10000), cache: "no-store" });
    if (response.ok) return await response.json();
    console.error("Ошибка загрузки мероприятий", response.status);
  } catch (error) {
    console.error("Ошибка загрузки мероприятий", error);
  }
  return null;
}

/** Карточки из группы афиши, затем того же типа и из общего списка. */
export async function fetchRelatedEvents(event: Pick<EventCardData, "id" | "category" | "event_type">) {
  const limit = 3;
  const filters: EventFilter[] = [];
  if (event.category && event.category !== "neutral") {
    filters.push({ ...emptyEventFilter, category: event.category });
  }
  if (event.event_type) {
    filters.push({ ...emptyEventFilter, values: { ...emptyEventFilter.values, type: [event.event_type] } });
  }
  filters.push(emptyEventFilter);

  const related = new Map<string, EventCardData>();
  for (const filter of filters) {
    // Одна лишняя запись нужна на случай, если в выдачу попало открытое событие.
    const matches = await fetchEvents(filter, limit + 1);
    if (!Array.isArray(matches)) break;
    for (const card of matches) {
      if (card.id === event.id || related.has(card.id)) continue;
      related.set(card.id, card);
      if (related.size === limit) return [...related.values()];
    }
  }
  return [...related.values()];
}

/** Значения меню фильтров. Если запрос не удался, остаются фиксированные списки и пустые группы каталога. */
export async function fetchEventFilterOptions(): Promise<FilterOptions> {
  try {
    const url = new URL("/api/event-filters/", apiBase());
    const response = await fetch(url, { signal: AbortSignal.timeout(10000), cache: "no-store" });
    if (response.ok) return await response.json();
    console.error("Ошибка загрузки значений фильтров", response.status);
  } catch (error) {
    console.error("Ошибка загрузки значений фильтров", error);
  }
  return { ...fixedFilterValues, access: [], price: [], type: [] };
}

/** Справочник в порядке вкладок. При сбое остаётся вкладка «Все события». */
export async function fetchEventCategories(): Promise<EventCategory[]> {
  try {
    const url = new URL("/api/event-categories/", apiBase());
    const response = await fetch(url, { signal: AbortSignal.timeout(10000), cache: "no-store" });
    const categories: unknown = response.ok ? await response.json() : null;
    if (isCategoryDirectory(categories)) return categories;
    console.error("Не удалось загрузить справочник категорий", response.status);
  } catch (error) {
    console.error("Не удалось загрузить справочник категорий", error);
  }
  return [];
}

function isCategoryDirectory(value: unknown): value is EventCategory[] {
  if (!Array.isArray(value) || !value.every(isEventCategory)) return false;
  return new Set(value.map(category => category.slug)).size === value.length;
}

function isEventCategory(value: unknown): value is EventCategory {
  if (typeof value !== "object" || value === null) return false;
  const { slug, name, color } = value as Record<string, unknown>;
  return typeof slug === "string" && categorySlug.test(slug) && slug !== "neutral"
    && typeof name === "string" && name.trim().length > 0
    && eventCategoryColors.some(option => option === color);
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
