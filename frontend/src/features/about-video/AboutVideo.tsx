import styles from "./about-video.module.css";

export function AboutVideo() {
  return (
    <video className={styles.video} src="/about/about.webm" poster="/about/about-poster.webp"
      width="1920" height="1080" controls playsInline preload="none" aria-label="Видео о проекте">
      Браузер не поддерживает видео. <a href="/about/about.webm">Скачать ролик</a>
    </video>
  );
}
