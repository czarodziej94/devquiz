import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";
import { QuestionMetaForm } from "@/components/admin/QuestionMetaForm";
import { QuestionStatusControl } from "@/components/admin/QuestionStatusControl";
import { TranslationForm } from "@/components/admin/TranslationForm";
import { serverApi } from "@/lib/api/server";
import { requireAdmin, sessionHeaders } from "@/lib/auth";
import styles from "../../admin.module.css";

export const metadata = { title: "Pytanie | Panel admina | DevQuiz" };

export default function AdminQuestionPage({ params }: PageProps<"/admin/questions/[id]">) {
  return (
    <main>
      <p>
        <Link href="/admin/questions">← Lista pytań</Link>
      </p>
      <Suspense fallback={<p>Ładowanie…</p>}>
        <QuestionEditor params={params} />
      </Suspense>
    </main>
  );
}

async function QuestionEditor({ params }: { params: PageProps<"/admin/questions/[id]">["params"] }) {
  await requireAdmin();
  await connection();
  const { id } = await params;
  const headers = (await sessionHeaders()) ?? undefined;
  const api = serverApi();
  const [question, categories] = await Promise.all([
    api
      .GET("/api/admin/questions/{question_id}", { params: { path: { question_id: id } }, headers })
      .catch(() => null),
    api.GET("/api/admin/categories", { headers }).catch(() => null),
  ]);
  if (question?.response.status === 404 || question?.response.status === 422) notFound();
  if (!question?.data || !categories?.data) return <p>Nie udało się pobrać pytania.</p>;
  const q = question.data;
  const optionTexts = q.translations.find((t) => t.locale === "pl")?.options ?? [];

  return (
    <>
      <h1>{q.external_id}</h1>
      <div className={styles.actions}>
        <QuestionStatusControl questionId={q.id} status={q.status} />
        {q.open_reports > 0 && (
          <Link href={`/admin/reports?question=${q.id}`}>Otwarte zgłoszenia: {q.open_reports}</Link>
        )}
      </div>
      <QuestionMetaForm question={q} categories={categories.data} optionTexts={optionTexts} />
      {q.translations.length === 0 && (
        <p>To pytanie nie ma jeszcze żadnego tłumaczenia, więc nie można go zatwierdzić.</p>
      )}
      {q.translations.map((t) => (
        <TranslationForm
          key={t.locale}
          questionId={q.id}
          translation={t}
          approved={q.status === "approved"}
        />
      ))}
    </>
  );
}
