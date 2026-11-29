import type { Metadata } from "next";
import { Suspense } from "react";
import { notFound } from "next/navigation";
import { fetchEvent, fetchEvents } from "../../../entities/event/api";
import { emptyEventFilter } from "../../../entities/event/filter";
import { RelatedEventCards } from "../../../widgets/event-details/RelatedEventCards";
import { EventDetails } from "../../../widgets/event-details/EventDetails";
import { EventLoadError } from "../../../widgets/event-details/EventLoadError";
import { SiteHeader } from "../../../widgets/site-header/SiteHeader";

export const dynamic = "force-dynamic";

type EventPageProps = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: EventPageProps): Promise<Metadata> {
  const result = await fetchEvent((await params).id);
  return result.status === "found" ? { title: `${result.event.title} · ИНТЦ Сириус` } : {};
}

async function RelatedEvents({ id, eventType }: { id: string; eventType: string }) {
  const limit = 3;
  const filter = { ...emptyEventFilter, values: { ...emptyEventFilter.values, type: [eventType] } };
  const matches = await fetchEvents(filter, limit + 1);
  if (!Array.isArray(matches)) return null;
  const related = matches.filter(event => event.id !== id).slice(0, limit);
  return related.length ? <RelatedEventCards events={related} /> : null;
}

export default async function EventPage({ params }: EventPageProps) {
  const result = await fetchEvent((await params).id);
  if (result.status === "not-found") notFound();

  return (
    <>
      <SiteHeader />
      <main>
        {result.status === "found" ? (
          <>
            <EventDetails event={result.event} />
            <Suspense fallback={null}>
              <RelatedEvents id={result.event.id} eventType={result.event.event_type} />
            </Suspense>
          </>
        ) : <EventLoadError />}
      </main>
    </>
  );
}
