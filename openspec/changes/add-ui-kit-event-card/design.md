# Design

## Context

Мотивация описана в proposal.md, раздел Why.

Текущее состояние:
- Стили написаны на CSS Modules без Tailwind. В `src/app/globals.css` нет переменных темы, цвета (около 40 hex) и радиусы (12 значений) захардкожены по модулям.
- `src/entities/event/EventCard.tsx` экспортирует `EventPoster`, тёмный постер с вариантом `compact`, и обёртку `EventCard`. Карусель (`widgets/event-carousel/EventTrack.tsx`) использует полный `EventCard`, расписание — `entities/event/ScheduleCard.tsx`, то есть `EventPoster compact` и `<dl>` с местом, условиями и сроком регистрации под ним.
- Кнопку регистрации строит `features/event-registration` (`EventRegistrationAction`): ссылка при открытой регистрации с HTTP(S)-адресом, демодиалог для демособытий, иначе `null`. Карточка получает её через проп `action` и скрывает пустой слот CSS-правилом `:empty`.
- Change `add-event-details-page` (коммит `a36728e`) уже добавил страницу `/events/<id>`, `eventPagePath(id)` в `entities/event/model.ts` и проп `href` у `EventPoster`/`EventCard`. Название с `href` становится `next/link` с `data-event-link`. Карусель передаёт `href` только центральной карточке, а `EventTrack` разрешает начинать жест на элементе с `data-event-link` и гасит `click` после свайпа. Расписание передаёт `href` всегда. Этот change начинается после архивации `add-event-details-page`.
- Список `GET /api/events/` возвращает только запланированные и перенесённые события. Отменённые попадут в карточку позже, со страницы события.
- Источник значений — UI kit и фреймы карточки в Figma. Цвета сняты пипеткой со скриншотов и могут отличаться от Figma на единицы.

## Goals / Non-Goals

**Goals:**
- Один набор токенов, на который ссылаются все модули стилей.
- Одна карточка, правила которой (цвет направления, строка состояния, кнопка) заданы в одном месте и проверяются юнит-тестом без браузера.

**Non-Goals:**
- Перекладывать модули на Tailwind или другой CSS-фреймворк.
- Менять анимацию, жесты и геометрию карусели и сетки расписания.
- Вводить дизайн-систему компонентов (Button, Tag) в `shared/ui`: pill-кнопка и теги пока нужны только карточке.

## Decisions

### 1. Токены — CSS-переменные в `globals.css`

В `:root` объявляются переменные. Модули используют `var(--…)`.

| Группа | Переменная | Значение | Источник |
|---|---|---|---|
| Палитра | `--color-canvas` | `#F9F7FF` | UI kit 01 |
| | `--color-surface` | `#FFFFFF` | UI kit 01 |
| | `--color-text` | `#130E29` | UI kit 01 |
| | `--color-accent` | `#433B97` | UI kit 01 |
| | `--color-text-secondary` | `#6E6C7D` | UI kit 01 |
| | `--color-surface-soft` | `#F1EFF8` | UI kit 01 |
| | `--color-border` | `#E4E1EE` | UI kit 01 |
| Состояние | `--color-state-open` | `#17803B` | фрейм 5054 |
| | `--color-state-soon` | `= --color-accent` | UI kit 05 |
| | `--color-state-closed` | `= --color-text-secondary` | фрейм 5055 `#858585` затемнён до AA |
| | `--color-state-moved` | `#A06600` | фрейм 5057 `#B77501` затемнён до AA |
| | `--color-state-cancelled` | `#C33C3D` | фрейм 5059 |
| Формат | `--color-format-offline` | `#FFD8E4` | фреймы |
| | `--color-format-online` | `#CCFFC9` | фреймы |
| | `--color-format-hybrid` | `#DBD7FF` | фреймы |
| Направление | `--color-category-business` | `#CFB783` | UI kit 07 |
| | `--color-category-science` | `#0275B5` | UI kit 07 |
| | `--color-category-tech` | `#801955` | UI kit 07, фрейм 5054 |
| | `--color-category-education` | `#FFD13C` | UI kit 07 |
| | `--color-category-sport` | `#F52335` | UI kit 07 |
| | `--color-category-neutral` | `= --color-text-secondary` | решение по нераспознанным |
| Шрифт | `--text-display` / `--text-title` / `--text-body` / `--text-meta` / `--text-label` | 60 / 30 / 20 / 14 / 12 px | UI kit 02 |
| Геометрия | `--radius-card` / `--radius-pill` | 20px / 999px | UI kit 03 |

