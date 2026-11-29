"use client";

import { useOptimistic, useTransition } from "react";
import { usePathname, useRouter } from "next/navigation";
import { emptyEventFilter, eventFilterSearchParams, type EventFilter, type FilterOptions } from "../entities/event/filter";
import type { EventCardData, EventCategory } from "../entities/event/model";
import { EventFilterBar } from "../features/event-filter/EventFilterBar";
import { EventSchedule } from "../widgets/event-schedule/EventSchedule";
import styles from "./event-program.module.css";

/** «Афиша»: заголовок, панель фильтров и подборка по фильтру из адреса страницы. */
export function EventAfisha({ events, filter, filterOptions, categories }: {
  events: EventCardData[] | null;
  filter: EventFilter;
  filterOptions: FilterOptions;
  categories: EventCategory[];
}) {
  const router = useRouter();
  const pathname = usePathname();
  const [pending, startTransition] = useTransition();
  // Панель сразу показывает выбранное, пока сервер готовит новую подборку; повторные отметки не теряются.
  const [shownFilter, showFilter] = useOptimistic(filter);

  function applyFilter(next: EventFilter) {
    const query = eventFilterSearchParams(next).toString();
    startTransition(() => {
      showFilter(next);
      router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
    });
  }

  function retry() {
    startTransition(() => router.refresh());
  }

  return (
    <div className={styles.afisha}>
      <h2 className={styles.afishaTitle}>Афиша</h2>
      <EventFilterBar filter={shownFilter} options={filterOptions} categories={categories} onChange={applyFilter} />
      <div className={styles.afishaResults} aria-busy={pending}>
        {events === null ? (
          <div className={styles.afishaStatus}>
            <p role="status">{pending ? "Загружаем мероприятия…" : "Не удалось загрузить афишу."}</p>
            <button type="button" disabled={pending} onClick={retry}>Повторить запрос</button>
          </div>
        ) : events.length === 0 ? (
          <div className={styles.afishaStatus}>
            <p role="status">По выбранным условиям мероприятий нет</p>
            <button type="button" disabled={pending} onClick={() => applyFilter(emptyEventFilter)}>Сбросить фильтры</button>
          </div>
        ) : (
          <EventSchedule events={events} />
        )}
      </div>
    </div>
  );
}
