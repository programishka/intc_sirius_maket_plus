import dynamic from "next/dynamic";
import { Component, type ReactNode } from "react";
import type { EventCardData } from "../../entities/event/model";
import { EventTrack } from "./EventTrack";
import styles from "./carousel.module.css";

const NeuralBackground = dynamic(() => import("./NeuralBackground").then(module => module.NeuralBackground), { ssr: false });

class BackgroundBoundary extends Component<{ children: ReactNode }> {
  state = { failed: false };

  static getDerivedStateFromError() { return { failed: true }; }

  render() {
    return this.state.failed ? <div aria-hidden="true" className={styles.neuralBackground} /> : this.props.children;
  }
}

export function EventCarousel({ events, children }: { events?: EventCardData[]; children?: ReactNode }) {
  return (
    <section className={styles.section} aria-labelledby="events-heading">
      <BackgroundBoundary><NeuralBackground /></BackgroundBoundary>
      <h2 id="events-heading">Мероприятия этой недели</h2>
      {events ? <EventTrack events={events} /> : children}
    </section>
  );
}
