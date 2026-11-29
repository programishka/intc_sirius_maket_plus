"use client";

import { useState } from "react";
import styles from "./event-details.module.css";

/** Обложка события: первое изображение, при его отсутствии или ошибке — промо-изображение. */
export function EventCover({ images, promoImage }: { images: string[]; promoImage: string }) {
  const [failed, setFailed] = useState<string[]>([]);
  const cover = [images?.[0], promoImage].find(src => src && !failed.includes(src));
  if (!cover) return null;

  return (
    <div className={styles.cover}>
      <img key={cover} src={cover} alt="" decoding="async" onError={() => setFailed(previous => [...previous, cover])} />
    </div>
  );
}