В UI kit основной текст подписан «24 px», но отрисован 20 px и в макете меньше подзаголовка. Берём 20 px.

Контраст на белом: `#17803B` около 5.0, `#A06600` около 4.8, `#6E6C7D` около 5.2, `#C33C3D` около 5.2, `#433B97` около 9.

Фон страницы меняется с `#f8f8f4` на `--color-canvas`, основной текст — на `--color-text`, фокус-рамка — на `--color-accent`.

Альтернатива: TS-объект темы и inline-стили. Отклонена: стили в проекте на CSS Modules, и переменные дешевле всего встраиваются в существующие модули.

### 2. Правила карточки — чистые функции в `entities/event`

Три правила предметной области выносятся в отдельный модуль `entities/event/presentation.ts`. Каждое легко назвать и проверить тестом:

- `eventCategory(direction)` возвращает `"business" | "science" | "tech" | "education" | "sport" | "neutral"`. Берётся первое слово (до пробела или дефиса) в нижнем регистре, сначала через словарь синонимов `{ ит: "tech", предпринимательство: "business", биомедицина: "science" }`, затем через словарь направлений (`бизнес`, `наука`, `технологии`, `образование`, `спорт`). Иначе `"neutral"`.
- `eventStateLine(event)` возвращает `{ label, tone }` с `tone`: `"cancelled" | "moved" | "open" | "soon" | "closed"`. Приоритет: отменено, перенесено, статус регистрации.
- `canRegister(event)` возвращает true, если регистрация открыта и есть действительная HTTP(S)-ссылка либо событие демонстрационное. Сейчас это условие спрятано внутри `EventRegistrationAction`. Его переносят сюда, и фича использует ту же функцию. Так карточка знает, будет ли кнопка, и может показать «Подробнее» без хака с `:empty`.

Тест-раннера во frontend нет. Функции проверяются встроенным `node --test` (Node 26 исполняет TypeScript без сборки) в файле `presentation.test.ts`, запуск через новый скрипт `npm test`. Новых зависимостей нет. Модуль импортирует из `model.ts` только типы (`import type`), поэтому тесту не нужен Next. Если `tsc` откажется от импорта с расширением `.ts` в тесте, включается `allowImportingTsExtensions` (проект собирается с `noEmit`).

Карточка передаёт результат в разметку атрибутами `data-category`, `data-tone` и `data-format`. CSS сопоставляет их с переменными. В JSX hex не попадают.

Альтернатива: нормализовать `direction` на бэкенде. Отклонена: поле свободное, пять направлений — понятие оформления, а не каталога, и API по proposal не меняется.

### 3. Одна `EventCard` со списком `hide`

```tsx
type OptionalPart = "direction" | "price" | "description" | "audience" | "participation";

<EventCard event={e} action={<EventRegistrationAction event={e} />} href={eventPagePath(e.id)}
  hide={["description", "audience", "participation"]} />
```

- `participation` — это условия участия (`access`) и срок регистрации (`registration_deadline`) одной строкой.
- Обязательные элементы не входят в `OptionalPart`, поэтому скрыть их нельзя на уровне типов.
- Существующий проп `href` (адрес страницы события) обслуживает и ссылку в названии, и кнопку «Подробнее». Отдельный проп не вводится: обе ссылки ведут в одно место и появляются при одном и том же условии.
- Кнопка: если `canRegister(event)`, показывается `action`; иначе `next/link` «Подробнее» на `href` с `data-event-link` и `draggable={false}`, чтобы существующая обработка жестов `EventTrack` распространялась и на неё; иначе ничего. `EventTrack` уже передаёт `href` только центральной карточке, поэтому правка жестов не нужна.
- `EventPoster`, вариант `compact` и `ScheduleCard` удаляются. Ширину до 320 px и отступы задаёт сетка расписания (`schedule.module.css`), а не карточка.

