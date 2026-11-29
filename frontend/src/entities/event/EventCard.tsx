import Link from "next/link";
import { useState, type ReactNode } from "react";
import type { EventCardData } from "./model";
import styles from "./event-card.module.css";

const moscow = { timeZone: "Europe/Moscow" };
const date = new Intl.DateTimeFormat("ru-RU", { ...moscow, day: "2-digit", month: "2-digit" });
const time = new Intl.DateTimeFormat("ru-RU", { ...moscow, hour: "2-digit", minute: "2-digit" });
const registration = { Открыта: "Регистрация открыта", Закрыта: "Регистрация закрыта", Скоро: "Регистрация скоро" };

export function EventPoster({ event, action, href, compact = false }: { event: EventCardData; action?: ReactNode; href?: string; compact?: boolean }) {
  const [failedImages, setFailedImages] = useState<string[]>([]);
  const cover = [event.images?.[0], event.promo_image].find(src => src && !failedImages.includes(src));
  const start = new Date(event.starts_at);
  const end = new Date(event.ends_at);
  const sameDay = date.format(start) === date.format(end);
  const place = [...new Set([event.city, event.venue])].filter(part => part && part !== event.format);

  return (
    <div className={compact ? `${styles.poster} ${styles.compact}` : styles.poster}>
      {cover && <img key={cover} className={styles.image} src={cover} alt="" decoding="async" loading={compact ? "lazy" : "eager"}
        onError={() => setFailedImages(previous => [...previous, cover])} />}
      <div className={styles.kicker}>
        <span className={styles.direction}>{event.direction}</span>
        <span>{event.price_type}</span>
      </div>
      <div className={styles.information}>
        <div className={styles.when}>
          <time dateTime={event.starts_at}>{date.format(start)} <span>{time.format(start)}</span></time>
          {!compact && <>– <time dateTime={event.ends_at}>{!sameDay && date.format(end) + " "}{time.format(end)}</time></>}
          {" "}<span>МСК</span>
          <span>{event.format}</span>
        </div>
        <h3>{href
          ? <Link className={styles.titleLink} href={href} draggable={false} data-event-link>{event.title}</Link>
          : event.title}</h3>
        {event.short_description && <p className={styles.description}>{event.short_description}</p>}
        {compact && <p className={styles.audience}>{event.audience}</p>}
        <div className={styles.statuses}>
          {(!compact || event.event_status === "Перенесено") && <span>{event.event_status}</span>}
          {!compact && <span>{registration[event.registration_status]}</span>}
        </div>
        <div className={styles.bottom}>
          {place.length > 0 && <p className={styles.place}>
            <svg viewBox="0 0 20 24" aria-hidden="true">
              <path d="M18 9c0 6-8 13-8 13S2 15 2 9a8 8 0 1 1 16 0Z" />
              <circle cx="10" cy="9" r="3" />
            </svg>
            <span>{place.join(" · ")}</span>
          </p>}
          {action && <div className={styles.action}>{action}</div>}
        </div>
      </div>
    </div>
  );
}

export function EventCard({ event, action, href }: { event: EventCardData; action?: ReactNode; href?: string }) {
  return <article className={styles.card} data-event-id={event.id}><EventPoster event={event} action={action} href={href} /></article>;
}
