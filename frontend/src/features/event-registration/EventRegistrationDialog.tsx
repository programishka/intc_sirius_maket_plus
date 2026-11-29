"use client";

import * as Dialog from "@radix-ui/react-dialog";
import * as Form from "@radix-ui/react-form";
import * as Popover from "@radix-ui/react-popover";
import { useRef, useState } from "react";
import type { EventCardData } from "../../entities/event/model";
import styles from "./registration.module.css";

const fields = [
  { name: "firstName", label: "Имя", placeholder: "Введите имя", hint: "Укажите имя участника." },
  { name: "lastName", label: "Фамилия", placeholder: "Введите фамилию", hint: "Укажите фамилию участника." },
  { name: "email", label: "Электронная почта", placeholder: "name@example.com", hint: "Введите адрес в формате name@example.com." },
  { name: "phone", label: "Номер телефона", placeholder: "+7 (___) ___-__-__", hint: "Введите номер с кодом страны или города." },
  { name: "category", label: "Категория", placeholder: "Введите категорию", hint: "Например, студент, резидент или представитель компании." },
] as const;

function isBlank(value: string) {
  return value !== "" && value.trim() === "";
}

function isInvalidPhone(value: string) {
  const digits = value.replace(/\D/g, "");
  return !/^\+?[\d\s()-]+$/.test(value.trim()) || digits.length < 7 || digits.length > 15;
}

function RegistrationField({ field }: { field: typeof fields[number] }) {
  const { name, label, placeholder, hint } = field;
  const type = name === "email" ? "email" : name === "phone" ? "tel" : "text";
  const helpLabel = `Подсказка для поля «${label}»`;

  return (
    <Form.Field className={styles.field} name={name}>
      <div className={styles.fieldHeading}>
        <Form.Label>{label}<span aria-hidden="true">*</span></Form.Label>
        <Popover.Root>
          <Popover.Trigger type="button" className={styles.help} aria-label={helpLabel}>?</Popover.Trigger>
          <Popover.Content className={styles.hint} aria-label={helpLabel} side="top" align="end" sideOffset={6}>
            {hint}
          </Popover.Content>
        </Popover.Root>
      </div>
      <Form.Control className={styles.input} type={type} placeholder={placeholder} required />
      <Form.Message className={styles.error} match="valueMissing">Заполните это поле.</Form.Message>
      {type === "text" && <Form.Message className={styles.error} match={isBlank}>Заполните это поле.</Form.Message>}
      {type === "email" && <Form.Message className={styles.error} match="typeMismatch">Проверьте адрес электронной почты.</Form.Message>}
      {type === "tel" && <Form.Message className={styles.error} match={isInvalidPhone}>Введите номер от 7 до 15 цифр.</Form.Message>}
    </Form.Field>
  );
}

function RegistrationForm() {
  const [completed, setCompleted] = useState(false);

  if (completed) {
    return (
      <div className={styles.confirmation}>
        <p role="status" tabIndex={-1} ref={node => { node?.focus(); }}>Демонстрационная форма заполнена.</p>
        <Dialog.Close type="button" className={styles.primary}>Готово</Dialog.Close>
      </div>
    );
  }

  return (
    <Form.Root autoComplete="off" onSubmit={event => { event.preventDefault(); setCompleted(true); }}>
      <div className={styles.fields}>
        {fields.map(field => <RegistrationField key={field.name} field={field} />)}
      </div>
      <Form.Submit className={styles.primary}>Регистрация</Form.Submit>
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
            <Dialog.Description className={styles.description}>Демонстрационная форма. Используйте вымышленные данные.</Dialog.Description>
            <RegistrationForm />
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function EventRegistrationAction({ event }: { event: EventCardData }) {
  if (event.registration_status !== "Открыта") return null;

  if (event.registration_url) {
    const url = URL.parse(event.registration_url);
    if (url?.protocol === "https:" || url?.protocol === "http:") {
      return <a href={url.href} aria-label={`Регистрация на мероприятие «${event.title}»`}>Регистрация</a>;
    }
  }

  return event.is_demo ? <EventRegistrationDialog event={event} /> : null;
}
