import { EventCard } from "../../entities/event/EventCard";
import { eventPagePath, type EventCardData } from "../../entities/event/model";
import { EventRegistrationAction } from "../../features/event-registration/EventRegistrationDialog";
import styles from "./schedule.module.css";

const moscow = { timeZone: "Europe/Moscow" };
const scheduleDate = new Intl.DateTimeFormat("ru-RU", { ...moscow, day: "2-digit", month: "2-digit" });
const scheduleWeekday = new Intl.DateTimeFormat("ru-RU", { ...moscow, weekday: "short" });

function ScheduleDate({ startsAt, className }: { startsAt: string; className: string }) {
  const instant = new Date(startsAt);
  const weekday = scheduleWeekday.format(instant);

  return (
    <div className={className} aria-hidden="true">
      <span>{scheduleDate.format(instant)}</span>{" "}
      <span className={styles.weekday}>{weekday[0].toUpperCase() + weekday.slice(1)}</span>
    </div>
  );
}

export function EventSchedule({ events }: { events: EventCardData[] }) {
  const rows = [];
  for (let start = 0; start < events.length; start += 3) {
    const row = events.slice(start, start + 3);
    const representative = row[1] ?? row[0];
    rows.push(
      <div key={row[0].id} className={styles.row}>
        <ScheduleDate startsAt={representative.starts_at} className={styles.rowDate} />
        {row.map(event => (
          <div key={event.id} className={styles.entry}>
            <ScheduleDate startsAt={event.starts_at} className={styles.mobileDate} />
            <EventCard event={event} action={<EventRegistrationAction event={event} />} href={eventPagePath(event.id)} />
          </div>
        ))}
      </div>
    );
  }

  return <section id="schedule" aria-label="Расписание мероприятий" className={styles.schedule}>{rows}</section>;
}
