export interface EventCardData {
  id: string;
  title: string;
  direction: string;
  event_type: string;
  starts_at: string;
  ends_at: string;
  format: "Офлайн" | "Онлайн" | "Гибрид";
  city: string;
  venue: string;
  event_status: "Запланировано" | "Перенесено" | "Завершено" | "Отменено";
  registration_status: "Открыта" | "Закрыта" | "Скоро";
  audience: string;
  access: string;
  price_type: string;
  registration_deadline: string | null;
  registration_url: string;
  is_demo: boolean;
  short_description: string;
  images: string[];
  promo_image: string;
}

export type EventDetailsData = EventCardData & {
  description: string;
  description_long: string;
  program_demo: string;
  source_url: string;
};

export function eventPagePath(id: string) {
  return `/events/${encodeURIComponent(id)}`;
}
