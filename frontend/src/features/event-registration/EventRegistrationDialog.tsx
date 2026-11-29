"use client";

import * as Dialog from "@radix-ui/react-dialog";
import * as Form from "@radix-ui/react-form";
import * as Popover from "@radix-ui/react-popover";
import { useRef, useState } from "react";
import type { EventCardData } from "../../entities/event/model";
import { canRegister, registrationUrl } from "../../entities/event/presentation";
import { requestSession } from "../../entities/user/session";
import { fieldError, type FieldErrors } from "./validation";
import styles from "./registration.module.css";

const fields = [
  { name: "firstName", label: "Имя", placeholder: "Введите имя", hint: "Укажите имя участника." },
  { name: "lastName", label: "Фамилия", placeholder: "Введите фамилию", hint: "Укажите фамилию участника." },
  { name: "email", label: "Электронная почта", placeholder: "name@example.com", hint: "Введите адрес в формате name@example.com." },
  { name: "phone", label: "Номер телефона", placeholder: "+7 (___) ___-__-__", hint: "Введите номер с кодом страны или города." },
  { name: "category", label: "Категория", placeholder: "Введите категорию", hint: "Например, студент, резидент или представитель компании." },
] as const;

function RegistrationField({ field, error, busy, onEdit }: {
  field: typeof fields[number]; error?: string; busy: boolean; onEdit: () => void;
}) {
  const { name, label, placeholder, hint } = field;
  const type = name === "email" ? "email" : name === "phone" ? "tel" : "text";
  const helpLabel = `Подсказка для поля «${label}»`;

  return (
    <Form.Field className={styles.field} name={name} serverInvalid={Boolean(error)}>
      <div className={styles.fieldHeading}>
        <Form.Label>{label}<span aria-hidden="true">*</span></Form.Label>
        <Popover.Root>
          <Popover.Trigger type="button" className={styles.help} aria-label={helpLabel}>?</Popover.Trigger>
          <Popover.Content className={styles.hint} aria-label={helpLabel} side="top" align="end" sideOffset={6}>
            {hint}
          </Popover.Content>
        </Popover.Root>
      </div>
      <Form.Control className={styles.input} type={type} placeholder={placeholder} required readOnly={busy} onChange={onEdit} />
      {error && <Form.Message className={styles.error} role="alert">{error}</Form.Message>}
    </Form.Field>
  );
}

function RegistrationForm({ eventId }: { eventId: string }) {
  const [completed, setCompleted] = useState(false);

  const [errors, setErrors] = useState<FieldErrors>({});

  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setMessage("");
    const form = event.currentTarget;
    const data = new FormData(form);
    const invalid: FieldErrors = {};
    for (const { name } of fields) {
      const error = fieldError(name, String(data.get(name) ?? ""));
      if (error) invalid[name] = error;
    }
    setErrors(invalid);
    const first = Object.keys(invalid)[0];
    if (first) {
      (form.elements.namedItem(first) as HTMLInputElement)?.focus();
      return;
    }
    setBusy(true);
    try {
      const { csrfToken } = await requestSession("me");
      const response = await fetch(`/api/events/${encodeURIComponent(eventId)}/registrations`, {
        method: "POST", credentials: "same-origin", signal: AbortSignal.timeout(10000),
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
        body: JSON.stringify(Object.fromEntries(data)),
      });
      const result = await response.json();
      if (response.status === 201 && result.status === "accepted") {
        setCompleted(true);
      } else if (response.status === 400 && result.errors) {
        const invalid: FieldErrors = {};
        for (const { name } of fields) {
          const error = result.errors[name]?.[0];
          if (typeof error === "string") invalid[name] = error;
        }
        setErrors(invalid);
        (form.elements.namedItem(Object.keys(invalid)[0]) as HTMLInputElement | null)?.focus();
      } else {
        setMessage(result.error || "Не удалось отправить заявку. Попробуйте ещё раз.");
      }
    } catch {
      setMessage("Не удалось связаться с сервером. Попробуйте ещё раз.");
    } finally {
      setBusy(false);
    }
  }

  if (completed) {
    return (
      <div className={styles.confirmation}>
        <p role="status" tabIndex={-1} ref={node => { node?.focus(); }}>Заявка принята</p>
        <Dialog.Close type="button" className={styles.primary}>Готово</Dialog.Close>
      </div>
    );
  }

  return (
    <Form.Root noValidate onSubmit={submit}>
      <div className={styles.fields}>
        {fields.map(field => <RegistrationField key={field.name} field={field} busy={busy} error={errors[field.name]}
          onEdit={() => setErrors(current => ({ ...current, [field.name]: undefined }))} />)}
      </div>
      {message && <p className={styles.error} role="alert">{message}</p>}
      <Form.Submit className={styles.primary} disabled={busy}>{busy ? "Отправляем…" : "Регистрация"}</Form.Submit>
    </Form.Root>
  );
}

export function EventRegistrationDialog({ event }: { event: EventCardData }) {
  const title = useRef<HTMLHeadingElement>(null);
  const deadline = event.registration_deadline;

  return (
    <Dialog.Root>
      <Dialog.Trigger type="button" aria-label={`Регистрация на мероприятие «${event.title}»`}>Регистрация</Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className={styles.overlay}>
          <Dialog.Content className={styles.dialog} onOpenAutoFocus={focusEvent => {
            focusEvent.preventDefault();
            title.current?.focus();
          }}>
            <Dialog.Title className={styles.title} ref={title} tabIndex={-1}>{event.title}</Dialog.Title>
            <Dialog.Close type="button" className={styles.close} aria-label="Закрыть форму регистрации">×</Dialog.Close>
            <dl className={styles.details}>
              <div><dt>Место проведения</dt><dd>{event.venue}</dd></div>
              <div><dt>Участие</dt><dd>{event.access}</dd></div>
              <div><dt>Регистрация</dt><dd>Открыта{deadline && <> до <time dateTime={deadline}>{deadline.split("-").reverse().join(".")}</time></>}</dd></div>
            </dl>
            <Dialog.Description className={styles.description}>Заполните все поля, чтобы отправить заявку организатору мероприятия.</Dialog.Description>
            <RegistrationForm eventId={event.id} />
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function EventRegistrationAction({ event }: { event: EventCardData }) {
  if (!canRegister(event)) return null;

  const url = registrationUrl(event);
  if (url) return <a href={url.href} aria-label={`Регистрация на мероприятие «${event.title}»`}>Регистрация</a>;

  return <EventRegistrationDialog event={event} />;
}
