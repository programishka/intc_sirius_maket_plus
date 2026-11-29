import { fetchEventFilterOptions, fetchEvents } from "../entities/event/api";
import { parseEventFilter } from "../entities/event/filter";
import { SiteHeader } from "../widgets/site-header/SiteHeader";
import { EventProgram } from "./EventProgram";

export const dynamic = "force-dynamic";

/** Сколько событий показывает «Афиша» по фильтру; карусель берёт ближайшие 10. */
const afishaLimit = 50;

export default async function Home({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
    const filter = parseEventFilter(await searchParams);
    const [upcoming, schedule, filterOptions] = await Promise.all([
        fetchEvents(),
        fetchEvents(filter, afishaLimit),
        fetchEventFilterOptions(),
    ]);
    return (
        <>
            <SiteHeader />

            <main>
                <EventProgram upcoming={upcoming} schedule={schedule} filter={filter} filterOptions={filterOptions} />
            </main>
        </>
    );
}
