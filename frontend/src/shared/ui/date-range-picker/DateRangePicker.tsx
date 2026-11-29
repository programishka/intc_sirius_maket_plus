"use client";

import { useState, type ReactElement } from "react";
import * as Popover from "@radix-ui/react-popover";
import { DayPicker, type DateRange } from "@daypicker/react";
import { ru } from "@daypicker/react/locale/ru";
import "@daypicker/react/style.css";
import styles from "./date-range-picker.module.css";

const timeZone = "Europe/Moscow";
const formatDate = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeZone });
const formatDayLabel = new Intl.DateTimeFormat("ru-RU", { dateStyle: "full", timeZone });

export type SelectedPeriod = { from: Date; to: Date };

type DateRangePickerProps = {
  value?: SelectedPeriod;
  onChange: (period: SelectedPeriod | undefined) => void;
  /** Своя кнопка открытия календаря; по умолчанию — текстовая кнопка с выбранным периодом. */
  trigger?: ReactElement;
};

export function DateRangePicker({ value, onChange, trigger }: DateRangePickerProps) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<DateRange>();
  const period = draft?.from && draft.to ? { from: draft.from, to: draft.to } : undefined;

  function changeOpen(nextOpen: boolean) {
    if (nextOpen) setDraft(value);
    setOpen(nextOpen);
  }

  function applyPeriod(period: SelectedPeriod | undefined) {
    onChange(period && {
      from: new Date(period.from.getTime()),
      to: new Date(period.to.getTime()),
    });
    setOpen(false);
  }

  return (
    <Popover.Root open={open} onOpenChange={changeOpen}>
      <Popover.Trigger asChild>
        {trigger ?? (
          <button type="button">
            {value ? `Период: ${formatDate.formatRange(value.from, value.to)}` : "Выбрать период"}
          </button>
        )}
      </Popover.Trigger>

      <Popover.Portal>
        <Popover.Content
          aria-label="Выбор периода"
          className={styles.content}
          align="start"
          sideOffset={8}
          collisionPadding={12}
        >
          <DayPicker
            className={styles.calendar}
            mode="range"
            locale={ru}
            timeZone={timeZone}
            defaultMonth={value?.from}
            selected={draft}
            onSelect={setDraft}
            autoFocus
            labels={{
              labelDayButton: (date, { today, selected }) => [
                today ? "Сегодня" : undefined,
                formatDayLabel.format(date),
                selected ? "выбрано" : undefined,
              ].filter(Boolean).join(", "),
              labelPrevious: () => "Предыдущий месяц",
              labelNext: () => "Следующий месяц",
            }}
          />
          <div className={styles.actions}>
            <button type="button" onClick={() => applyPeriod(undefined)}>Сбросить</button>
            <button
              type="button"
              disabled={!period}
              onClick={() => applyPeriod(period)}
            >
              Применить
            </button>
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
