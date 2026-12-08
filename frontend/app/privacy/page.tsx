import Link from "next/link";

export const metadata = { title: "Polityka prywatności | DevQuiz" };

// DRAFT. The facts below describe what the code actually does (see SPEC.md, section 7), but the
// legal wording, the controller's identity and the legal bases must be confirmed by a lawyer.
// Fields in [BRACKETS] must be filled in before launch.
export default function PrivacyPage() {
  return (
    <main>
      <h1>Polityka prywatności</h1>
      <p role="note">
        <strong>Wersja robocza.</strong> Przed publicznym startem wymaga weryfikacji prawnej i
        uzupełnienia danych administratora.
      </p>

      <h2>Kto jest administratorem</h2>
      <p>
        Administratorem danych jest [IMIĘ I NAZWISKO LUB NAZWA FIRMY, ADRES]. Kontakt w sprawach
        danych osobowych: [ADRES E-MAIL].
      </p>

      <h2>Jakie dane zbieramy i po co</h2>
      <ul>
        <li>
          <strong>Adres e-mail i identyfikator konta u dostawcy logowania</strong> (Google lub
          GitHub): żeby rozpoznać Cię przy kolejnym logowaniu. Przyjmujemy tylko zweryfikowany
          adres. Nie widzą go inni gracze.
        </li>
        <li>
          <strong>Nick</strong>, który wybierasz sam: jedyna informacja o Tobie widoczna publicznie
          (w rankingu). Nie pobieramy imienia ani zdjęcia z konta Google lub GitHub.
        </li>
        <li>
          <strong>Historia gier i statystyki</strong> (odpowiedzi, wyniki, punkty, harmonogram
          powtórek, odblokowane kategorie): żeby działały ranking, powtórki i odblokowania.
        </li>
        <li>
          <strong>Treść zgłoszeń błędów w pytaniach</strong>, jeśli je wyślesz.
        </li>
        <li>
          <strong>Dane techniczne w logach serwera</strong> (m.in. adres IP, czas i adres żądania):
          żeby chronić serwis przed nadużyciami i naprawiać błędy. Logi są przechowywane 30 dni.
        </li>
      </ul>

      <h2>Pliki cookie</h2>
      <p>Używamy wyłącznie ciasteczek niezbędnych do działania serwisu. Nie ma reklam ani analityki.</p>
      <ul>
        <li>
          <code>dq_session</code>: sesja po zalogowaniu, 30 dni lub do wylogowania.
        </li>
        <li>
          <code>dq_anon</code>: losowy identyfikator, dzięki któremu niezalogowany gracz wraca do
          swojej gry, 90 dni.
        </li>
        <li>
          <code>dq_oauth</code>: zabezpieczenie procesu logowania, 10 minut.
        </li>
      </ul>

      <h2>Komu przekazujemy dane</h2>
      <p>
        Serwis działa na infrastrukturze Google Cloud w regionie europejskim (Belgia). Logowanie
        obsługują Google i GitHub, które przetwarzają dane według własnych zasad. [DO UZUPEŁNIENIA
        PRZEZ PRAWNIKA: podmioty przetwarzające, umowy powierzenia, ewentualne transfery poza EOG.]
      </p>

      <h2>Jak długo przechowujemy dane</h2>
      <p>
        Dane konta przechowujemy do czasu jego usunięcia. Po usunięciu konta e-mail, nick i
        powiązanie z kontem Google lub GitHub są kasowane nieodwracalnie, a pozostałe dane gier
        tracą jakiekolwiek powiązanie z Tobą. Kopie zapasowe bazy są przechowywane do 7 dni, więc
        dane z usuniętego konta mogą w nich pozostać do wygaśnięcia kopii.
      </p>

      <h2>Twoje prawa</h2>
      <p>
        Możesz usunąć konto samodzielnie w zakładce{" "}
        <Link href="/profile">Profil</Link>. Masz też prawo dostępu do danych, ich sprostowania,
        ograniczenia przetwarzania, przenoszenia, sprzeciwu oraz skargi do Prezesa Urzędu Ochrony
        Danych Osobowych. Skontaktuj się z nami pod adresem podanym wyżej.
      </p>

      <p>
        <Link href="/terms">Regulamin</Link> · <Link href="/">Strona główna</Link>
      </p>
    </main>
  );
}
