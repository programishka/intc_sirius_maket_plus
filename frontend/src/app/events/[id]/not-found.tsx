import { EventNotFound } from "../../../widgets/event-details/EventNotFound";
import { SiteHeader } from "../../../widgets/site-header/SiteHeader";

export default function EventNotFoundPage() {
  return (
    <>
      <SiteHeader />
      <main>
        <EventNotFound />
      </main>
    </>
  );
}
