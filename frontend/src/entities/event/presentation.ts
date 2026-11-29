import type { EventCardData } from "./model";

export type EventCategory = "business" | "science" | "tech" | "education" | "sport" | "neutral";
export type EventStateTone = "cancelled" | "moved" | "open" | "soon" | "closed";

const categoryByWord: Record<string, EventCategory> = {
  бизнес: "business",
  наука: "science",
  технологии: "tech",
  образование: "education",
  спорт: "sport",
};

const categorySynonyms: Record<string, EventCategory> = {
  ит: "tech",
  предпринимательство: "business",
  биомедицина: "science",
};

const registrationLines = {
  Открыта: { label: "Регистрация открыта", tone: "open" },
  Скоро: { label: "Регистрация скоро", tone: "soon" },
  Закрыта: { label: "Регистрация закрыта", tone: "closed" },
} as const;

/** Сводит свободное направление события к одному из пяти направлений UI kit по первому слову. */
export function eventCategory(direction: string): EventCategory {
  const firstWord = direction.trim().split(/[\s-]+/)[0].toLowerCase();
  return categorySynonyms[firstWord] ?? categoryByWord[firstWord] ?? "neutral";
}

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
