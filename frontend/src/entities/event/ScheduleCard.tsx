import type { ReactNode } from "react";
import { EventPoster } from "./EventCard";
import { eventPagePath, type EventCardData } from "./model";
import styles from "./schedule-card.module.css";

export function ScheduleCard({ event, registrationAction }: { event: EventCardData; registrationAction?: ReactNode }) {
  return (
    <article className={styles.card} data-schedule-id={event.id}>
      <EventPoster event={event} action={registrationAction} href={eventPagePath(event.id)} compact />
      <dl>
        <div><dt>Место проведения</dt><dd>{event.venue}</dd></div>
        <div><dt>Участие</dt><dd>{event.access}</dd></div>
        <div><dt>Регистрация</dt><dd>{event.registration_status}
          {event.registration_deadline && <> · до <time dateTime={event.registration_deadline}>{event.registration_deadline.split("-").reverse().join(".")}</time></>}
        </dd></div>
      </dl>
    </article>
  );
}
