import type { EventCardData } from "./model";

export type EventStateTone = "cancelled" | "moved" | "open" | "soon" | "closed";

const registrationLines = {
  Открыта: { label: "Регистрация открыта", tone: "open" },
  Скоро: { label: "Регистрация скоро", tone: "soon" },
  Закрыта: { label: "Регистрация закрыта", tone: "closed" },
} as const;

/** Единственная строка состояния карточки: отмена, затем перенос, затем статус регистрации. */
export function eventStateLine(event: Pick<EventCardData, "event_status" | "registration_status">): { label: string; tone: EventStateTone } {
  if (event.event_status === "Отменено") return { label: "Событие отменено", tone: "cancelled" };
  if (event.event_status === "Перенесено") return { label: "Событие перенесено", tone: "moved" };
  return registrationLines[event.registration_status];
}

/** Внешняя ссылка регистрации, если это действительный HTTP(S)-адрес. */
export function registrationUrl(event: Pick<EventCardData, "registration_url">): URL | null {
  const url = event.registration_url ? URL.parse(event.registration_url) : null;
  return url && (url.protocol === "https:" || url.protocol === "http:") ? url : null;
}

export function canRegister(event: Pick<EventCardData, "registration_status" | "registration_url" | "event_status">): boolean {
  return event.registration_status === "Открыта"
    && (event.event_status === "Запланировано" || event.event_status === "Перенесено")
    && (!event.registration_url || registrationUrl(event) !== null);
}
