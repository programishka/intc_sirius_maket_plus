"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import styles from "./event-filter.module.css";

type FilterValuesProps = {
  label: string;
  values: string[];
  selected: string[];
  onToggle: (value: string, checked: boolean) => void;
};

/** Выпадающее меню одной группы условий; меню не закрывается после отметки, чтобы выбрать несколько значений. */
export function FilterMenu({ label, values, selected, onToggle }: FilterValuesProps) {
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger className={styles.menuTrigger} data-active={selected.length > 0 || undefined}>
        {label}
        {selected.length > 0 && <span className={styles.menuCount}>{selected.length}</span>}
        <ChevronIcon />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className={styles.menuContent} align="start" sideOffset={10} collisionPadding={12} aria-label={label}>
          {values.length === 0 && <p className={styles.menuEmpty}>Нет значений</p>}
          {values.map(value => (
            <DropdownMenu.CheckboxItem
              key={value}
              className={styles.menuItem}
              checked={selected.includes(value)}
              onCheckedChange={checked => onToggle(value, checked)}
              onSelect={event => event.preventDefault()}
            >
              <span className={styles.check} aria-hidden="true">
                <DropdownMenu.ItemIndicator>✓</DropdownMenu.ItemIndicator>
              </span>
              {value}
            </DropdownMenu.CheckboxItem>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

/** Та же группа условий списком флажков — для шторки на телефоне. */
export function FilterChecklist({ label, values, selected, onToggle }: FilterValuesProps) {
  return (
    <fieldset className={styles.checklist}>
      <legend>{label}</legend>
      {values.length === 0 && <p className={styles.menuEmpty}>Нет значений</p>}
      {values.map(value => (
        <label key={value} className={styles.checklistItem}>
          <input type="checkbox" checked={selected.includes(value)} onChange={event => onToggle(value, event.target.checked)} />
          {value}
        </label>
      ))}
    </fieldset>
  );
}

function ChevronIcon() {
  return (
    <svg className={styles.chevron} width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
