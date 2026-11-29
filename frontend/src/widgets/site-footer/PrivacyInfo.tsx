"use client";

import * as Dialog from "@radix-ui/react-dialog";
import styles from "./footer.module.css";

export function PrivacyInfo() {
  return (
    <Dialog.Root>
      <Dialog.Trigger type="button" className={styles.privacyLink}>Согласие на обработку<br />персональных данных</Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className={styles.overlay}>
          <Dialog.Content className={styles.dialog}>
            <Dialog.Title className={styles.title}>Обработка персональных данных</Dialog.Title>
            <Dialog.Description className={styles.description}>
              При подаче заявки сайт сохраняет имя, фамилию, электронную почту, телефон и категорию участника. Эти данные доступны организатору мероприятия.
              По вопросам обработки персональных данных можно обратиться в ИНТЦ «Сириус».
            </Dialog.Description>
            <a href="mailto:info@intc-sirius.ru">info@intc-sirius.ru</a>
            <Dialog.Close type="button" aria-label="Закрыть окно" className={styles.close}>×</Dialog.Close>
          </Dialog.Content>
        </Dialog.Overlay>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
