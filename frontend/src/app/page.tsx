import { fetchEventCategories, fetchEventFilterOptions, fetchEvents } from "../entities/event/api";
import { parseEventFilter } from "../entities/event/filter";
import { SiteHeader } from "../widgets/site-header/SiteHeader";
import { EventProgram } from "./EventProgram";

export const dynamic = "force-dynamic";

/** Сколько событий показывает «Афиша» по фильтру; карусель берёт ближайшие 10. */
const afishaLimit = 50;

export default async function Home({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
    const params = await searchParams;
    const categoryDirectory = fetchEventCategories();
    const eventFilter = params.category
        ? categoryDirectory.then(categories => parseEventFilter(params, categories))
        : Promise.resolve(parseEventFilter(params, []));
    const [upcoming, schedule, filterOptions, categories, filter] = await Promise.all([
        fetchEvents(),
        eventFilter.then(filter => fetchEvents(filter, afishaLimit)),
        fetchEventFilterOptions(),
        categoryDirectory,
        eventFilter,
    ]);
    return (
        <>
            <SiteHeader />

            <main>
                <EventProgram upcoming={upcoming} schedule={schedule} filter={filter} filterOptions={filterOptions} categories={categories} />
            </main>
        </>
    );
}
