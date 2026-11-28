"use client";

import { useEffect, useState } from "react";
import { fetchEvents } from "../entities/event/api";
import type { EventCardData } from "../entities/event/model";
import { EventCarousel } from "../widgets/event-carousel/EventCarousel";
import { EventSchedule } from "../widgets/event-schedule/EventSchedule";
import styles from "./event-program.module.css";

type Feed = { state: "loading" | "error" } | { state: "ready"; events: EventCardData[] };

// On short screens, reveal the carousel controls before pinning the panel.
function observePanelHeight(panel: HTMLDivElement | null) {
  if (!panel) return;
  const observer = new ResizeObserver(() => {
    panel.style.setProperty("--panel-height", `${panel.offsetHeight}px`);
  });
  observer.observe(panel);
  return () => observer.disconnect();
}

export function EventProgram() {
  const [feed, setFeed] = useState<Feed>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    // A discarded development mount should never start a second request.
    queueMicrotask(async () => {
      if (controller.signal.aborted) return;
      try {
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]);
        const events = await fetchEvents(signal);
        if (!controller.signal.aborted) setFeed({ state: "ready", events });
      } catch {
        if (!controller.signal.aborted) setFeed({ state: "error" });
      }
    });
    return () => controller.abort();
  }, [attempt]);

  if (feed.state === "ready" && feed.events.length > 0) {
    return (
      <div className={styles.program}>
        <div className={styles.intro}>
          <div className={styles.panel} ref={observePanelHeight}>
            <EventCarousel events={feed.events} />
          </div>
        </div>
        <div className={styles.paper}>
          <EventSchedule events={feed.events} />
        </div>
      </div>
    );
  }

  function retry() {
    setFeed({ state: "loading" });
    setAttempt(value => value + 1);
  }

  return (
    <EventCarousel>
      <p role="status">{feed.state === "error" ? "Не удалось загрузить мероприятия."
        : feed.state === "loading" ? "Загружаем мероприятия…" : "Мероприятий пока нет."}</p>
      {feed.state === "error" && <button type="button" onClick={retry}>Повторить запрос</button>}
    </EventCarousel>
  );
}
