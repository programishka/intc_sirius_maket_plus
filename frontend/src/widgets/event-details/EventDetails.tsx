import Link from "next/link";
import accentStyles from "../../entities/event/event-accent.module.css";
import type { EventDetailsData } from "../../entities/event/model";
import { EventRegistrationAction } from "../../features/event-registration/EventRegistrationDialog";
import { Markdown } from "../../shared/ui/markdown/Markdown";
import { EventCover } from "./EventCover";
import { EventGallery } from "./EventGallery";
import styles from "./event-details.module.css";

const moscow = { timeZone: "Europe/Moscow" } as const;
const dayFormat = new Intl.DateTimeFormat("ru-RU", { ...moscow, day: "numeric", month: "long", year: "numeric" });
const shortDayFormat = new Intl.DateTimeFormat("ru-RU", { ...moscow, day: "numeric", month: "long" });
const timeFormat = new Intl.DateTimeFormat("ru-RU", { ...moscow, hour: "2-digit", minute: "2-digit" });
const deadlineFormat = new Intl.DateTimeFormat("ru-RU", { timeZone: "UTC", day: "numeric", month: "long" });

export function EventDetails({ event }: { event: EventDetailsData }) {
  const schedule = eventSchedule(event);
  const program = programItems(event.program_demo);

  return (
    <div className={`${styles.page} ${accentStyles.accent}`} data-category={event.category_color ?? event.category}>
      <Link className={styles.back} href="/">← К афише</Link>
      <p className={styles.kicker}>
        <span>{event.event_type} /</span>
        <span className={accentStyles.direction}>{event.direction}</span>
      </p>
      <h1 className={styles.title}>{event.title}</h1>

      <div className={styles.layout}>
        <aside className={styles.facts} aria-label="Сведения о мероприятии">
          <div className={styles.factsCard}>
            <dl>
              <Fact label="Дата" value={schedule.dates} note={schedule.hours} icon="calendar" />
              <Fact label="Место проведения" value={joinDistinct(event.venue, event.city)} note={event.format} icon="location" />
              <Fact label="Для кого" value={event.audience} />
              <Fact label="Участие" value={joinDistinct(event.access, event.price_type)} />
            </dl>
            <EventState event={event} />
          </div>
          {program.length > 0 && <section className={`${styles.factsCard} ${styles.programSection}`} aria-labelledby="event-program">
            <h2 id="event-program" className={styles.factLabel}>Программа</h2>
            <p className={styles.programHours}>{schedule.programHours}</p>
            <ol className={styles.program} role="list">
              {program.map((item, index) => (
                <li key={index}>
                  <span aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
                  <span>{item}</span>
                </li>
              ))}
            </ol>
          </section>}
        </aside>

        <article className={styles.content}>
          <EventCover images={event.images} promoImage={event.promo_image} />
          {event.source_url && <p className={styles.credit}>
            Фото и материалы: <a href={event.source_url} target="_blank" rel="noopener noreferrer">новость ИНТЦ</a>
          </p>}
          {event.images.length > 1 && <EventGallery photos={event.images.slice(1)} title={event.title} />}

          <section className={styles.section} aria-labelledby="event-about">
            <h2 id="event-about" className={styles.label}>О событии</h2>
            {event.short_description && <p className={styles.lead}>{event.short_description}</p>}
            <Markdown className={styles.description}>{event.description_long || event.description}</Markdown>
          </section>

        </article>
      </div>
    </div>
  );
}

function Fact({ label, value, note, icon }: { label: string; value: string; note?: string; icon?: "calendar" | "location" }) {
  return (
    <div className={styles.fact}>
      <dt className={styles.factLabel}>{label}</dt>
      <dd>
        <span className={styles.value}>
          {icon && <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
            {icon === "calendar" ? (
              <>
                <rect x="3" y="3" width="18" height="18" rx="3" />
                <path d="M3 8h18" />
              </>
            ) : (
              <>
                <path d="M21 9.5c0 5.3-9 13-9 13s-9-7.7-9-13a9 9 0 1 1 18 0Z" />
                <circle cx="12" cy="9.5" r="3.2" />
              </>
            )}
          </svg>}
          <span>{value}</span>
        </span>
        {note && <span className={styles.note}>{note}</span>}
      </dd>
    </div>
  );
}

function EventState({ event }: { event: EventDetailsData }) {
  if (event.event_status === "Завершено") return <p className={styles.final}>Событие завершено</p>;
  if (event.event_status === "Отменено") return <p className={styles.final}>Событие отменено</p>;

  const deadline = event.registration_deadline;
  return (
    <div className={styles.state}>
      <h2 className={styles.factLabel}>Регистрация</h2>
      {event.event_status === "Перенесено" && <span className={styles.badge}>Перенесено</span>}
      <p className={styles.registration}>
        {event.registration_status === "Открыта" && deadline ? "Приём заявок" : `Регистрация ${event.registration_status.toLowerCase()}`}
        {deadline && <> до <time dateTime={deadline}>{deadlineFormat.format(new Date(deadline))}</time></>}
      </p>
      <div className={styles.action}><EventRegistrationAction event={event} /></div>
    </div>
  );
}

/** Даты и часы проведения по Москве: «20 ноября 2026» и «15:00–18:00 МСК». */
function eventSchedule(event: EventDetailsData) {
  const start = new Date(event.starts_at);
  const end = new Date(event.ends_at);
  const startTime = timeFormat.format(start);
  const endTime = timeFormat.format(end);
  const hours = `${startTime}–${endTime} МСК`;
  const startDay = shortDayFormat.format(start).replaceAll(" ", "\u00a0");
  const endDay = shortDayFormat.format(end).replaceAll(" ", "\u00a0");
  return {
    dates: dayFormat.formatRange(start, end).replace(/\s*г\.$/, ""),
    hours,
    programHours: dayFormat.format(start) === dayFormat.format(end)
      ? hours
      : `${startDay} в\u00a0${startTime} — ${endDay} в\u00a0${endTime} МСК`,
  };
}

/** Пункты программы из строки «Презентации; обсуждение; нетворкинг». */
function programItems(program: string) {
  return program.split(";")
    .map(item => item.trim())
    .filter(Boolean)
    .map(item => item[0].toLocaleUpperCase("ru-RU") + item.slice(1));
}

function joinDistinct(...parts: string[]) {
  return [...new Set(parts.filter(Boolean))].join(" · ");
}
