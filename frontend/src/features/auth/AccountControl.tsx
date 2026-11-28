"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useState } from "react";
import { useAuth } from "../../entities/user/AuthProvider";
import { AuthModal } from "./AuthModal";
import styles from "./auth.module.css";

export function AccountControl() {
  const { user, status, refresh, signIn, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await action();
      setOpen(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось связаться с сервером.");
    } finally {
      setBusy(false);
    }
  }

  if (status === "unavailable") {
    return <button className={styles.trigger} onClick={refresh} title="Сервис входа недоступен">Проверить связь</button>;
  }

  return (
    <div className={styles.account}>
      <Dialog.Root modal={!user} open={open} onOpenChange={value => {
        setError(null);
        setOpen(value);
      }}>
        <Dialog.Trigger className={styles.trigger} disabled={status === "loading"}>
          {status === "loading" ? "Аккаунт…" : user?.username ?? "Войти"}
        </Dialog.Trigger>
        {user ? (
          <Dialog.Content className={styles.menu} aria-describedby={undefined}>
            <Dialog.Title className={styles.name}>{user.username}</Dialog.Title>
            <div className={styles.badges}>
              {user.is_staff && <span>Сотрудник</span>}
              {user.is_superuser && <span>Суперпользователь</span>}
              {!user.is_staff && !user.is_superuser && <span>Пользователь</span>}
            </div>
            {error && <p role="alert" className={styles.error}>{error}</p>}
            <button type="button" className={styles.logout} disabled={busy} onClick={() => submit(signOut)}>
              {busy ? "Выходим…" : "Выйти"}
            </button>
          </Dialog.Content>
        ) : (
          <AuthModal busy={busy} error={error} onLogin={(username, password) => submit(() => signIn(username, password))} />
        )}
      </Dialog.Root>
    </div>
  );
}
