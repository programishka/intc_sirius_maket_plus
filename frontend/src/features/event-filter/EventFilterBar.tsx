"use client";

import { useId, useState } from "react";
import * as ToggleGroup from "@radix-ui/react-toggle-group";
import {
  emptyEventFilter,
  filterCategories,
  filterGroups,
  isFilterEmpty,
  selectedValueCount,
  type EventFilter,
  type FilterCategory,
  type FilterGroup,
  type FilterOptions,
} from "../../entities/event/filter";
import { FilterMenu } from "./FilterMenu";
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

/** Панель фильтров «Афиши». Хранит только раскрытие меню; сам фильтр живёт в адресе страницы. */
export function EventFilterBar({ filter, options, onChange }: {
  filter: EventFilter;
  options: FilterOptions;
  onChange: (next: EventFilter) => void;
}) {
  const menusId = useId();
  const [menusOpen, setMenusOpen] = useState(false);
  const count = selectedValueCount(filter);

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
        <button
          type="button"
          className={styles.filterButton}
          aria-expanded={menusOpen}
          aria-controls={menusId}
          onClick={() => setMenusOpen(open => !open)}
        >
          Фильтр
          {count > 0 && <span className={styles.filterCount} aria-label={`выбрано ${count}`}>{count}</span>}
          <FilterIcon />
        </button>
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
        {!isFilterEmpty(filter) && (
          <button type="button" className={styles.reset} onClick={() => onChange(emptyEventFilter)}>Сбросить фильтры</button>
        )}
      </div>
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
