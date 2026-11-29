import Link from "next/link";
import type { EventDetailsData } from "../../entities/event/model";
import { EventRegistrationAction } from "../../features/event-registration/EventRegistrationDialog";
import { Markdown } from "../../shared/ui/markdown/Markdown";
import { EventCover } from "./EventCover";
import { EventGallery } from "./EventGallery";
import styles from "./event-details.module.css";

const moscow = { timeZone: "Europe/Moscow" } as const;
const dayFormat = new Intl.DateTimeFormat("ru-RU", { ...moscow, day: "numeric", month: "long", year: "numeric" });
const timeFormat = new Intl.DateTimeFormat("ru-RU", { ...moscow, hour: "2-digit", minute: "2-digit" });
const deadlineFormat = new Intl.DateTimeFormat("ru-RU", { timeZone: "UTC", day: "2-digit", month: "2-digit", year: "numeric" });

export function EventDetails({ event }: { event: EventDetailsData }) {
  const schedule = eventSchedule(event);
  const program = programItems(event.program_demo);

  return (
    <div className={styles.page}>
      <Link className={styles.back} href="/">← К афише</Link>
      <p className={styles.kicker}>{event.event_type} / {event.direction}</p>
      <h1 className={styles.title}>{event.title}</h1>

      <div className={styles.layout}>
        <aside className={styles.facts} aria-label="Сведения о мероприятии">
          <dl>
            <Fact label="Дата и время" tone="navy" value={schedule.dates} note={schedule.hours} />
            <Fact label="Место проведения" tone="violet" value={joinDistinct(event.venue, event.city)} note={event.format} />
            <Fact label="Для кого" tone="blue" value={event.audience} />
            <Fact label="Участие" tone="warm" value={joinDistinct(event.access, event.price_type)} />
          </dl>
          <EventState event={event} />
          {program.length > 0 && <section className={styles.programSection} aria-labelledby="event-program">
            <h2 id="event-program" className={styles.label} data-tone="navy">Программа</h2>
            <p className={styles.programHours}>{schedule.hours}</p>
            <ol className={styles.program}>
              {program.map((item, index) => (
                <li key={index}><span aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>{item}</li>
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
            <h2 id="event-about" className={styles.label} data-tone="navy">О событии</h2>
            {event.short_description && <p className={styles.lead}>{event.short_description}</p>}
            <Markdown className={styles.description}>{event.description_long || event.description}</Markdown>
          </section>

        </article>
      </div>
    </div>
  );
}

type Tone = "navy" | "violet" | "blue" | "warm";

function Fact({ label, tone, value, note }: { label: string; tone: Tone; value: string; note?: string }) {
  return (
    <div className={styles.fact}>
      <dt className={styles.label} data-tone={tone}>{label}</dt>
      <dd>
        <span className={styles.value}>{value}</span>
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
      {event.event_status === "Перенесено" && <span className={styles.badge}>Перенесено</span>}
      <p className={styles.registration}>
        Регистрация {event.registration_status.toLowerCase()}
        {deadline && <> · до <time dateTime={deadline}>{deadlineFormat.format(new Date(deadline))}</time></>}
      </p>
      <div className={styles.action}><EventRegistrationAction event={event} /></div>
    </div>
  );
}

/** Даты и часы проведения по Москве: «20 ноября 2026» и «15:00–18:00 МСК». */
function eventSchedule(event: EventDetailsData) {
  const start = new Date(event.starts_at);
  const end = new Date(event.ends_at);
  return {
    dates: dayFormat.formatRange(start, end).replace(/\s*г\.$/, ""),
    hours: `${timeFormat.format(start)}–${timeFormat.format(end)} МСК`,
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
