import Link from "next/link";
import styles from "./event-details.module.css";

export function EventNotFound() {
  return (
    <div className={styles.page}>
      <Link className={styles.back} href="/">← К афише</Link>
      <div className={styles.message}>
        <h1 className={styles.messageTitle}>Мероприятие не найдено</h1>
        <p>Возможно, ссылка устарела или мероприятие удалено из афиши.</p>
      </div>
    </div>
  );
}
