"use client";

import { useTransition, type FocusEvent } from "react";
import { useRouter } from "next/navigation";
import type { EventFilter, FilterOptions } from "../entities/event/filter";
import type { EventCardData, EventCategory } from "../entities/event/model";
import { EventCarousel } from "../widgets/event-carousel/EventCarousel";
import { EventAfisha } from "./EventAfisha";
import styles from "./event-program.module.css";

// On short screens, reveal the carousel controls before pinning the panel.
function observePanelHeight(panel: HTMLDivElement | null) {
  if (!panel) return;
  const observer = new ResizeObserver(() => {
    panel.style.setProperty("--panel-height", `${panel.offsetHeight}px`);
  });
  observer.observe(panel);
  return () => observer.disconnect();
}

function revealCarouselControl(event: FocusEvent<HTMLDivElement>) {
  const panel = event.currentTarget;
  const control = event.target;
  if (!control.matches(":focus-visible")) return;
  // Native focus scrolling can leave a sticky control underneath the schedule.
  requestAnimationFrame(() => {
    if (document.activeElement !== control || getComputedStyle(panel).position !== "sticky") return;
    const rect = control.getBoundingClientRect();
    const front = document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2);
    if (control.contains(front)) return;
    const intro = panel.parentElement!;
    const pinTop = parseFloat(getComputedStyle(panel).top);
    window.scrollTo({ top: window.scrollY + intro.getBoundingClientRect().top - pinTop, behavior: "instant" });
  });
}

export function EventProgram({ upcoming, schedule, filter, filterOptions, categories }: {
  upcoming: EventCardData[] | null;
  schedule: EventCardData[] | null;
  filter: EventFilter;
  filterOptions: FilterOptions;
  categories: EventCategory[];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const afisha = <EventAfisha events={schedule} filter={filter} filterOptions={filterOptions} categories={categories} />;

  if (upcoming && upcoming.length > 0) {
    return (
      <div className={styles.program}>
        <div className={styles.intro}>
          <div className={styles.panel} ref={observePanelHeight} onFocusCapture={revealCarouselControl}>
            <EventCarousel events={upcoming} />
          </div>
        </div>
        <div className={styles.paper}>{afisha}</div>
      </div>
    );
  }

  return (
    <>
      <EventCarousel>
        <p role="status">{pending ? "Загружаем мероприятия…"
          : upcoming === null ? "Не удалось загрузить мероприятия." : "Мероприятий пока нет."}</p>
        {upcoming === null && (
          <button type="button" disabled={pending} onClick={() => startTransition(() => router.refresh())}>Повторить запрос</button>
        )}
      </EventCarousel>
      {afisha}
    </>
  );
}
