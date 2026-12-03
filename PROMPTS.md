# Prompty etapów dla Claude Code

Jak używać: skopiuj `SPEC.md` i `CLAUDE.md` do katalogu głównego repo. Każdy etap zaczynaj w nowej sesji Claude Code i wklej prompt etapu w całości. Do następnego etapu przechodź dopiero po spełnieniu kryteriów ukończenia.

Na koniec każdego etapu możesz wkleić prompt przeglądu z końca tego pliku.

---

## Etap 1 — Szkielet i wdrożenie

```
Zaczynamy etap 1 z SPEC.md (sekcja 10): szkielet projektu i pierwsze wdrożenie.

Cel: puste, ale działające end to end repo. Strona główna w Next.js pobiera i
wyświetla odpowiedź z endpointu GET /api/health w FastAPI, lokalnie i na Cloud Run.

Zakres:
- struktura monorepo z SPEC.md, sekcja 2
- backend: FastAPI, konfiguracja z zmiennych środowiskowych, połączenie z
  Postgresem, Alembic z pustą migracją początkową, pytest, ruff
- frontend: Next.js App Router z TypeScript strict, rewrites /api/* do backendu
- docker-compose: api, web, postgres
- CI w GitHub Actions: lint i testy obu części
- GCP wg SPEC.md, sekcja 9: Cloud Run (api, web), Cloud SQL, Artifact Registry,
  Secret Manager, wdrożenie z GitHub Actions, alert budżetowy, max-instances

Poza zakresem: modele domenowe, logowanie, stylowanie.

Pracuj jako mentor zgodnie z CLAUDE.md. Konfigurację (Docker, CI, infra) możesz
pisać sam, ale przed każdym plikiem powiedz, po co on jest. Kod aplikacji piszę ja.
Zacznij od planu zadań w kolejności wykonania i poczekaj na moją akceptację.
Przy części frontendowej wyjaśnij mi: czym różni się Server Component od Client
Component, jak działa routing oparty na plikach i gdzie wykonuje się fetch.
Przy GCP prowadź mnie krok po kroku komendami gcloud i mów, co kosztuje.

Kryteria ukończenia:
- docker compose up uruchamia całość, strona pokazuje status z API i bazy
- CI przechodzi na pull requeście
- merge do main wdraża obie usługi na Cloud Run
- alert budżetowy i limit instancji są ustawione
```

---

## Etap 2 — Sesja nauki bez logowania

```
Zaczynamy etap 2 z SPEC.md: tryb nauki dostępny bez logowania.

Cel: gość wybiera kategorię, odpowiada na 10 pytań, po każdym widzi poprawną
odpowiedź i wyjaśnienie, na końcu podsumowanie.

Zakres:
- modele i migracje: tracks, categories, questions, question_translations,
  game_sessions, game_answers (SPEC.md, sekcja 5)
- skrypt importu pytań z content/*.json jako draft (format w QUESTION_PIPELINE.md)
- SQLAdmin do przeglądania i zatwierdzania pytań, chroniony hasłem ze zmiennej
  środowiskowej do czasu wprowadzenia kont
- silnik gry z interfejsem reguł i implementacją LearningRules
- endpointy: katalog, POST /games, GET /games/{id}/question, POST /games/{id}/answer
- tasowanie opcji z zapisem permutacji, idempotentna odpowiedź
- sesja anonimowa na tokenie w ciasteczku
- frontend: wybór kategorii, ekran pytania, ekran wyniku, renderowanie markdownu
  z kolorowaniem kodu
- typy API we frontendzie generowane z OpenAPI

Poza zakresem: konta, punkty, limit czasu, koła ratunkowe.

Pracuj jako mentor zgodnie z CLAUDE.md. Backend: zaproponuj podział na moduły i
interfejs reguł gry, ja implementuję, ty recenzujesz. Zaprojektuj interfejs reguł
tak, żeby LadderRules z etapu 4 nie wymagało zmian w silniku, i pokaż mi, gdzie
jest to ryzyko. Frontend: prowadź mnie zadanie po zadaniu. Wyjaśnij stan
komponentu, obsługę formularza i zapytań modyfikujących oraz to, które części
ekranu gry muszą być Client Components i dlaczego.

Kryteria ukończenia:
- cała sesja nauki działa na wdrożonej wersji
- w odpowiedzi GET /question nie ma żadnej informacji o poprawnej opcji (test)
- druga odpowiedź na to samo pytanie nie zmienia wyniku (test)
- pytania draft nie pojawiają się w grze (test)
- co najmniej 30 zatwierdzonych pytań w jednej kategorii
```

---

## Etap 3 — Konta, historia, statystyki

```
Zaczynamy etap 3 z SPEC.md: logowanie i dane użytkownika.

Cel: użytkownik loguje się przez Google lub GitHub, wybiera publiczny nick,
widzi historię swoich gier i skuteczność per kategoria.

Zakres:
- modele: users, oauth_accounts
- OAuth w FastAPI (Authlib), sesja w ciasteczku wg SPEC.md, sekcja 7
- wybór i zmiana display_name z walidacją unikalności
- przypisanie trwającej sesji anonimowej do konta po zalogowaniu
- endpointy: /auth/*, /me, /me/stats
- zastąpienie hasła SQLAdmin kontrolą is_admin
- frontend: logowanie, stan zalogowania w układzie strony, profil, statystyki

Poza zakresem: ranking, punkty, usuwanie konta (etap 6).

Pracuj jako mentor zgodnie z CLAUDE.md. Zanim zacznę, omów ze mną przepływ OAuth
w naszym układzie (Next.js jako proxy, sesja w FastAPI) i wskaż typowe błędy:
state, łączenie kont po e-mailu, atrybuty ciasteczka, sprawdzanie Origin.
Na frontendzie wyjaśnij, jak Server Component poznaje zalogowanego użytkownika
i jak chronić strony wymagające logowania.

Kryteria ukończenia:
- logowanie oboma dostawcami działa na wdrożonej wersji
- e-mail nie pojawia się w żadnej publicznej odpowiedzi API (test)
- endpointy /me/* zwracają 401 bez sesji (test)
- konta nie łączą się po niezweryfikowanym e-mailu (test)
```

