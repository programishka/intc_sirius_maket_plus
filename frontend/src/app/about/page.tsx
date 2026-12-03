import type { Metadata } from "next";
import { AboutVideo } from "../../features/about-video/AboutVideo";
import { SiteHeader } from "../../widgets/site-header/SiteHeader";
import { transcript } from "./transcript";
import styles from "./about.module.css";

export const metadata: Metadata = {
  title: "О проекте · ИНТЦ Сириус",
  description: "Видео о проекте: афиша мероприятий ИНТЦ «Сириус».",
};

export default function AboutPage() {
  return (
    <>
      <SiteHeader />
      <main className={styles.about}>
        <h1 className={styles.title}>О проекте</h1>
        <AboutVideo />
        <section className={styles.transcript} aria-labelledby="transcript-title">
          <h2 id="transcript-title" className={styles.subtitle}>Расшифровка видео</h2>
          {transcript.map(({ time, text }) => (
            <div key={time} className={styles.fragment}>
              <span className={styles.time}>{time}</span>
              <p>{text}</p>
            </div>
          ))}
        </section>
      </main>
    </>
  );
}
