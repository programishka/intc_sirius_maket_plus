import { AccountControl } from "../features/auth/AccountControl";
import { EventProgram } from "./EventProgram";

export default function Home() {
    return (
        <main>
            <header className="masthead">
                <span className="brand">
                    <i aria-hidden="true">✳</i> Сириус
                </span>
                <span className="masthead-description">Инновационный научно-технологический центр</span>
                <AccountControl />
            </header>

            <EventProgram />
        </main>
    );
}