---

## Etap 4 — Drabinka i ranking

```
Zaczynamy etap 4 z SPEC.md: tryb rankingowy.

Cel: zalogowany użytkownik gra drabinkę 12 pytań z limitem czasu i kołami
ratunkowymi, zdobywa wynik sezonowy i punkty trwałe, widzi tabelę wyników.

Zakres:
- LadderRules wg SPEC.md, sekcja 4: rosnąca trudność, progi, rezygnacja,
  punktacja, unikanie niedawno widzianych pytań
- limit czasu liczony na serwerze z tolerancją, przekroczenie jako błąd
- koła: 50/50 i zamiana pytania, endpoint /lifeline, /resign
- jedna aktywna drabinka na użytkownika
- naliczanie users.permanent_points
- GET /leaderboard: sezon i all-time, filtr kategorii, stronicowanie, indeks
- frontend: ekran drabinki z licznikiem czasu, koła, ekran końca gry, ranking

Poza zakresem: odblokowania, powtórki.

Pracuj jako mentor zgodnie z CLAUDE.md. Przed implementacją przejdźmy razem
listę sposobów oszukiwania (devtools, ponowne pobranie pytania, równoległe
żądania, odświeżenie strony w trakcie, wiele kart) i ustalmy, jak silnik się
przed każdym broni. Omów zapytanie rankingowe i indeks. Na frontendzie wyjaśnij,
jak zrobić licznik zsynchronizowany z czasem serwera, a nie z zegarem przeglądarki.

Kryteria ukończenia:
- pełna drabinka działa na wdrożonej wersji
- odpowiedź po czasie jest liczona jako błędna, także przy zmanipulowanym kliencie (test)
- równoległe odpowiedzi na to samo pytanie nie dają podwójnych punktów (test)
- koła da się użyć tylko raz (test)
- tryb nauki nadal nie daje punktów (test)
- co najmniej 60 zatwierdzonych pytań na każdą otwartą kategorię
```

---

## Etap 5 — Powtórki, zgłoszenia, panel admina, odblokowania

```
Zaczynamy etap 5 z SPEC.md: pogłębiona nauka i zarządzanie treścią.

Cel: błędne pytania wracają w powtórkach, użytkownicy zgłaszają błędy, admin
zarządza bankiem we własnym panelu, punkty trwałe odblokowują treść.

Zakres:
- user_question_state z systemem Leitnera, GET /me/reviews, sesja powtórek
  w trybie nauki
- question_reports: zgłaszanie i obsługa
- panel admina w Next.js: lista z filtrami, edycja, zatwierdzanie, wycofywanie,
  zgłoszenia
- entitlements: nadawanie za punkty trwałe, kontrola dostępu przy POST /games,
  oznaczenie zablokowanych treści w katalogu

Poza zakresem: płatności.

Pracuj jako mentor zgodnie z CLAUDE.md. Zaproponuj progi odblokowań do mojej
decyzji i dopisz ustalenia do SPEC.md. Na frontendzie panel admina to dobre
miejsce na naukę tabel, formularzy z walidacją i optymistycznych aktualizacji:
wyjaśnij te pojęcia przy odpowiednich zadaniach.

Kryteria ukończenia:
- błędnie odpowiedziane pytanie pojawia się w powtórkach w oczekiwanym terminie (test)
- użytkownik bez uprawnienia nie rozpocznie gry w zablokowanej treści (test)
- endpointy /admin/* zwracają 403 dla zwykłego użytkownika (test)
- wycofane pytanie znika z nowych gier, a historia gier pozostaje spójna
```

---

## Etap 6 — Przygotowanie do publicznego startu

```
Zaczynamy etap 6 z SPEC.md: produkt gotowy na publiczny ruch.

Zakres:
- rate limiting wg SPEC.md, sekcja 7
- DELETE /me z anonimizacją, polityka prywatności, regulamin
- logowanie błędów i podstawowe metryki, alerty
- kopie zapasowe bazy i próba odtworzenia
- strona startowa pod ruch z filmików: pytanie dnia do rozwiązania bez logowania,
  metadane do udostępniania
- przegląd bezpieczeństwa całej aplikacji

Pracuj jako mentor zgodnie z CLAUDE.md. Zacznij od przeglądu bezpieczeństwa
i listy braków względem SPEC.md, uporządkowanej według ryzyka. Powiedz wprost,
czego nie jesteś w stanie ocenić (np. kwestie prawne) i co powinien sprawdzić
człowiek.

Kryteria ukończenia:
- usunięte konto znika z rankingu i nie da się go powiązać z e-mailem
- przekroczenie limitu żądań zwraca 429
- odtworzenie bazy z kopii zostało przećwiczone
- lista otwartych decyzji w SPEC.md jest aktualna
```

---

## Prompt przeglądu na koniec etapu

```
Zrób przegląd zmian z tego etapu względem SPEC.md i niezmienników z CLAUDE.md.
Podaj uwagi jako listę z priorytetem: blokujące, warte poprawy, kosmetyka.
Dla każdej uwagi wskaż plik i miejsce oraz kierunek poprawki, bez przepisywania
kodu. Na końcu wypisz kryteria ukończenia etapu ze stanem: spełnione, niespełnione,
niesprawdzone, i powiedz, jak sprawdziłeś każde z nich.
```
