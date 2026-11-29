"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTransition } from "react";
import styles from "./event-details.module.css";

export function EventLoadError() {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  return (
    <div className={styles.page}>
      <Link className={styles.back} href="/">← К афише</Link>
      <div className={styles.message} role="alert">
        <h1 className={styles.messageTitle}>Не удалось загрузить мероприятие</h1>
        <p>Сервер афиши сейчас недоступен. Попробуйте повторить запрос.</p>
        <button type="button" disabled={pending} onClick={() => startTransition(() => router.refresh())}>Повторить</button>
      </div>
    </div>
  );
}
