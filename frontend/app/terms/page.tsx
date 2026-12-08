import Link from "next/link";

export const metadata = { title: "Regulamin | DevQuiz" };

// DRAFT. Must be reviewed by a lawyer; fields in [BRACKETS] must be filled in before launch.
export default function TermsPage() {
  return (
    <main>
      <h1>Regulamin</h1>
      <p role="note">
        <strong>Wersja robocza.</strong> Przed publicznym startem wymaga weryfikacji prawnej i
        uzupełnienia danych usługodawcy.
      </p>

      <h2>1. Usługa</h2>
      <p>
        DevQuiz to bezpłatny serwis z pytaniami testowymi z wiedzy programistycznej. Prowadzi go
        [IMIĘ I NAZWISKO LUB NAZWA FIRMY, ADRES, KONTAKT]. Z trybu nauki i pytania dnia można
        korzystać bez konta. Tryb rankingowy, powtórki i odblokowania wymagają logowania przez
        Google lub GitHub.
      </p>

      <h2>2. Zasady korzystania</h2>
      <ul>
        <li>Nick nie może być obraźliwy ani podszywać się pod obsługę serwisu. Możemy go wyczyścić.</li>
        <li>
          Nie wolno oszukiwać w rankingu ani automatyzować odpowiedzi (skrypty, boty), ani
          obciążać serwisu nadmierną liczbą żądań. Serwis ogranicza liczbę żądań.
        </li>
        <li>Możemy zablokować konto, które łamie te zasady.</li>
      </ul>

      <h2>3. Punkty i ranking</h2>
      <p>
        Punkty i miejsca w rankingu nie mają wartości pieniężnej i nie można ich wymienić na nagrody.
        Zasady punktacji i odblokowań opisuje sam serwis i mogą się zmieniać.
      </p>

      <h2>4. Treść pytań</h2>
      <p>
        Pytania powstają przy użyciu narzędzi AI i są sprawdzane przez człowieka, ale mogą zawierać
        błędy lub się zdezaktualizować. Służą do nauki i nie stanowią porady ani certyfikatu wiedzy.
        Błąd możesz zgłosić przy pytaniu.
      </p>

      <h2>5. Odpowiedzialność</h2>
      <p>
        [DO UZUPEŁNIENIA PRZEZ PRAWNIKA: zakres odpowiedzialności, dostępność serwisu, zmiany i
        zakończenie usługi.]
      </p>

      <h2>6. Konto i dane</h2>
      <p>
        Konto możesz usunąć w dowolnej chwili w zakładce <Link href="/profile">Profil</Link>. Zasady
        przetwarzania danych opisuje <Link href="/privacy">polityka prywatności</Link>.
      </p>

      <h2>7. Zmiany regulaminu</h2>
      <p>[DO UZUPEŁNIENIA PRZEZ PRAWNIKA: tryb informowania o zmianach, prawo właściwe.]</p>

      <p>
        <Link href="/privacy">Polityka prywatności</Link> · <Link href="/">Strona główna</Link>
      </p>
    </main>
  );
}
