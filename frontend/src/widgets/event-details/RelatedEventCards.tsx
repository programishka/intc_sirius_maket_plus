"use client";

import { EventCard } from "../../entities/event/EventCard";
import { eventPagePath, type EventCardData } from "../../entities/event/model";
import styles from "./related-events.module.css";

export function RelatedEventCards({ events }: { events: EventCardData[] }) {
  return (
    <section aria-labelledby="related-events-heading" className={styles.section}>
      <h2 id="related-events-heading" className={styles.heading}>Смотрите также</h2>
      <ul className={styles.cards}>
        {events.map(event => (
          <li key={event.id}>
            <EventCard event={event} href={eventPagePath(event.id)} hide={["audience", "participation"]} />
          </li>
        ))}
      </ul>
    </section>
  );
}
