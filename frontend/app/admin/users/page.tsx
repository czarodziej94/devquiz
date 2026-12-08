import { Suspense } from "react";
import { ResetNicknameForm } from "@/components/admin/ResetNicknameForm";
import { requireAdmin } from "@/lib/auth";
import styles from "../admin.module.css";

export const metadata = { title: "Nicki | Panel admina | DevQuiz" };

export default function AdminUsersPage() {
  return (
    <main>
      <h1>Nicki</h1>
      <Suspense fallback={<p>Ładowanie…</p>}>
        <Guarded />
      </Suspense>
    </main>
  );
}

async function Guarded() {
  await requireAdmin();
  return (
    <>
      <p className={styles.hint}>
        Gdy nick jest obraźliwy, wyczyść go: gracz znika z rankingu i przy następnej wizycie musi
        wybrać nowy nick (nowy nick przechodzi filtr zakazanych słów). Konto zostaje.
      </p>
      <ResetNicknameForm />
    </>
  );
}
