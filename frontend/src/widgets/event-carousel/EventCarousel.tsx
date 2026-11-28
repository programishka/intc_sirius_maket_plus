"use client";

import { useEffect, useState } from "react";
import { EventTrack } from "./EventTrack";
import { fetchEvents } from "../../entities/event/api";
import type { EventCardData } from "../../entities/event/model";
import styles from "./carousel.module.css";

type Feed = { state: "loading" | "error" } | { state: "ready"; events: EventCardData[] };

export function EventCarousel() {
  const [feed, setFeed] = useState<Feed>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]);
    fetchEvents(signal).then(
      events => { if (!controller.signal.aborted) setFeed({ state: "ready", events }); },
      () => { if (!controller.signal.aborted) setFeed({ state: "error" }); },
    );
    return () => controller.abort();
  }, [attempt]);

  return (
    <section className={styles.section} aria-labelledby="events-heading">
      <h2 id="events-heading">Афиша мероприятий</h2>
      {feed.state === "loading" && <p role="status">Загружаем мероприятия…</p>}
      {feed.state === "error" && <div>
        <p role="status">Не удалось загрузить мероприятия.</p>
        <button type="button" onClick={() => {
          setFeed({ state: "loading" });
          setAttempt(value => value + 1);
        }}>Повторить запрос</button>
      </div>}
      {feed.state === "ready" && (feed.events.length > 0
        ? <EventTrack events={feed.events} />
        : <p role="status">Мероприятий пока нет.</p>)}
    </section>
  );
}
