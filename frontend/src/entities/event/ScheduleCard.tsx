import type { EventCardData } from "./model";
import styles from "./schedule-card.module.css";

const moscow = { timeZone: "Europe/Moscow" };
const date = new Intl.DateTimeFormat("ru-RU", { ...moscow, day: "2-digit", month: "2-digit", year: "2-digit" });
const time = new Intl.DateTimeFormat("ru-RU", { ...moscow, hour: "2-digit", minute: "2-digit" });

export function shortDate(instant: string) {
  return date.format(new Date(instant));
}

function registrationLink(event: EventCardData) {
  if (event.registration_status !== "Открыта" || !event.registration_url) return;
  try {
    const url = new URL(event.registration_url);
    if (url.protocol === "https:" || url.protocol === "http:") return url.href;
  } catch {
    return;
  }
}

export function ScheduleCard({ event }: { event: EventCardData }) {
  const link = registrationLink(event);
  return (
    <article className={styles.card} data-schedule-id={event.id}>
      <div className={styles.cover}>
        <span className={styles.direction}>{event.direction}</span>
        <span>{event.price_type}</span>
      </div>
      <div className={styles.meta}>
        <time dateTime={event.starts_at}>{shortDate(event.starts_at)}{" "}
          <span>{time.format(new Date(event.starts_at))} МСК</span>
        </time>
        <span className={styles.audience}>{event.audience}</span>
      </div>
      <h3>{event.title}</h3>
      {event.event_status === "Перенесено" && <p className={styles.moved}>{event.event_status}</p>}
      <dl>
        <div><dt>Место проведения</dt><dd>{event.venue}</dd></div>
        <div><dt>Участие</dt><dd>{event.access}</dd></div>
        <div><dt>Регистрация</dt><dd>{event.registration_status}
          {event.registration_deadline && <> · до <time dateTime={event.registration_deadline}>{event.registration_deadline.split("-").reverse().join(".")}</time></>}
        </dd></div>
      </dl>
      {link && <a href={link} aria-label={`Регистрация на мероприятие «${event.title}»`}>Регистрация</a>}
    </article>
  );
}
