import type { ReactNode } from "react";
import type { EventCardData } from "../../entities/event/model";
import { EventTrack } from "./EventTrack";
import styles from "./carousel.module.css";

export function EventCarousel({ events, children }: { events?: EventCardData[]; children?: ReactNode }) {
  return (
    <section className={styles.section} aria-labelledby="events-heading">
      <h2 id="events-heading">Афиша мероприятий</h2>
      {events ? <EventTrack events={events} /> : children}
    </section>
  );
}
