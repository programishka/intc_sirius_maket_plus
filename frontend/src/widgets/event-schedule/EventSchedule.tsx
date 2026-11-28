import type { EventCardData } from "../../entities/event/model";
import { ScheduleCard, shortDate } from "../../entities/event/ScheduleCard";
import styles from "./schedule.module.css";

export function EventSchedule({ events }: { events: EventCardData[] }) {
  const rows = [];
  for (let start = 0; start < events.length; start += 3) {
    const row = events.slice(start, start + 3);
    const representative = row[1] ?? row[0];
    rows.push(
      <div key={row[0].id} className={styles.row}>
        <div className={styles.rowDate} aria-hidden="true">{shortDate(representative.starts_at)}</div>
        {row.map(event => (
          <div key={event.id} className={styles.entry}>
            <div className={styles.mobileDate} aria-hidden="true">{shortDate(event.starts_at)}</div>
            <ScheduleCard event={event} />
          </div>
        ))}
      </div>
    );
  }

  return <section id="schedule" aria-label="Расписание мероприятий" className={styles.schedule}>{rows}</section>;
}
