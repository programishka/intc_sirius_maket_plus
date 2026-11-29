import type { EventCategory } from "./model";

/** Категории вкладок афиши в порядке макета. */
export const filterCategories = ["science", "tech", "business", "education", "sport"] as const;
export type FilterCategory = Exclude<EventCategory, "neutral">;

/** Группы меню «Фильтр»; ключ совпадает с параметром адреса и API. */
export const filterGroups = ["format", "access", "price", "registration", "type", "status"] as const;
export type FilterGroup = (typeof filterGroups)[number];

export type FilterOptions = Record<FilterGroup, string[]>;

/** Значения групп, которые не зависят от каталога. Остальные группы приходят из API. */
export const fixedFilterValues = {
  format: ["Офлайн", "Онлайн", "Гибрид"],
  registration: ["Открыта", "Скоро", "Закрыта"],
  status: ["Запланировано", "Перенесено", "Завершено", "Отменено"],
} satisfies Partial<FilterOptions>;

export const maxQueryLength = 100;

export interface EventFilter {
  category?: FilterCategory;
  values: Record<FilterGroup, string[]>;
  q: string;
  /** Календарные даты по Москве в формате YYYY-MM-DD; обе входят в период. */
  from?: string;
  to?: string;
}

type RawParams = URLSearchParams | Record<string, string | string[] | undefined>;

export const emptyEventFilter: EventFilter = {
  values: { format: [], access: [], price: [], registration: [], type: [], status: [] },
  q: "",
};

/**
 * Фильтр афиши из параметров адреса. Неизвестную категорию, значения вне фиксированных списков,
 * несуществующие даты, обратный период и слишком длинный поиск отбрасывает, а не превращает в ошибку.
 */
export function parseEventFilter(params: RawParams): EventFilter {
  const read = paramReader(params);
  const category = read("category")[0];
  const q = (read("q")[0] ?? "").trim();
  let from = validDate(read("from")[0]);
  let to = validDate(read("to")[0]);
  if (from && to && from > to) from = to = undefined;

  return {
    category: filterCategories.find(known => known === category),
    values: Object.fromEntries(filterGroups.map(group => [group, groupValues(group, read(group))])) as EventFilter["values"],
    q: q.length <= maxQueryLength ? q : "",
    from,
    to,
  };
}

/** Параметры адреса и запроса к API в стабильном порядке ключей. */
export function eventFilterSearchParams(filter: EventFilter): URLSearchParams {
  const params = new URLSearchParams();
  if (filter.category) params.append("category", filter.category);
  for (const group of filterGroups) {
    for (const value of filter.values[group]) params.append(group, value);
  }
  if (filter.q) params.append("q", filter.q);
  if (filter.from) params.append("from", filter.from);
  if (filter.to) params.append("to", filter.to);
  return params;
}

/** Сколько значений отмечено в меню «Фильтр»; категория, поиск и период считаются отдельно. */
export function selectedValueCount(filter: EventFilter): number {
  return filterGroups.reduce((count, group) => count + filter.values[group].length, 0);
}

export function isFilterEmpty(filter: EventFilter): boolean {
  return eventFilterSearchParams(filter).size === 0;
}

function paramReader(params: RawParams) {
  if (params instanceof URLSearchParams) return (name: string) => params.getAll(name);
  return (name: string) => {
    const value = params[name];
    return value === undefined ? [] : Array.isArray(value) ? value : [value];
  };
}

function groupValues(group: FilterGroup, raw: string[]): string[] {
  const known: readonly string[] | undefined = (fixedFilterValues as Partial<FilterOptions>)[group];
  const values = raw.filter(value => value !== "" && (!known || known.includes(value)));
  return [...new Set(values)];
}

function validDate(raw: string | undefined): string | undefined {
  if (!raw || !/^\d{4}-\d{2}-\d{2}$/.test(raw)) return undefined;
  const [year, month, day] = raw.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day ? raw : undefined;
}
