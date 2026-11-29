import { AccountControl } from "../../features/auth/AccountControl";
import { SiriusLogo } from "../../shared/ui/sirius-logo/SiriusLogo";
import styles from "./masthead.module.css";

export function SiteHeader() {
    return (
        <header className={styles.masthead}>
            <SiriusLogo className={styles.logo} />
            <AccountControl />
        </header>
    );
}
