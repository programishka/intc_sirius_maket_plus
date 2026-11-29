import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { fetchEvent } from "../../../entities/event/api";
import { EventDetails } from "../../../widgets/event-details/EventDetails";
import { EventLoadError } from "../../../widgets/event-details/EventLoadError";
import { SiteHeader } from "../../../widgets/site-header/SiteHeader";

export const dynamic = "force-dynamic";

type EventPageProps = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: EventPageProps): Promise<Metadata> {
  const result = await fetchEvent((await params).id);
  return result.status === "found" ? { title: `${result.event.title} · ИНТЦ Сириус` } : {};
}

export default async function EventPage({ params }: EventPageProps) {
  const result = await fetchEvent((await params).id);
  if (result.status === "not-found") notFound();

  return (
    <>
      <SiteHeader />
      <main>
        {result.status === "found" ? <EventDetails event={result.event} /> : <EventLoadError />}
      </main>
    </>
  );
}
