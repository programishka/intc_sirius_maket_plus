"use client";

import { useTransition, type FocusEvent } from "react";
import { useRouter } from "next/navigation";
import type { EventCardData } from "../entities/event/model";
import { EventCarousel } from "../widgets/event-carousel/EventCarousel";
import { EventSchedule } from "../widgets/event-schedule/EventSchedule";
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

export function EventProgram({ events }: { events: EventCardData[] | null }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  if (events && events.length > 0) {
    return (
      <div className={styles.program}>
        <div className={styles.intro}>
          <div className={styles.panel} ref={observePanelHeight} onFocusCapture={revealCarouselControl}>
            <EventCarousel events={events} />
          </div>
        </div>
        <div className={styles.paper}>
          <EventSchedule events={events} />
        </div>
      </div>
    );
  }

  return (
    <EventCarousel>
      <p role="status">{pending ? "Загружаем мероприятия…"
        : events === null ? "Не удалось загрузить мероприятия." : "Мероприятий пока нет."}</p>
      {events === null && (
        <button type="button" disabled={pending} onClick={() => startTransition(() => router.refresh())}>Повторить запрос</button>
      )}
    </EventCarousel>
  );
}
