import Link from "next/link";
import { useState, type ReactNode } from "react";
import type { EventCardData } from "./model";
import { canRegister, eventStateLine } from "./presentation";
import accentStyles from "./event-accent.module.css";
import styles from "./event-card.module.css";

/** Элементы карточки, которые экран может скрыть. Обязательные элементы сюда не входят. */
export type EventCardOptionalPart = "direction" | "price" | "description" | "audience" | "participation";

const moscow = { timeZone: "Europe/Moscow" };
const date = new Intl.DateTimeFormat("ru-RU", { ...moscow, day: "2-digit", month: "2-digit" });
const time = new Intl.DateTimeFormat("ru-RU", { ...moscow, hour: "2-digit", minute: "2-digit" });
const formatKey = { Офлайн: "offline", Онлайн: "online", Гибрид: "hybrid" } as const;

export function EventCard({ event, action, href, hide = [], variant = "default" }: {
  event: EventCardData;
  /** Кнопка регистрации; показывается, только если регистрация доступна. */
  action?: ReactNode;
  /** Адрес страницы события: ссылка в названии и кнопка «Подробнее». */
  href?: string;
  hide?: readonly EventCardOptionalPart[];
  variant?: "default" | "poster";
}) {
  const shows = (part: EventCardOptionalPart) => !hide.includes(part);
  const state = eventStateLine(event);

  return (
    <article className={`${styles.card} ${accentStyles.accent}`} data-variant={variant}
      data-event-id={event.id} data-category={event.category_color ?? event.category}>
      <CardCover event={event} direction={shows("direction")} price={shows("price")} />
      <div className={styles.body}>
        <CardWhen event={event} />
        <p className={styles.state} data-tone={state.tone}>{state.label}</p>
        <h3 className={styles.title}>{href
          ? <Link className={styles.titleLink} href={href} draggable={false} data-event-link>{event.title}</Link>
          : event.title}</h3>
        {shows("description") && event.short_description && <p className={styles.description}>{event.short_description}</p>}
        <CardParticipation event={event} audience={shows("audience")} participation={shows("participation")} />
        <div className={styles.bottom}>
          <CardPlace event={event} />
          <CardAction event={event} action={action} href={href} />
        </div>
      </div>
    </article>
  );
}

function CardCover({ event, direction, price }: { event: EventCardData; direction: boolean; price: boolean }) {
  const [failedImages, setFailedImages] = useState<string[]>([]);
  const cover = [event.images?.[0], event.promo_image].find(src => src && !failedImages.includes(src));

  return (
    <div className={styles.cover}>
      {cover && <img key={cover} className={styles.image} src={cover} alt="" decoding="async" loading="lazy"
        onError={() => setFailedImages(previous => [...previous, cover])} />}
      {(direction || price) && <div className={styles.kicker}>
        {direction && <span className={`${styles.direction} ${accentStyles.direction}`}>{event.direction}</span>}
        {price && <span className={styles.price}>{event.price_type}</span>}
      </div>}
    </div>
  );
}

function CardWhen({ event }: { event: EventCardData }) {
  const start = new Date(event.starts_at);
  return (
    <div className={styles.when}>
      <time dateTime={event.starts_at}>
        {date.format(start)}<span className={styles.time}>{time.format(start)}</span><span className={styles.zone}>МСК</span>
      </time>
      <span className={styles.format} data-format={formatKey[event.format]}>{event.format}</span>
    </div>
  );
}

function CardParticipation({ event, audience, participation }: { event: EventCardData; audience: boolean; participation: boolean }) {
  const deadline = event.registration_deadline;
  const showsAudience = audience && Boolean(event.audience);
  const showsTerms = participation && Boolean(event.access || deadline);
  if (!showsAudience && !showsTerms) return null;

  return (
    <div className={styles.participation}>
      {showsAudience && <p>{event.audience}</p>}
      {showsTerms && <p>
        {event.access}
        {event.access && deadline && " · "}
        {deadline && <>регистрация до <time dateTime={deadline}>{deadline.split("-").reverse().join(".")}</time></>}
      </p>}
    </div>
  );
}

function CardPlace({ event }: { event: EventCardData }) {
  const place = [...new Set([event.city, event.venue])].filter(part => part && part !== event.format);
  if (place.length === 0) return null;

  return (
    <p className={styles.place}>
      <svg viewBox="0 0 20 24" aria-hidden="true">
        <path d="M18 9c0 6-8 13-8 13S2 15 2 9a8 8 0 1 1 16 0Z" />
        <circle cx="10" cy="9" r="3" />
      </svg>
      <span>{place.join(" · ")}</span>
    </p>
  );
}

function CardAction({ event, action, href }: { event: EventCardData; action?: ReactNode; href?: string }) {
  if (action && canRegister(event)) return <div className={styles.action}>{action}</div>;
  if (!href) return null;

  return (
    <div className={styles.action}>
      <Link className={styles.details} href={href} draggable={false} data-event-link
        aria-label={`Подробнее о мероприятии «${event.title}»`}>Подробнее</Link>
    </div>
  );
}
