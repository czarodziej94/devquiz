import { connection } from "next/server";
import { Suspense } from "react";
import { CategoryCreateForm } from "@/components/admin/CategoryCreateForm";
import { CategoryRow } from "@/components/admin/CategoryRow";
import { serverApi } from "@/lib/api/server";
import { requireAdmin, sessionHeaders } from "@/lib/auth";
import styles from "../admin.module.css";

export const metadata = { title: "Kategorie | Panel admina | DevQuiz" };

export default function AdminCategoriesPage() {
  return (
    <main>
      <h1>Kategorie</h1>
      <Suspense fallback={<p>Ładowanie…</p>}>
        <Categories />
      </Suspense>
    </main>
  );
}

async function Categories() {
  await requireAdmin();
  await connection();
  const headers = (await sessionHeaders()) ?? undefined;
  const api = serverApi();
  const [categories, tracks] = await Promise.all([
    api.GET("/api/admin/categories", { headers }).catch(() => null),
    api.GET("/api/tracks").catch(() => null),
  ]);
  if (!categories?.data || !tracks?.data) return <p>Nie udało się pobrać kategorii.</p>;

  return (
    <>
      <p className={styles.hint}>
        Zablokowana kategoria odblokowuje się, gdy punkty trwałe gracza osiągną próg (punkty nie są
        wydawane). Bez progu nie da się jej odblokować punktami. Proponowane progi: expert 2500,
        moduł specjalny 6000. Pytania: zatwierdzone / szkice / wycofane.
      </p>
      <table className={styles.table}>
        <caption className="sr-only">Kategorie</caption>
        <thead>
          <tr>
            <th scope="col">Ścieżka / slug</th>
            <th scope="col">Nazwa</th>
            <th scope="col">Dostęp</th>
            <th scope="col">Próg (pkt)</th>
            <th scope="col" className={styles.num}>
              Pytania
            </th>
            <th scope="col">Akcja</th>
          </tr>
        </thead>
        <tbody>
          {categories.data.map((category) => (
            <CategoryRow key={category.id} category={category} />
          ))}
        </tbody>
      </table>
      <CategoryCreateForm tracks={tracks.data} />
    </>
  );
}
