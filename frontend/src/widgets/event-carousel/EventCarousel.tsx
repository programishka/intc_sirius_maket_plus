import type { ReactNode } from "react";
import type { EventCardData } from "../../entities/event/model";
import { NeuralBackground } from "../../shared/ui/neural-background/NeuralBackground";
import { EventTrack } from "./EventTrack";
import styles from "./carousel.module.css";

export function EventCarousel({ events, children }: { events?: EventCardData[]; children?: ReactNode }) {
  return (
    <section className={styles.section} aria-labelledby="events-heading">
      <NeuralBackground invert />
      <h2 id="events-heading">Мероприятия этой недели</h2>
      {events ? <EventTrack events={events} /> : children}
    </section>
  );
}
