"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useRef, type FormEvent } from "react";
import styles from "./auth.module.css";

interface AuthModalProps {
  busy: boolean;
  error: string | null;
  onLogin: (username: string, password: string) => void;
}

export function AuthModal({ busy, error, onLogin }: AuthModalProps) {
  const usernameInput = useRef<HTMLInputElement>(null);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const fields = new FormData(event.currentTarget);
    onLogin(String(fields.get("username")), String(fields.get("password")));
  }

  return (
    <Dialog.Portal>
      <Dialog.Overlay className={styles.backdrop} />
      <Dialog.Content className={styles.modal} aria-describedby={undefined} onOpenAutoFocus={event => {
        event.preventDefault();
        usernameInput.current?.focus({ preventScroll: true });
      }}>
        <Dialog.Title className={styles.title}>Вход в аккаунт</Dialog.Title>
        <Dialog.Close className={styles.close} aria-label="Закрыть окно входа">×</Dialog.Close>
        <form onSubmit={submit} className={styles.form} aria-busy={busy}>
          <label>Логин<input ref={usernameInput} name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} required /></label>
          <label>Пароль<input name="password" type="password" autoComplete="current-password" required /></label>
          {error && <p className={styles.error} role="alert">{error}</p>}
          <button className={styles.submit} disabled={busy}>{busy ? "Входим…" : "Войти"}</button>
        </form>
      </Dialog.Content>
    </Dialog.Portal>
  );
}
