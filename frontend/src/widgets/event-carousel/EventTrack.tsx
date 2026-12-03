import { useRef, useState, type CSSProperties, type MouseEvent, type PointerEvent } from "react";
import { EventCard } from "../../entities/event/EventCard";
import { eventPagePath, type EventCardData } from "../../entities/event/model";
import { EventRegistrationAction } from "../../features/event-registration/EventRegistrationDialog";
import styles from "./carousel.module.css";

const carouselHiddenParts = ["audience", "participation"] as const;

/** A drag turns at most this many cards, so the pressed card stays rendered. */
const maxDrag = 3;

function dragDistance(dx: number, step: number) {
  return Math.max(-maxDrag, Math.min(maxDrag, dx / step));
}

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

function ArrowIcon({ direction }: { direction: "left" | "right" }) {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={direction === "left" ? "M16 10H4M9 5l-5 5 5 5" : "M4 10h12M11 5l5 5-5 5"} />
    </svg>
  );
}

export function EventTrack({ events }: { events: EventCardData[] }) {
  const [position, setPosition] = useState(0);
  const [drag, setDrag] = useState(0);
  const gesture = useRef<{ id: number; x: number; y: number; step: number; time: number; axis?: "x" | "y" } | null>(null);
  // A horizontal gesture ends with a click; it must not open the event page or select a card.
  const swiped = useRef(false);
  const count = events.length;
  // While dragging, the rendered window follows the card nearest to the center.
  const center = position - Math.round(drag);
  const indexAt = (slot: number) => ((slot % count) + count) % count;
  // Every event contributes to the shared grid row height, even when it is offscreen.
  // Short lists repeat to fill the three neighboring positions on either side.
  const slotCount = count === 1 ? 1 : Math.max(7, count);
  const offsets = Array.from({ length: slotCount }, (_, index) => index - Math.floor(slotCount / 2));

  function startDrag(e: PointerEvent<HTMLDivElement>) {
    if (count < 2 || !e.isPrimary || e.button !== 0) return;
    if (!(e.target instanceof Element) || !e.currentTarget.contains(e.target)) return;
    const card = e.currentTarget.firstElementChild as HTMLElement;
    const spacing = parseFloat(getComputedStyle(card).getPropertyValue("--near-step")) / 100;
    swiped.current = false;
    gesture.current = { id: e.pointerId, x: e.clientX, y: e.clientY, step: card.offsetWidth * spacing, time: e.timeStamp };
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
    if (start.axis === "x") setDrag(dragDistance(dx, start.step));
  }

  function finishDrag(e: PointerEvent<HTMLDivElement>, cancelled = false) {
    const start = gesture.current;
    if (!start || start.id !== e.pointerId) return;
    gesture.current = null;
    const dx = e.clientX - start.x;
    if (!cancelled && start.axis === "x") {
      const distance = dragDistance(dx, start.step);
      const quick = Math.abs(dx) > 24 && Math.abs(dx) / Math.max(1, e.timeStamp - start.time) > .4;
      // Even a short swipe turns one card; a long one lands on the nearest card.
      const turned = Math.round(distance) || (quick || Math.abs(distance) >= .18 ? Math.sign(distance) : 0);
      setPosition(p => p - turned);
    }
    setDrag(0);
  }

  function ignoreClickAfterSwipe(e: MouseEvent<HTMLDivElement>) {
    if (swiped.current && e.detail !== 0) {
      e.preventDefault();
      e.stopPropagation();
    }
    swiped.current = false;
  }

  return (
    <>
      <div className={styles.stage} data-scrollable={count > 1} data-dragging={drag !== 0}
        onPointerDown={startDrag} onPointerMove={followPointer} onPointerUp={e => finishDrag(e)}
        onPointerCancel={e => finishDrag(e, true)} onLostPointerCapture={e => e.target === e.currentTarget && finishDrag(e, true)}
        onClickCapture={ignoreClickAfterSwipe} onDragStart={e => e.preventDefault()}>
        {offsets.map(offset => {
          const slot = center + offset;
          const event = events[indexAt(slot)];
          const active = slot === position;
          return (
            <div key={slot} aria-hidden={!active} className={styles.slot} style={slotStyle(slot - position + drag)}
              onClick={active ? undefined : () => setPosition(slot)}>
              <EventCard event={event} variant="poster" action={active && <EventRegistrationAction event={event} />}
                href={active ? eventPagePath(event.id) : undefined} hide={carouselHiddenParts} />
            </div>
          );
        })}
      </div>
      {count > 1 && <div className={styles.controls}>
        <button type="button" aria-label="Предыдущее мероприятие" onClick={() => setPosition(p => p - 1)}><ArrowIcon direction="left" /></button>
        <span aria-live="polite" aria-atomic="true">{String(indexAt(position) + 1).padStart(2, "0")} / {String(count).padStart(2, "0")}</span>
        <button type="button" aria-label="Следующее мероприятие" onClick={() => setPosition(p => p + 1)}><ArrowIcon direction="right" /></button>
      </div>}
    </>
  );
}
