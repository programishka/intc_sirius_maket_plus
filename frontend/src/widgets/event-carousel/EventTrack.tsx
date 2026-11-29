import { useRef, useState, type CSSProperties, type MouseEvent, type PointerEvent } from "react";
import { EventCard } from "../../entities/event/EventCard";
import { eventPagePath, type EventCardData } from "../../entities/event/model";
import { EventRegistrationAction } from "../../features/event-registration/EventRegistrationDialog";
import styles from "./carousel.module.css";

// В карусели карточка облегчённая: подробности остаются в расписании и на странице события.
const carouselHiddenParts = ["description", "audience", "participation"] as const;

function slotStyle(offset: number): CSSProperties {
  const distance = Math.abs(offset);
  const near = Math.min(1, distance);
  const side = Math.sign(offset);
  const x = `calc(var(--near-step) * ${side * near} + ${side * Math.max(0, distance - 1) * 44}%)`;
  return {
    transform: `translateX(${x}) perspective(1050px) rotateY(${-side * near * 58}deg) scale(${1 - near * .13})`,
    zIndex: Math.round(100 - distance * 10),
  };
}

export function EventTrack({ events }: { events: EventCardData[] }) {
  const [position, setPosition] = useState(0);
  const [drag, setDrag] = useState(0);
  const gesture = useRef<{ id: number; x: number; y: number; step: number; axis?: "x" | "y" } | null>(null);
  // A horizontal gesture ends with a click on the card title; it must not open the event page.
  const swiped = useRef(false);
  const count = events.length;
  const indexAt = (slot: number) => ((slot % count) + count) % count;
  // Every event contributes to the shared grid row height, even when it is offscreen.
  // Short lists repeat to fill the three neighboring positions on either side.
  const slotCount = count === 1 ? 1 : Math.max(7, count);
  const offsets = Array.from({ length: slotCount }, (_, index) => index - Math.floor(slotCount / 2));

  function startDrag(e: PointerEvent<HTMLDivElement>) {
    if (count < 2 || !e.isPrimary || e.button !== 0) return;
    if (!(e.target instanceof Element) || !e.currentTarget.contains(e.target) || e.target.closest("a:not([data-event-link]), button")) return;
    const card = e.currentTarget.firstElementChild as HTMLElement;
    const spacing = parseFloat(getComputedStyle(card).getPropertyValue("--near-step")) / 100;
    swiped.current = false;
    gesture.current = { id: e.pointerId, x: e.clientX, y: e.clientY, step: card.offsetWidth * spacing };
  }

  function followPointer(e: PointerEvent<HTMLDivElement>) {
    const start = gesture.current;
    if (!start || start.id !== e.pointerId) return;
    const dx = e.clientX - start.x;
    const dy = e.clientY - start.y;
    if (!start.axis && Math.max(Math.abs(dx), Math.abs(dy)) > 5) {
      start.axis = Math.abs(dx) > Math.abs(dy) ? "x" : "y";
      swiped.current = start.axis === "x";
      // Capture only a horizontal drag: an earlier capture retargets a plain click away from the card title link.
      if (swiped.current) e.currentTarget.setPointerCapture(e.pointerId);
    }
    if (start.axis === "x") setDrag(Math.max(-1, Math.min(1, dx / start.step)));
  }

  function finishDrag(e: PointerEvent<HTMLDivElement>, cancelled = false) {
    const start = gesture.current;
    if (!start || start.id !== e.pointerId) return;
    gesture.current = null;
    const dx = e.clientX - start.x;
    if (!cancelled && start.axis === "x" && Math.abs(dx) >= start.step * .18) {
      setPosition(p => p - Math.sign(dx));
    }
    setDrag(0);
  }

  function ignoreClickAfterSwipe(e: MouseEvent<HTMLDivElement>) {
    if (swiped.current && e.detail !== 0) e.preventDefault();
    swiped.current = false;
  }

  return (
    <>
      <div className={styles.stage} data-scrollable={count > 1} data-dragging={drag !== 0}
        onPointerDown={startDrag} onPointerMove={followPointer} onPointerUp={e => finishDrag(e)}
        onPointerCancel={e => finishDrag(e, true)} onLostPointerCapture={e => e.target === e.currentTarget && finishDrag(e, true)}
        onClickCapture={ignoreClickAfterSwipe}>
        {offsets.map(offset => {
          const slot = position + offset;
          const event = events[indexAt(slot)];
          return (
            <div key={slot} aria-hidden={offset !== 0} className={styles.slot} style={slotStyle(offset + drag)}>
              <EventCard event={event} action={offset === 0 && <EventRegistrationAction event={event} />}
                href={offset === 0 ? eventPagePath(event.id) : undefined} hide={carouselHiddenParts} />
            </div>
          );
        })}
      </div>
      {count > 1 && <div className={styles.controls}>
        <button type="button" aria-label="Предыдущее мероприятие" onClick={() => setPosition(p => p - 1)}>←</button>
        <span aria-live="polite" aria-atomic="true">{String(indexAt(position) + 1).padStart(2, "0")} / {String(count).padStart(2, "0")}</span>
        <button type="button" aria-label="Следующее мероприятие" onClick={() => setPosition(p => p + 1)}>→</button>
      </div>}
    </>
  );
}
