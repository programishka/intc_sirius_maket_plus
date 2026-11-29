"use client";

import { useEffect, useEffectEvent, useId, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import * as Popover from "@radix-ui/react-popover";
import * as ToggleGroup from "@radix-ui/react-toggle-group";
import {
  emptyEventFilter,
  filterCategories,
  filterGroups,
  isFilterEmpty,
  maxQueryLength,
  selectedValueCount,
  type EventFilter,
  type FilterCategory,
  type FilterGroup,
  type FilterOptions,
} from "../../entities/event/filter";
import { DateRangePicker, type SelectedPeriod } from "../../shared/ui/date-range-picker/DateRangePicker";
import { FilterChecklist, FilterMenu } from "./FilterMenu";
import styles from "./event-filter.module.css";

const categoryLabels: Record<FilterCategory, string> = {
  science: "Наука",
  tech: "Технологии",
  business: "Бизнес",
  education: "Образование",
  sport: "Спорт",
};

const groupLabels: Record<FilterGroup, string> = {
  format: "Формат",
  access: "Доступ",
  price: "Стоимость",
  registration: "Регистрация",
  type: "Тип события",
  status: "Статус события",
};

const allEvents = "all";
const moscow = { timeZone: "Europe/Moscow" } as const;
const queryDate = new Intl.DateTimeFormat("sv-SE", { ...moscow, year: "numeric", month: "2-digit", day: "2-digit" });
const shortDate = new Intl.DateTimeFormat("ru-RU", { ...moscow, dateStyle: "short" });

/** Панель фильтров «Афиши». Условия фильтра хранятся в адресе страницы. */
export function EventFilterBar({ filter, options, onChange }: {
  filter: EventFilter;
  options: FilterOptions;
  onChange: (next: EventFilter) => void;
}) {
  const menusId = useId();
  const [menusOpen, setMenusOpen] = useState(false);
  const count = selectedValueCount(filter);
  const filterActive = !isFilterEmpty(filter);
  const buttonContent = <>
    Фильтр
    {count > 0 && <span className={styles.filterCount} aria-label={`выбрано ${count}`}>{count}</span>}
    <FilterIcon />
  </>;

  function toggleValue(group: FilterGroup, value: string, checked: boolean) {
    const current = filter.values[group];
    const values = checked ? [...current, value] : current.filter(selected => selected !== value);
    onChange({ ...filter, values: { ...filter.values, [group]: values } });
  }

  return (
    <div className={styles.bar}>
      <ToggleGroup.Root
        type="single"
        className={styles.categories}
        aria-label="Направление"
        value={filter.category ?? allEvents}
        onValueChange={value => value && onChange({ ...filter, category: filterCategories.find(known => known === value) })}
      >
        <ToggleGroup.Item className={styles.category} value={allEvents}>Все события</ToggleGroup.Item>
        {filterCategories.map(category => (
          <ToggleGroup.Item key={category} className={styles.category} value={category}>{categoryLabels[category]}</ToggleGroup.Item>
        ))}
      </ToggleGroup.Root>

      <div className={styles.tools}>
        <EventSearch query={filter.q} onChange={q => onChange({ ...filter, q })} />
        <EventPeriod
          from={filter.from}
          to={filter.to}
          onChange={period => onChange({
            ...filter,
            from: period && queryDate.format(period.from).padStart(10, "0"),
            to: period && queryDate.format(period.to).padStart(10, "0"),
          })}
        />
        <button
          type="button"
          className={`${styles.filterButton} ${styles.desktopFilter}`}
          aria-expanded={menusOpen}
          aria-controls={menusId}
          onClick={() => setMenusOpen(open => !open)}
        >
          {buttonContent}
        </button>
        <Dialog.Root>
          <Dialog.Trigger type="button" className={`${styles.filterButton} ${styles.mobileFilter}`}>{buttonContent}</Dialog.Trigger>
          <Dialog.Portal>
            <Dialog.Overlay className={styles.sheetOverlay} />
            <Dialog.Content className={styles.sheet} aria-describedby={undefined}>
              <Dialog.Title className={styles.sheetTitle}>Фильтр</Dialog.Title>
              <div className={styles.sheetGroups}>
                {filterGroups.map(group => (
                  <FilterChecklist
                    key={group}
                    label={groupLabels[group]}
                    values={menuValues(options, filter, group)}
                    selected={filter.values[group]}
                    onToggle={(value, checked) => toggleValue(group, value, checked)}
                  />
                ))}
              </div>
              <div className={styles.sheetActions}>
                <button type="button" disabled={!filterActive} onClick={() => onChange(emptyEventFilter)}>Сбросить фильтры</button>
                <Dialog.Close type="button" className={styles.sheetDone}>Готово</Dialog.Close>
              </div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </div>

      <div id={menusId} className={styles.menus} role="group" aria-label="Условия участия" hidden={!menusOpen}>
        {filterGroups.map(group => (
          <FilterMenu
            key={group}
            label={groupLabels[group]}
            values={menuValues(options, filter, group)}
            selected={filter.values[group]}
            onToggle={(value, checked) => toggleValue(group, value, checked)}
          />
        ))}
        {filterActive && (
          <button type="button" className={styles.reset} onClick={() => onChange(emptyEventFilter)}>Сбросить фильтры</button>
        )}
      </div>
    </div>
  );
}

function EventSearch({ query, onChange }: { query: string; onChange: (query: string) => void }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(query);
  const searchId = useId();
  const nextQuery = draft.trim();
  const applyAfterPause = useEffectEvent(() => onChange(nextQuery));

  useEffect(() => {
    if (!open || nextQuery === query) return;
    const timer = window.setTimeout(() => applyAfterPause(), 400);
    return () => window.clearTimeout(timer);
  }, [open, nextQuery, query]);

  return (
    <Popover.Root open={open} onOpenChange={nextOpen => {
      if (nextOpen) setDraft(query);
      setOpen(nextOpen);
    }}>
      <Popover.Trigger type="button" className={styles.iconButton} data-active={Boolean(query) || undefined} aria-label="Поиск">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
          <circle cx="10.5" cy="10.5" r="6.5" />
          <path d="m15.5 15.5 4.5 4.5" />
        </svg>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content className={styles.search} sideOffset={10} align="end" collisionPadding={12} aria-label="Поиск мероприятий">
          <form onSubmit={event => {
            event.preventDefault();
            if (nextQuery !== query) onChange(nextQuery);
          }}>
            <label htmlFor={searchId}>Поиск по мероприятиям</label>
            <input id={searchId} type="search" value={draft} maxLength={maxQueryLength} enterKeyHint="search" onChange={event => setDraft(event.target.value)} />
          </form>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function EventPeriod({ from, to, onChange }: { from?: string; to?: string; onChange: (period?: SelectedPeriod) => void }) {
  const firstDay = from ? new Date(`${from}T12:00:00Z`) : undefined;
  const lastDay = to ? new Date(`${to}T12:00:00Z`) : undefined;
  const selected = firstDay && lastDay ? { from: firstDay, to: lastDay } : undefined;
  const label = selected ? shortDate.formatRange(selected.from, selected.to)
    : firstDay ? `С ${shortDate.format(firstDay)}`
    : lastDay ? `До ${shortDate.format(lastDay)}` : undefined;

  return (
    <div className={styles.period}>
      <DateRangePicker value={selected} onChange={onChange} trigger={
        <button type="button" className={styles.iconButton} data-active={Boolean(label) || undefined} aria-label="Период">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
            <rect x="3.5" y="5.5" width="17" height="15" rx="3" />
            <path d="M7.5 3.5v4m9-4v4m-13 3h17" />
          </svg>
        </button>
      } />
      {label && <span className={styles.periodChip}>
        {label}
        <button type="button" aria-label="Снять период" onClick={() => onChange()}>×</button>
      </span>}
    </div>
  );
}

/** Значения меню из каталога плюс уже выбранные в адресе — чтобы их можно было снять, даже если каталог не ответил. */
function menuValues(options: FilterOptions, filter: EventFilter, group: FilterGroup) {
  return [...new Set([...options[group], ...filter.values[group]])];
}

function FilterIcon() {
  return (
    <svg width="40" height="20" viewBox="0 0 40 20" aria-hidden="true">
      <path d="M2 3h36M12 10h26M18 17h20" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}
