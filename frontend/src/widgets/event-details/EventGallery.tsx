"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useRef, useState, type KeyboardEvent } from "react";
import styles from "./gallery.module.css";

/** Миниатюры фотографий события и просмотр фото крупно в диалоге. */
export function EventGallery({ photos, title }: { photos: string[]; title: string }) {
  const [openIndex, setOpenIndex] = useState<number | null>(null);
  const openedFrom = useRef<HTMLButtonElement | null>(null);
  const count = photos.length;
  const showPhoto = (step: number) => setOpenIndex(index => index === null ? null : (index + step + count) % count);

  function pageWithArrows(event: KeyboardEvent) {
    if (event.key === "ArrowRight") showPhoto(1);
    else if (event.key === "ArrowLeft") showPhoto(-1);
    else return;
    event.preventDefault();
  }

  return (
    <>
      <ul className={styles.thumbnails} aria-label="Фотографии события">
        {photos.map((src, index) => (
          <li key={src}>
            <button type="button" className={styles.thumbnail} aria-label={`Фото ${index + 1} из ${count} — ${title}`}
              onClick={event => { openedFrom.current = event.currentTarget; setOpenIndex(index); }}>
              <img src={src} alt="" loading="lazy" decoding="async" />
            </button>
          </li>
        ))}
      </ul>

      <Dialog.Root open={openIndex !== null} onOpenChange={open => { if (!open) setOpenIndex(null); }}>
        <Dialog.Portal>
          <Dialog.Overlay className={styles.overlay}>
            <Dialog.Content className={styles.viewer} aria-describedby={undefined} onKeyDown={pageWithArrows}
              onCloseAutoFocus={event => { event.preventDefault(); openedFrom.current?.focus(); }}>
              {openIndex !== null && <>
                <img className={styles.photo} src={photos[openIndex]} alt={`${title}, фото ${openIndex + 1}`} />
                <div className={styles.bar}>
                  <Dialog.Title className={styles.counter}>Фото {openIndex + 1} из {count}</Dialog.Title>
                  {count > 1 && <div className={styles.paging}>
                    <button type="button" aria-label="Предыдущее фото" onClick={() => showPhoto(-1)}>←</button>
                    <button type="button" aria-label="Следующее фото" onClick={() => showPhoto(1)}>→</button>
                  </div>}
                  <Dialog.Close className={styles.close}>Закрыть</Dialog.Close>
                </div>
              </>}
            </Dialog.Content>
          </Dialog.Overlay>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
