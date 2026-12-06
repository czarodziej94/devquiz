import { Suspense } from "react";
import { LadderScreen } from "@/components/LadderScreen";

export const metadata = { title: "Tryb rankingowy | DevQuiz" };

// Same pattern as /play/[id]: `params` is request-time data, so it is awaited below <Suspense>.
export default function LadderPlayPage({ params }: PageProps<"/ladder/[id]">) {
  return (
    <main>
      <Suspense fallback={<p>Ładowanie…</p>}>
        <GameLoader params={params} />
      </Suspense>
    </main>
  );
}

async function GameLoader({ params }: { params: PageProps<"/ladder/[id]">["params"] }) {
  const { id } = await params;
  return <LadderScreen gameId={id} />;
}
