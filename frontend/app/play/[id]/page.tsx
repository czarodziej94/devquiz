import { Suspense } from "react";
import { GameScreen } from "@/components/GameScreen";

// `params` is runtime data (the id is unknown at build time). With cacheComponents it must be
// awaited below a <Suspense> boundary, so the static shell renders instantly and only
// <GameLoader> waits for the request.
export default function PlayPage({ params }: PageProps<"/play/[id]">) {
  return (
    <main>
      <Suspense fallback={<p>Ładowanie…</p>}>
        <GameLoader params={params} />
      </Suspense>
    </main>
  );
}

async function GameLoader({ params }: { params: PageProps<"/play/[id]">["params"] }) {
  const { id } = await params;
  return <GameScreen gameId={id} />;
}