Альтернатива: варианты `variant="carousel" | "schedule"`. Отклонена: набор элементов был бы спрятан внутри карточки, а пользователь просил управлять отдельными элементами.

### 4. Размер шрифтов — container queries

Карточка в карусели шире 360 px, в расписании до 320 px. Заголовок 30 px и описание 20 px из кита в узкой карточке переносятся по слову. Карточка объявляет `container-type: inline-size`: при ширине от 360 px используются `--text-title` и `--text-body`, уже — 22 px и 16 px. Дата, теги и плашки — `--text-meta` и `--text-label` на любой ширине.

Альтернатива: `clamp()` от ширины окна, как сейчас. Отклонена: ширина карточки зависит от экрана, а не от окна.

### 5. Миграция остальных модулей на токены

Каждый `*.module.css` проходится по таблице «старый hex → ближайший токен»: тёмные тексты (`#1e282c`, `#161616`, `#181524`, `#223239`) → `--color-text`; серые подписи (`#4e5b60`, `#44596d`, `#565561`, `#6e6d7e`, `#707078`) → `--color-text-secondary`; синие и фиолетовые акценты (`#234dd0`, `#2348bb`, `#44378f`, `#223f86`, `#2d2463`) → `--color-accent`; hover-цвета кнопок (`#193b9e`, `#322772`) и тёмные фоны (`#172642`, `#2e2c40`) → `--color-text` (в UI kit hover кнопки — Primary text); рамки и разделители (`#ccd1cc`, `#bbc3c3`, `#e2e5e1`, `#c4d6ff`) → `--color-border`; светлые подложки (`#ebebed`, `#edf1fb`, `#edf1ff`, `#e1ecf8`, `#ece9ff`, `#f2f1ec`) → `--color-surface-soft`; ошибки (`#c83e32`, `#a12d28`, `#9b3024`) → `--color-state-cancelled`; янтарный бейдж переноса (`#a77820`, `#7a5612`) → `--color-state-moved`. Рамки полей ввода (`#a9a9ad`, `#9ca6a4`) переходят на `--color-text-secondary`, а не на `--color-border`: светлая рамка кита даёт около 1.3:1 с белым фоном, а граница поля по WCAG 1.4.11 нужна не ниже 3:1. Радиусы контролов → `--radius-pill`, карточек и диалогов → `--radius-card`. В миграцию входят и модули страницы события: `widgets/event-details/event-details.module.css`, `widgets/site-header/masthead.module.css`, `shared/ui/markdown/markdown.module.css`. Цвета без пары остаются на месте с комментарием. Это декоративные градиенты карусели и фон `NeuralBackground`, их кит не описывает.

## Risks / Trade-offs

- [Цвета сняты со скриншотов, а не из Figma] → значения собраны в одной таблице токенов. Сверка с Figma меняет только `globals.css`.
- [Светлая карточка на тёмном фоне карусели выглядит иначе, чем в макете на сером] → проверить в Playwright на широком и мобильном экране. Фон карусели в этом change не меняется.
- [`add-event-details-page` ещё на ревью и может поменять `EventPoster`, `EventTrack` и стили страницы события] → в `meta.yaml` этого change указан `depends_on: [add-event-details-page]`. Перед apply исполнитель сверяет пункты Context с текущим кодом. Если `href` или `data-event-link` поменялись, он сначала обновляет design.
- [Нажатие на «Подробнее» в карусели после свайпа открыло бы страницу] → кнопка помечена `data-event-link`, как ссылка в названии, и наследует существующую отмену `click`. Сценарий проверяется в Playwright.
- [Скрытие строки «Регистрация закрыта» у перенесённого события теряет сведение] → это сознательное решение макета. Срок регистрации остаётся в сведениях об участии в расписании.
