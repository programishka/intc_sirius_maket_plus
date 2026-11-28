import type { CSSProperties } from "react";
import { Connection } from "./connection";
import { EventCarousel } from "../widgets/event-carousel/EventCarousel";

export default function Home() {
  return (
    <main>
      <header className="masthead">
        <span className="brand">
          <i aria-hidden="true">✳</i> Сириус
        </span>
        <span>Инновационный научно-технологический центр</span>
      </header>
      <div className="workspace">
        <section className="overview" aria-labelledby="title">
          <p className="eyebrow">Локальная среда</p>
          <h1 id="title">
            Цифровой
            <br />
            макет
          </h1>
          <Connection />
        </section>
        <div className="visual" aria-hidden="true">
          <div className="orbit-field">
            {Array.from({ length: 26 }, (_, index) => (
              <i key={index} style={{ "--index": index } as CSSProperties} />
            ))}
          </div>
        </div>
      </div>
      <EventCarousel />
    </main>
  );
}
