import Link from "next/link";
import { Suspense } from "react";
import styles from "./login.module.css";

export const metadata = { title: "Logowanie | DevQuiz" };

const ERRORS: Record<string, string> = {
  email_not_verified:
    "Ten dostawca nie potwierdził Twojego adresu e-mail. Zweryfikuj go u dostawcy albo użyj innego logowania.",
  oauth_failed: "Logowanie nie powiodło się. Spróbuj ponownie.",
  account_deleted: "To konto zostało usunięte.",
};

export default function LoginPage({ searchParams }: PageProps<"/login">) {
  return (
    <main>
      <h1>Zaloguj się</h1>
      <p>Logowanie zapisuje historię Twoich gier i statystyki.</p>
      <Suspense>
        <LoginError searchParams={searchParams} />
      </Suspense>
      {/* Plain <a>, not <Link>: this is a full-page redirect to the provider (via FastAPI),
          and a prefetch of the login URL would start an OAuth flow in the background. */}
      <p className={styles.buttons}>
        <a className={styles.button} href="/api/auth/google/login">
          Zaloguj przez Google
        </a>
        <a className={styles.button} href="/api/auth/github/login">
          Zaloguj przez GitHub
        </a>
      </p>
      <p>
        <Link href="/">Wróć na stronę główną</Link>
      </p>
    </main>
  );
}

// Reading searchParams is request-time data, hence its own Suspense boundary.
async function LoginError({ searchParams }: Pick<PageProps<"/login">, "searchParams">) {
  const { error } = await searchParams;
  const message = typeof error === "string" ? ERRORS[error] : undefined;
  return message ? <p role="alert">{message}</p> : null;
}
