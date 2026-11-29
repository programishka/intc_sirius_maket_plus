import { NeuralBackground } from "../../shared/ui/neural-background/NeuralBackground";
import { PrivacyInfo } from "./PrivacyInfo";
import styles from "./footer.module.css";

export function SiteFooter() {
  return (
    <footer className={styles.footer}>
      <NeuralBackground />
      <div className={styles.inner}>
        <div className={styles.legal}>
          <PrivacyInfo />
          <p>© ИНТЦ «Сириус», 2019–2026<br />Все права защищены</p>
        </div>
        <div>
          <h2>Контакты</h2>
          <address className={styles.contacts}>
            <a href="tel:+78001007663">8 800 100-76-63</a>
            <a href="mailto:info@intc-sirius.ru">info@intc-sirius.ru</a>
            <a className={styles.social} href="https://vk.ru/sirius_ic" aria-label="ИНТЦ «Сириус» во ВКонтакте">
              <img src="/brand/vk.svg" alt="" width="40" height="40" />
            </a>
          </address>
        </div>
        <div>
          <h2>Проект создан при поддержке</h2>
          <img className={styles.ministry} src="/brand/ministry-economy.png" width="419" height="147"
            alt="Министерство экономического развития Российской Федерации" />
        </div>
      </div>
    </footer>
  );
}
