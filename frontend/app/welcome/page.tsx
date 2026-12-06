import { redirect } from "next/navigation";
import { Suspense } from "react";
import { NicknameForm } from "@/components/NicknameForm";
import { requireUser } from "@/lib/auth";

export const metadata = { title: "Wybierz nick | DevQuiz" };

export default function WelcomePage() {
  return (
    <main>
      <h1>Witaj w DevQuiz</h1>
      <p>Wybierz nick. Tylko on będzie widoczny dla innych graczy, nigdy Twój e-mail.</p>
      <Suspense>
        <WelcomeForm />
      </Suspense>
    </main>
  );
}

async function WelcomeForm() {
  const user = await requireUser();
  if (user.display_name) redirect("/profile");
  return <NicknameForm redirectTo="/profile" />;
}
