import { fetchEvents } from "../entities/event/api";
import { AccountControl } from "../features/auth/AccountControl";
import { SiriusLogo } from "../shared/ui/sirius-logo/SiriusLogo";
import { EventProgram } from "./EventProgram";
import styles from "./masthead.module.css";

export const dynamic = "force-dynamic";

export default async function Home() {
    const events = await fetchEvents();
    return (
        <>
            <header className={styles.masthead}>
                <SiriusLogo className={styles.logo} />
                <nav className={styles.navigation} aria-label="Основная навигация">
                    <a href="https://intc.sirius.ru/about/chto-takoe-intts/">О проекте</a>
                    <a href="https://intc.sirius.ru/services/dlya-biznesa/">Для резидентов</a>
                </nav>
                <AccountControl />
            </header>

            <main>
                <EventProgram events={events} />
            </main>
        </>
    );
}
