import { fetchEvents } from "../entities/event/api";
import { SiteHeader } from "../widgets/site-header/SiteHeader";
import { EventProgram } from "./EventProgram";

export const dynamic = "force-dynamic";

export default async function Home() {
    const events = await fetchEvents();
    return (
        <>
            <SiteHeader />

            <main>
                <EventProgram events={events} />
            </main>
        </>
    );
}
