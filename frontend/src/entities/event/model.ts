export const eventCategoryColors = ["business", "science", "tech", "education", "sport", "neutral"] as const;
export type EventCategoryColor = (typeof eventCategoryColors)[number];

export interface EventCategory {
  slug: string;
  name: string;
  color: EventCategoryColor;
}

export interface EventCardData {
  id: string;
  title: string;
  direction: string;
  category: string;
  category_color?: EventCategoryColor;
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
