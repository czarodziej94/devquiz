import { redirect } from "next/navigation";
import { Suspense } from "react";
import { DeleteAccountButton } from "@/components/DeleteAccountButton";
import { NicknameForm } from "@/components/NicknameForm";
import { serverApi } from "@/lib/api/server";
import { requireUser, sessionHeaders } from "@/lib/auth";
import styles from "./profile.module.css";

export const metadata = { title: "Profil | DevQuiz" };

export default function ProfilePage() {
  return (
    <main>
      <h1>Profil</h1>
      <Suspense fallback={<p>Ładowanie…</p>}>
        <Profile />
      </Suspense>
    </main>
  );
}

const MODES = { learning: "nauka", ladder: "drabinka", review: "powtórki" } as const;
const STATUSES = { active: "w toku", finished: "zakończona", abandoned: "porzucona" } as const;

async function Profile() {
  const user = await requireUser();
  if (!user.display_name) redirect("/welcome");

  const headers = await sessionHeaders();
  const { data: stats } = headers
    ? await serverApi()
        .GET("/api/me/stats", { headers })
        .catch(() => ({ data: undefined }))
    : { data: undefined };

  return (
    <>
      <p>Twój e-mail ({user.email}) widzisz tylko Ty.</p>
      <NicknameForm initial={user.display_name} />

      <h2>Skuteczność per kategoria</h2>
      {!stats || stats.categories.length === 0 ? (
        <p>Brak odpowiedzi. Zagraj w tryb nauki, a tu pojawią się statystyki.</p>
      ) : (
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Kategoria</th>
              <th>Odpowiedzi</th>
              <th>Poprawne</th>
              <th>Skuteczność</th>
            </tr>
          </thead>
          <tbody>
            {stats.categories.map((c) => (
              <tr key={c.category_slug}>
                <td>{c.category_name}</td>
                <td>{c.answered}</td>
                <td>{c.correct}</td>
                <td>{Math.round(c.accuracy * 100)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2>Historia gier</h2>
      {!stats || stats.games.length === 0 ? (
        <p>Brak gier.</p>
      ) : (
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Data</th>
              <th>Tryb</th>
              <th>Kategoria</th>
              <th>Status</th>
              <th>Poprawne</th>
            </tr>
          </thead>
          <tbody>
            {stats.games.map((g) => (
              <tr key={g.id}>
                <td>{new Date(g.created_at).toLocaleDateString("pl-PL")}</td>
                <td>{MODES[g.mode]}</td>
                <td>{g.category_name ?? "mieszane"}</td>
                <td>{STATUSES[g.status]}</td>
                <td>
                  {g.correct}/{g.answered}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h2>Usuwanie konta</h2>
      <p>
        Usunięcie konta kasuje Twój e-mail, nick i powiązanie z Google lub GitHubem. Historia gier
        zostaje bez żadnych danych osobowych.
      </p>
      <DeleteAccountButton />
    </>
  );
}
