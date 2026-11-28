import type { CSSProperties } from "react";
import { Connection } from "./connection";
import { EventProgram } from "./EventProgram";

export default function Home() {
    return (
        <main>
            <header className="masthead">
                <span className="brand">
                    <i aria-hidden="true">✳</i> Сириус
                </span>
                <span>Инновационный научно-технологический центр</span>
            </header>

            <EventProgram />
        </main>
    );
}
