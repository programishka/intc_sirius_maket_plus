# Правила фронтенда

- Для интерактивных элементов используй Radix Primitives. Подключай отдельные пакеты `@radix-ui/react-*` по мере использования. Для календарей используй `@daypicker/react`.
- Переиспользуй `src/shared/ui/date-range-picker/DateRangePicker.tsx` для выбора периода. Обе выбранные календарные даты входят в период. Экран определяет, как применить выбранные даты.
- Оформляй компоненты через CSS Modules с учётом существующих цветов, типографики и состояний фокуса сайта.
- Размещай `"use client"` на границе интерактивного компонента. Страницы и layout оставляй серверными, если в них не требуется клиентская логика.
- Подписывай элементы управления по-русски. Для расписания согласуй выбор календарных дат с часовым поясом `Europe/Moscow`.
- После изменения UI проверь `npm run typecheck` и ключевые взаимодействия в изолированном Playwright, включая клавиатуру и мобильную ширину.

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->
