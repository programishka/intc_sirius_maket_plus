import type { EventCardData } from "./model";
import styles from "./event-card.module.css";

const options = { timeZone: "Europe/Moscow" };
const date = new Intl.DateTimeFormat("ru-RU", { ...options, day: "numeric", month: "long", year: "numeric" });
const time = new Intl.DateTimeFormat("ru-RU", { ...options, hour: "2-digit", minute: "2-digit" });
const registration = { Открыта: "Регистрация открыта", Закрыта: "Регистрация закрыта", Скоро: "Регистрация скоро" };
const tones = [styles.iris, styles.pine, styles.earth, styles.ocean];

export function EventCard({ event }: { event: EventCardData }) {
  const start = new Date(event.starts_at);
  const end = new Date(event.ends_at);
  const sameDay = date.format(start) === date.format(end);
  const place = [...new Set([event.city, event.venue])].filter(part => part && part !== event.format);
  const tone = Array.from(event.id).reduce((sum, char) => sum + char.charCodeAt(0), 0) % tones.length;

  return (
    <article className={`${styles.card} ${tones[tone]}`} data-event-id={event.id}>
      <div className={styles.kicker}><span>{event.event_type}</span><span>{event.format}</span></div>
      <div className={styles.heading}>
        <p>{event.direction}</p>
        <h3>{event.title}</h3>
      </div>
      <div className={styles.details}>
        <p><time dateTime={event.starts_at}>{date.format(start)} · {time.format(start)}</time>
          {" – "}<time dateTime={event.ends_at}>{!sameDay && date.format(end) + " · "}{time.format(end)}</time> МСК</p>
        {place.length > 0 && <p>{place.join(" · ")}</p>}
      </div>
      <div className={styles.statuses}>
        <span>{event.event_status}</span>
        <span>{registration[event.registration_status]}</span>
      </div>
    </article>
  );
}
