import Link from "next/link";
import { AccountControl } from "../../features/auth/AccountControl";
import { SiriusLogo } from "../../shared/ui/sirius-logo/SiriusLogo";
import styles from "./masthead.module.css";

export function SiteHeader() {
    return (
        <header className={styles.masthead}>
            <Link href="/" aria-label="ИНТЦ «Сириус» — на главную">
                <SiriusLogo className={styles.logo} />
            </Link>
            <div className={styles.controls}>
                <nav className={styles.nav} aria-label="Основная навигация">
                    <Link href="/">Мероприятия</Link>
                    <Link href="/about">О проекте</Link>
                </nav>
                <AccountControl />
            </div>
        </header>
    );
}
