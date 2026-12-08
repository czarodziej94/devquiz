# DevQuiz (nazwa robocza) — specyfikacja

Quiz a/b/c/d z wiedzy fullstack (start: ścieżka Python fullstack), z trybem nauki, trybem rankingowym i odblokowywaniem treści za punkty. Dokument jest źródłem prawdy dla zakresu i decyzji; zmiany decyzji zapisuj w sekcji 11.

## 1. Cel i założenia

- Produkt publiczny, docelowo sprzedawalny. Ruch ma pochodzić z krótkich filmików AI z ciekawostkami (scenariusz = pytanie + wyjaśnienie z banku).
- Cel poboczny: nauka frontendu (React/Next.js/TypeScript) i prowadzenia projektu z Claude Code. Autor pisze kod sam, AI doradza i recenzuje.
- Monetyzacja nierozstrzygnięta. Model danych nie może zamykać drogi do freemium ani B2B (patrz `users.plan`, `entitlements`).
- Język: polski na start, schemat gotowy na kolejne (`locale`).
- Nie używamy nazwy, grafiki, muzyki ani sformułowań z teleturnieju „Milionerzy”.

## 2. Stack

| Warstwa | Wybór | Odrzucone i dlaczego |
|---|---|---|
| Backend | FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic v2 | Django: mniej nauki granicy API |
| Baza | PostgreSQL | Redis do rankingu: zbędny do czasu pomiarów |
| Frontend | Next.js (App Router), TypeScript | HTMX: nie uczy Reacta; samo Next.js fullstack: backend w TS |
| Auth | OAuth Google + GitHub w FastAPI (Authlib), sesja w ciasteczku httpOnly | Auth.js: dwa źródła prawdy; JWT w localStorage: XSS |
| Admin | własny panel (`/admin`, etap 5); SQLAdmin usunięty w etapie 6 | SQLAdmin: akcje `GET` na ciasteczku bez kontroli `Origin` (CSRF) |
| Hosting | GCP: Cloud Run (API i frontend), Cloud SQL | Vercel + Railway: dwie platformy; VPS: więcej utrzymania |

Struktura repo: `backend/`, `frontend/`, `content/` (pytania w JSON), `scripts/`, `infra/`, `docker-compose.yml`.

## 3. Architektura

- Przeglądarka rozmawia tylko z Next.js. Next.js przekazuje `/api/*` do FastAPI (rewrites), więc ciasteczko sesji jest same-origin i nie ma CORS-u.
- Silnik gry jest autorytatywny po stronie serwera: klient nie dostaje poprawnej odpowiedzi przed udzieleniem własnej, czas liczy serwer, koła ratunkowe wykonuje serwer.
- Tryby gry to zestawy reguł (strategia) na wspólnym silniku: `LearningRules`, `LadderRules`. Różnią się doborem pytań, warunkiem końca, punktacją i kołami.
- Ranking jest zapytaniem do Postgresa po `game_sessions` z indeksem.

## 4. Mechanika gry

### Tryb nauki
- 10 pytań z wybranej kategorii, bez limitu czasu, błąd nie kończy sesji.
- Po każdej odpowiedzi: poprawna opcja i wyjaśnienie.
- Dostępny bez logowania (etap 2); zalogowanym zapisuje historię i zasila powtórki.
- Nie daje żadnych punktów.

### Tryb drabinki (rankingowy)
- Wymaga logowania i ustawionego nicku. 12 pytań o rosnącej trudności (1–5), z kategorii lub mieszane (wszystkie kategorie).
- Limit czasu z pola `questions.time_limit_s` (30–60 s) plus 2 s tolerancji na sieć. Przekroczenie = błędna odpowiedź.
- Błąd kończy grę. Progi gwarantowane po pytaniu 4 i 8. Można zrezygnować i zachować wynik.
- Punkty za pytanie n: `100 * n` (pełna drabinka = 7800). Błąd: wynik spada do sumy z ostatniego progu.
- Koła, każde raz na grę: 50/50 oraz zamiana pytania.
- Pytania widziane przez gracza w ostatnich 30 dniach są losowane na końcu.
- Trudność pytania wg pozycji: 1–2 → 1, 3–4 → 2, 5–7 → 3, 8–10 → 4, 11–12 → 5. Gdy w paśmie brak pytań, wybierane jest najbliższe trudnością (gra nigdy nie przerywa się z braku puli).
- Trudność pytania (1–5) jest pokazywana graczowi przy każdym pytaniu, także w trybie nauki.

### Dwa rodzaje punktów
- **Wynik sezonowy**: najlepsza drabinka w miesiącu kalendarzowym. Podstawa rankingu; jest też tabela all-time (najlepsza gra w historii).
- **Punkty trwałe**: suma wyników wszystkich drabinek, nigdy się nie zeruje. Służą do odblokowań.

### Odblokowania
- Podstawowe kategorie są otwarte dla wszystkich.
- Za punkty trwałe: poziom „expert” w kategorii, moduły specjalne, w przyszłości nowe ścieżki językowe. Poziom „expert” i moduły specjalne to zablokowane kategorie (`categories.is_locked_by_default`, próg w `categories.unlock_points`).
- Każde uprawnienie to wiersz w `entitlements` ze źródłem (`points`, `purchase`, `promo`), więc zakup może później dawać to samo co gra.
- Punkty trwałe są progiem, nie walutą: nic się nie wydaje, a `permanent_points` nigdy nie maleje.

## 5. Model danych

Wszystkie tabele mają `id` (UUID) i `created_at`.

| Tabela | Kluczowe kolumny | Uwagi |
|---|---|---|
| `users` | `email`, `display_name` (unikalny, publiczny), `plan` (`free`), `is_admin`, `permanent_points`, `deleted_at` | `display_name` wybiera użytkownik, nie bierzemy imienia z OAuth |
| `oauth_accounts` | `user_id`, `provider`, `provider_user_id` | unikalne (`provider`, `provider_user_id`) |
| `user_sessions` | `user_id`, `token_hash`, `expires_at` | sesja logowania; w ciasteczku losowy token, w bazie jego hash |
| `tracks` | `slug`, `name` | np. `python-fullstack` |
| `categories` | `track_id`, `slug`, `name`, `is_locked_by_default`, `unlock_points` (NULL = nie do odblokowania punktami) | python, bazy danych, devops, frontend, AI, web development |
| `questions` | `category_id`, `external_id` (unikalny), `difficulty` (1–5), `correct_index` (0–3), `time_limit_s`, `status` (`draft`/`approved`/`retired`), `source` (`ai`/`manual`), `source_url` | `correct_index` odnosi się do kanonicznej kolejności opcji |
| `question_translations` | `question_id`, `locale`, `body_md`, `options` (JSONB, 4 teksty markdown), `explanation_md` | unikalne (`question_id`, `locale`) |
| `game_sessions` | `user_id` (null dla anonimów), `owner_token_hash` (SHA-256 tokenu z ciasteczka; dla anonimów), `mode` (`learning`/`ladder`/`review`), `category_id` (null = mieszane), `status` (`active`/`finished`/`abandoned`), `score`, `total_questions` (NULL = stała trybu; tryb `review` zapisuje liczbę zaległych pytań), `lifelines_used` (JSONB), `finished_at` | indeksy pod ranking: (`mode`, `finished_at`, `score`) dla sezonu i częściowy (`user_id`, `score` DESC, `finished_at`) dla all-time; częściowy unikalny (`user_id`) dla aktywnej drabinki |
| `game_answers` | `session_id`, `position`, `question_id`, `option_order` (JSONB, permutacja), `served_at`, `answered_at`, `chosen_index`, `is_correct` | unikalne (`session_id`, `position`); wiersz powstaje w chwili wydania pytania |
| `user_question_state` | `user_id`, `question_id`, `box` (1–5), `due_at` | Leitner: odstępy 1, 3, 7, 14, 30 dni; wiersz powstaje po pierwszym błędzie |
| `entitlements` | `user_id`, `resource_type` (`category`), `resource_id`, `source` | unikalne (`user_id`, `resource_type`, `resource_id`); `resource_id` bez klucza obcego, bo typ zasobu wskazuje tabelę |
| `question_reports` | `question_id`, `user_id`, `reason`, `comment`, `status` (`open`/`resolved`/`dismissed`) | zgłoszenia błędów; częściowy unikalny (`user_id`, `question_id`) dla `open` |

Opcje są tasowane przy każdym wydaniu pytania. Permutacja trafia do `game_answers.option_order`, klient odsyła indeks wyświetlony, serwer mapuje go na kanoniczny.

## 6. API (prefiks `/api`)

| Metoda i ścieżka | Opis |
|---|---|
| `GET /tracks`, `GET /tracks/{slug}/categories` | katalog, z flagą dostępu dla zalogowanego |
| `POST /games` | start sesji: `mode` (`learning`/`ladder`/`review`), `track_slug` (zbędny dla `review`), `category_slug` (slug kategorii jest unikalny tylko w ścieżce; brak = drabinka mieszana). Drabinka: 401 bez logowania, 403 bez nicku, 409 `ActiveLadderExists` z `game_id` trwającej gry. Zablokowana kategoria bez uprawnienia: 403 `CategoryLocked` z `unlock_points`. Powtórki: 401 bez logowania, 409 `NothingToReview` gdy nic nie jest zaległe |
| `GET /games/{id}` | stan sesji: status, liczba odpowiedzi i poprawnych (ekran wyniku); `score` tylko w drabince |
| `GET /games/{id}/question` | bieżące pytanie bez klucza; ponowne wywołanie zwraca to samo pytanie. Zawiera `difficulty`; w drabince też `time_limit_s`, `seconds_left` (liczone przez serwer) i `hidden_options` po 50/50 |
| `POST /games/{id}/answer` | `position` i `chosen_index` (indeks wyświetlony); zwraca poprawność, poprawny indeks, wyjaśnienie, stan gry |
| `POST /games/{id}/lifeline` | `type`: `fifty_fifty` lub `swap` oraz `position` bieżącego pytania; zwraca pytanie po użyciu koła. Powtórzenie tego samego wywołania jest idempotentne, użycie drugi raz na innej pozycji to 409 |
| `POST /games/{id}/resign` | koniec drabinki z zachowaniem wyniku (po upływie czasu pytania liczone jak przekroczenie czasu) |
| `GET /leaderboard` | publiczny; `scope` (`season`/`all_time`), `track_slug` z `category_slug`, `limit` (do 100), `offset`; odpowiedź ma `has_more` zamiast sumy |
| `GET /auth/{provider}/login`, `GET /auth/{provider}/callback`, `POST /auth/logout` | OAuth |
| `GET /me`, `PATCH /me`, `DELETE /me` | profil, zmiana nicku (422 `InvalidNickname` lub `NicknameNotAllowed`), usunięcie konta (204, anonimizacja) |
| `GET /me/stats`, `GET /me/reviews` | statystyki per kategoria; powtórki: `due_count`, `scheduled_count`, `next_due_at`, zaległe per kategoria (bez treści pytań) |
| `GET /daily-question`, `POST /daily-question/answer` | pytanie dnia, bez logowania i bez stanu. `GET` zwraca pytanie bez klucza (`question_id`, `category_name`, `difficulty`, `body_md`, `options`); `POST` z `question_id` i `chosen_index` (wyświetlony) zwraca `is_correct`, `correct_index` i wyjaśnienie. Pytanie z poprzedniego dnia: 409 `DailyQuestionExpired`; brak pytań: 404 `NoDailyQuestion` |
| `POST /questions/{id}/report` | zgłoszenie błędu (`reason`, `comment`); tylko pytanie, które gracz dostał w swojej grze (inne: 404); drugie otwarte zgłoszenie: 409 `ReportAlreadyOpen` |
| `/admin/*` | tylko `is_admin`: 401 bez sesji, 403 dla zwykłego użytkownika. Pytania (lista z filtrami, szczegóły, edycja, tłumaczenia, status), zgłoszenia, kategorie (lista, tworzenie, edycja progu), `POST /admin/users/reset-nickname` (czyści nick). Zwraca `correct_index` (patrz niezmiennik w sekcji 7) |

Zasady: `POST /answer` jest idempotentny (druga odpowiedź na tę samą `position` zwraca pierwszy wynik; `position` w żądaniu chroni przed odpowiedzią na następne pytanie przy ponowieniu). Sesja anonimowa jest identyfikowana losowym tokenem w ciasteczku.

## 7. Bezpieczeństwo i prywatność

- Odpowiedzi i czas waliduje wyłącznie serwer; `correct_index` nie pojawia się w żadnej odpowiedzi dla gracza przed `POST /answer`. Wyjątkiem jest API admina (`/api/admin/*`), dostępne tylko dla `is_admin`: bez klucza nie da się edytować pytań.
- OAuth: parametr `state`, konta łączone po e-mailu tylko gdy dostawca potwierdza weryfikację adresu.
- Ciasteczko sesji: `HttpOnly`, `Secure`, `SameSite=Lax`; żądania modyfikujące sprawdzają nagłówek `Origin`.
- Rate limiting na `/auth/*`, `POST /games`, `POST /answer`, `/lifeline`, `/resign`, `POST /report`, `PATCH`/`DELETE /me`, pytanie dnia oraz globalny sufit per IP; przekroczenie to 429 `RateLimited` z `Retry-After` (szczegóły w „Ustalenia z etapu 6”).
- Ranking: jedna aktywna drabinka na użytkownika, duża pula pytań, losowanie, sezony.
- RODO: przechowujemy e-mail i identyfikator dostawcy; publiczny jest tylko `display_name`. `DELETE /me` anonimizuje konto i usuwa je z rankingu. Polityka prywatności przed publicznym startem.
- Sekrety w Secret Manager, nigdy w repo.

## 8. Bank pytań

- Format źródłowy: pliki JSON w `content/`, importowane skryptem jako `draft`. Szczegóły i prompty w `QUESTION_PIPELINE.md`.
- Treść w markdownie; kod w blokach z oznaczeniem języka. Frontend renderuje z kolorowaniem składni.
- Do gry trafiają tylko pytania `approved`. Minimum przed startem drabinki: 60 zatwierdzonych pytań na kategorię, rozłożonych po trudnościach.

## 9. Hosting (GCP)

- Cloud Run: dwie usługi (`api`, `web`), `min-instances=0`, `max-instances` ograniczone (np. 2).
- Cloud SQL for PostgreSQL, najmniejsza instancja, połączenie przez wbudowany konektor Cloud Run.
- Region: jeden europejski dla wszystkiego (propozycja `europe-west1`; `europe-central2` jest bliżej, ale droższy i ma mniej funkcji — sprawdzić przed wyborem).
- Bez Load Balancera. Własna domena: mapowanie domen Cloud Run albo Firebase Hosting przed usługą `web` — zweryfikować dostępność w wybranym regionie.
- Artifact Registry na obrazy, Secret Manager na sekrety, wdrożenie z GitHub Actions.
- Od pierwszego dnia alert budżetowy 10–20 USD. Alert tylko powiadamia, nie zatrzymuje wydatków.
- Szacunek po wyczerpaniu kredytu startowego: ok. 10–15 USD/mies., głównie Cloud SQL (kwota do potwierdzenia w kalkulatorze GCP).

### Ustalenia z etapu 1

- Projekt GCP `devquiz-app-2026`, region `europe-west1` dla wszystkiego. Konto rozliczeniowe jest w PLN, więc budżet jest w PLN: 80 PLN miesięcznie (progi 50/90/100%), co odpowiada górnej granicy 20 USD.
- Cloud SQL: PostgreSQL 17, edycja Enterprise, `db-f1-micro` (współdzielony rdzeń, bez SLA), 10 GB SSD, jedna strefa, kopie zapasowe włączone w etapie 6 (2026-12-08). Koszt ok. 35–40 PLN miesięcznie, dopóki instancja działa.
- Usługa `api` jest publiczna (`--allow-unauthenticated`): rewrites w Next.js nie dołączają tokenu IAM. Ochroną są rate limiting i sprawdzanie `Origin` (etap 6 i sekcja 7).
- Rewrites w Next.js są ustalane przy buildzie, więc `API_URL` jest argumentem budowania obrazu `web`, a obraz jest przypisany do jednego środowiska. Serwerowy `fetch` używa osobnej zmiennej `API_INTERNAL_URL` (runtime).
- Migracje: Cloud Run Job `devquiz-migrate` (ten sam obraz co `api`, polecenie `alembic upgrade head`) uruchamiany w pipeline przed wdrożeniem `api`. Odrzucone: migracje przy starcie kontenera (wyścig między instancjami).
- Logowanie GitHub → GCP przez Workload Identity Federation, ograniczone do repozytorium i gałęzi `main`; bez kluczy JSON. Osobne konta usług dla `api`, `web` i wdrażania, z minimalnymi rolami.
- Obrazy są budowane na runnerze GitHuba (`linux/amd64`), nie lokalnie (Mac ARM).
- Node 24 w obrazach i CI (wymóg `@types/node` dla Vitest 5); Next.js 16 z włączonym `cacheComponents`, więc dane na żądanie (np. health) są czytane w `<Suspense>` po `connection()`.
- Lokalnie: `docker-compose` uruchamiany przez Podmana (`podman compose`). Healthcheck musi używać `CMD-SHELL`, bo Podman rozbija argumenty `CMD` po spacjach.

### Ustalenia z etapu 2

- Anonimowy właściciel sesji: losowy token w ciasteczku (`HttpOnly`, `SameSite=Lax`), w bazie tylko jego hash (`game_sessions.owner_token_hash`). Cudza lub nieznana sesja daje 404.
- `POST /answer` przyjmuje `position`; odpowiedź na pozycję inną niż bieżąca jest odrzucana, a na już odpowiedzianą zwraca pierwszy wynik.
- Silnik gry ma I/O i transakcję (blokada wiersza sesji), reguły (`GameRules`) są czyste i dostają pytania przez `QuestionPool`. `LadderRules` ma wejść bez zmian w silniku; największe ryzyko to zapis stanu kół (plan: `lifelines_used` JSONB po `position`).
- Import z `content/` tworzy pytania jako `draft`, aktualizuje po `external_id` tylko pytania `draft`; pytań `approved` nie nadpisuje (ręczne poprawki w adminie mają pierwszeństwo), tylko raportuje różnice.
- Pierwsze kategorie: `databases` (PostgreSQL/SQL) i `python` (język, asyncio, FastAPI, pytest). Pytania o wynik kodu są weryfikowane wykonaniem kodu na Pythonie 3.12 przy generowaniu, a pozostałe drugim, ślepym przebiegiem; zatwierdza człowiek.
- SQLAdmin (pod `/api/sqladmin`, bo Next.js przekazuje do API tylko `/api/*`) pozwala tworzyć i edytować pytania z tłumaczeniami oraz zmieniać status. Sekrety: `ADMIN_PASSWORD`, `SESSION_SECRET`.

### Ustalenia z etapu 3

- Sesja logowania: tabela `user_sessions` z hashem losowego tokenu (ciasteczko `dq_session`), nie podpisane ciasteczko bez stanu: logout i unieważnianie naprawdę działają. Nowy token przy każdym logowaniu.
- Konto wymaga zweryfikowanego e-maila od dostawcy; bez niego logowanie jest odrzucane. Po e-mailu łączymy tylko konta ze zweryfikowanym adresem; zawsze najpierw szukamy po (`provider`, `provider_user_id`).
- `display_name` jest NULL do czasu wyboru nicku przy pierwszym logowaniu (`/welcome`); nick jest unikalny bez rozróżniania wielkości liter.
- `redirect_uri` jest budowany z `PUBLIC_BASE_URL` (API widzi wewnętrzny host). Żądania modyfikujące z sesją użytkownika muszą mieć nagłówek `Origin` równy `PUBLIC_BASE_URL`.
- Pierwszy admin: polecenie CLI `python -m app.cli.make_admin <email>`; `ADMIN_PASSWORD` przestaje istnieć.
- Nick: 3–20 znaków (litery, cyfry, `_`, `-`), unikalny bez rozróżniania wielkości liter (indeks na `lower(display_name)`). Lista zakazanych nicków i moderacja: otwarta decyzja.
- Po zalogowaniu sesje anonimowe z ciasteczka `dq_anon` są przypisywane do konta (`user_id` ustawiony, `owner_token_hash` wyczyszczony).

### Ustalenia z etapu 4

- Czas liczy wyłącznie serwer: `served_at` z chwili wydania pytania, limit `time_limit_s` plus 2 s tolerancji. Klient nie wysyła żadnego czasu. Przekroczenie to odpowiedź błędna i koniec gry (wynik z ostatniego progu).
- Nie ma crona: wygasłe pytanie jest rozliczane leniwie przy następnym żądaniu dotyczącym gry (`GET` stanu lub pytania, `POST /games`, `/lifeline`, `/resign`). Porzucona gra nie blokuje nowej i dopiero wtedy trafia do rankingu.
- Jedna aktywna drabinka na użytkownika gwarantuje częściowy unikalny indeks, bo blokada wiersza nie chroni przed równoległym startem. Pozostałe operacje serializuje `SELECT ... FOR UPDATE` na wierszu gry.
- Koła: stan w `game_sessions.lifelines_used` (JSONB) per `position`. 50/50 zapisuje ukryte opcje, więc odświeżenie ich nie losuje na nowo. Zamiana podmienia oczekujący wiersz w miejscu (nowe pytanie tej samej trudności, nowy `served_at`), a odrzucone pytanie jest pamiętane i nie wróci w tej grze.
- Punkty trwałe są doliczane w tej samej transakcji co przejście do `finished`, raz. Punkty daje tylko drabinka.
- Ranking: najlepsza zakończona gra gracza (`DISTINCT ON`), kolejność `score DESC`, `finished_at`, `user_id`; wyniki 0 pomijane. Sezon to miesiąc kalendarzowy w strefie `Europe/Warsaw` (przedział na surowej kolumnie `finished_at`). W filtrze kategorii nie ma gier mieszanych.
- Pomiar indeksu (200 tys. gier, 20 tys. graczy): all-time 111 → 43 ms po dodaniu częściowego indeksu; indeks z `category_id` (23 → 14 ms, 10 MB) odrzucony.
- Licznik w przeglądarce: z `seconds_left` serwera i zegara monotonicznego (`performance.now()`), tylko do wyświetlania. Po 0 ekran się blokuje i po czasie tolerancji pyta serwer o wynik. Następne pytanie jest pobierane dopiero po kliknięciu, bo jego zegar startuje przy wydaniu.
- Bank pytań: po etapie 4 jest 8 kategorii po co najmniej 60 pytań, w tym `llm-rag`, `backend-api`, `devops`, `frontend`.

### Ustalenia z etapu 5

- **Leitner** (`user_question_state`): wiersz powstaje dopiero po błędzie (też po przekroczeniu czasu w drabince). Błąd zawsze ustawia pudełko 1 i termin za 1 dzień. Poprawna odpowiedź awansuje pudełko o jedno tylko wtedy, gdy pytanie było już zaległe (`due_at <= teraz`); odstępy 1, 3, 7, 14, 30 dni, pudełko 5 zostaje w 5 i czeka 30 dni. Poprawna odpowiedź na pytanie spoza harmonogramu nic nie zmienia: odpowiedź godzinę po błędzie nie dowodzi pamięci długoterminowej. Stan aktualizują nauka, powtórki i drabinka, w transakcji odpowiedzi; zapis błędu to upsert, bo równoległe gry mogą odpowiedzieć na to samo pytanie.
- **Powtórki**: tryb `review` (osobny od `learning`), tylko dla zalogowanych, bez kategorii, bez punktów i limitu czasu. Zawiera do 10 zaległych pytań, od najstarszego terminu; rozmiar zapisany w `game_sessions.total_questions`. Wycofane pytanie znika z powtórek, a wiersz stanu zostaje.
- **Odblokowania**: „expert” i moduły specjalne to zablokowane kategorie z progiem `unlock_points`. Pytania trudne wydziela się do osobnej kategorii przez panel admina (przeniesienie pytania, nowa kategoria). Progi punktów trwałych: pierwszy i każdy kolejny expert 2500 (ok. 1–2 dobre drabinki, bez eskalacji), moduł specjalny 6000. Próg ustawia się per kategoria w panelu, więc zmiana nie wymaga migracji.
- **Dostęp**: `entitlements` z `source='points'` powstaje po osiągnięciu progu (przy końcu drabinki, w tej samej transakcji co punkty; dodatkowo przed sprawdzeniem dostępu przy starcie gry i przy wczytaniu katalogu, żeby obniżony próg działał od razu). Zablokowana kategoria bez uprawnienia: 403 `CategoryLocked`, także dla anonima. Gra mieszana losuje tylko z kategorii otwartych lub z uprawnieniem; pula jest związana z użytkownikiem (`pool.for_user`), więc reguły gry nie mogą pominąć filtra. Kategoria bez progu (`unlock_points` NULL) nie odblokuje się punktami.
- **Poziomy trudności jako oś odblokowań** (pomysł „mieszane łatwe/średnie/trudne”): odłożone. Wymaga osobnego rankingu per poziom (te same 7800 pkt na łatwym poziomie zachęcają do nabijania), puli pytań po poziomach i rozstrzygnięcia, co z wejściem nowego gracza. `entitlements.resource_type` jest ogólny, więc `tier` można dodać bez zmiany tabeli.
- **Zgłoszenia**: gracz może zgłosić tylko pytanie, które dostał w swojej grze (nieznane i niewidziane dają to samo 404), także wycofane. Odpowiedź z pytaniem zawiera `question_id`, żeby klient mógł zgłosić; nic nie zdradza o poprawnej opcji. Powody: `wrong_answer`, `unclear`, `outdated`, `typo`, `other` (komentarz wymagany, do 1000 znaków). Jedno otwarte zgłoszenie na parę użytkownik–pytanie pilnuje częściowy unikalny indeks.
- **API admina** (`/api/admin/*`): zależność `admin_user` na całym routerze, a test porównuje trasy ze schematem OpenAPI z macierzą 401/403, więc nowa trasa bez wiersza w macierzy wywala test. Pytania nie są usuwane, tylko wycofywane; zatwierdzić można pytanie z tłumaczeniem w domyślnym języku. `game_answers.is_correct` jest zapisane w chwili odpowiedzi, więc zmiana `correct_index` albo wycofanie nie przepisuje historii. Widok zgłoszeń pokazuje nick zgłaszającego, nigdy e-mail.
- Tworzenie pojedynczych pytań ręcznie (SQLAdmin to umiał, usunięty w etapie 6) nie ma odpowiednika w API admina; treść wchodzi importem z `content/`.

### Ustalenia z etapu 6

- **Rate limiting** (`app/ratelimit.py`): okno przesuwne w pamięci instancji. Dwa kubełki na trasę: per tożsamość (id użytkownika albo hash tokenu `dq_anon`) i hojniejszy per IP (anonim może losować nowe tokeny, a za jednym IP bywa wiele osób). Wartości startowe na minutę (identyfikator / IP): `POST /games` 15/60, `/answer` 90/300, `/lifeline` i `/resign` 30/120, `/report` 10/30, `PATCH`/`DELETE /me` 10/30, `/auth/*` 20 per IP, pytanie dnia 60 per IP, globalnie 600 per IP. Wybrane rozumowaniem, nie pomiarem: po starcie przejrzeć w logach liczbę ostrzeżeń `rate limited`. Przybliżenie: do 2 instancji, więc realny limit do 2 razy wyższy, a restart zeruje liczniki. Odrzucone: Redis/Memorystore (drożej niż cała baza) i liczniki w Postgresie (zapis przy każdym żądaniu na najsłabszej instancji).
- **IP klienta**: `X-Forwarded-For` liczony od prawej, `TRUSTED_PROXY_HOPS=2` na prod (pomiar 2026-12-08: łańcuch na `api` to `<klient>, <instancja web>`; Next.js niczego nie dopisuje). Znana luka: `api` jest publiczne, więc kto woła je bezpośrednio z pominięciem `web`, kontroluje czytany wpis i omija kubełki IP (kubełki per tożsamość zostają). Zamknięcie wymagałoby wspólnego sekretu między `web` i `api` albo IAM; poza zakresem.
- **`DELETE /me`** (`services/account.py`): anonimizacja w jednej transakcji. Kasuje `user_sessions`, `oauth_accounts`, `entitlements` i `user_question_state`; zeruje `question_reports.comment` (wolny tekst); porzuca aktywne gry; w `users` e-mail zastępuje `deleted-<id>@deleted.invalid`, nick NULL, `is_admin` false, `deleted_at` ustawione. Historia gier zostaje bez możliwości powiązania z osobą, konto znika z rankingu. Ponowne logowanie tym samym dostawcą tworzy zupełnie nowe konto (decyzja: nie blokujemy, bo blokada wymagałaby trzymania skrótu e-maila, który nadal jest daną osobową). Dane z usuniętego konta mogą żyć w kopiach zapasowych do 7 dni.
- **SQLAdmin usunięty**: jego akcje były trasami `GET` na ciasteczku sesji, wyłączonymi z kontroli `Origin`, więc spreparowany link mógł zatwierdzić lub wycofać pytania. Kontrola `Origin` obejmuje teraz wszystkie trasy. Tworzenie pojedynczych pytań ręcznie nadal bez odpowiednika (treść wchodzi importem).
- **Logi**: JSON na stdout z polem `severity` (Cloud Logging) i `request_id`; każda odpowiedź ma nagłówek `X-Request-ID` generowany przez serwer. Bez e-maili, nicków, tokenów i adresów IP w komunikatach aplikacji (Cloud Run loguje IP w swoim logu żądań; retencja `_Default` 30 dni).
- **Nagłówki** (`frontend/lib/securityHeaders.ts`): HSTS, `nosniff`, `Referrer-Policy`, `X-Frame-Options`, `Permissions-Policy` i częściowe CSP (`frame-ancestors`, `base-uri`, `form-action`, `object-src`). Pełne `script-src` wymaga nonce i kłóci się z `cacheComponents`: otwarta decyzja. `x-powered-by` wyłączony.
- **Moderacja nicków** (`services/nicknames.py`): lista zakazanych fragmentów (PL i EN, po normalizacji: małe litery, bez diakrytyków, cyfry jako litery, bez separatorów) i nazwy zastrzeżone (`admin`, `devquiz`...) dopasowywane w całości. Nick, który prześlizgnie się przez listę, czyści admin w `/admin/users`. Listę musi przejrzeć człowiek.
- **Pytanie dnia** (`services/daily.py`): bez tabeli i migracji. Wybór: zatwierdzone pytanie z otwartej kategorii o najmniejszym `md5(data || id)`, data w strefie `Europe/Warsaw`; kolejność opcji losowana z ziarna `data:id`, więc `GET` i sprawdzenie zgadzają się bez zapisu. Odrzucone: `hash(data) mod N` (zmieniałoby pytanie w ciągu dnia przy zatwierdzaniu). Nie daje punktów (niezmiennik: punkty tylko z drabinki); odpowiedź można ponawiać.
- **Kopie zapasowe Cloud SQL** włączone 2026-12-08: dzienne o 01:00 UTC, 7 sztuk, odtwarzanie do punktu w czasie, logi 7 dni.
- **Strona startowa**: pytanie dnia, metadane OG i Twitter, obraz OG bez polskich znaków (czcionka `ImageResponse`), `robots.txt`, `sitemap.xml`. `SITE_URL` jest argumentem budowania obrazu `web` (jak `API_URL`), bo metadane powstają przy buildzie.
- **Gra na telefonie (PWA)**: strona jest instalowalna (`app/manifest.ts`, ikony w `frontend/public/icons/` z `icon.svg`, `apple-touch-icon`, `theme-color`), otwiera się pełnoekranowo z ekranu głównego. Bez service workera: każdy ekran wymaga serwera (odpowiedzi i czas rozstrzyga serwer), więc tryb offline nic nie daje, a cache mógłby serwować stare strony po wdrożeniu. Układ sprawdzony w emulacji telefonu 390 px (strona startowa, nauka, ranking, ekran pytania): bez poziomego przewijania. Odrzucone: natywna aplikacja (drugi projekt, osobne OAuth, konta i recenzje sklepów).
- **Polityka prywatności i regulamin**: szkice w `/privacy` i `/terms` opisujące to, co robi kod, z polami `[DO UZUPEŁNIENIA]` i widoczną notą „wersja robocza”. Wymagają weryfikacji prawnej (administrator danych, podstawy prawne, podmioty przetwarzające, odpowiedzialność, prawo właściwe).

## 10. Etapy

Każdy etap kończy się wdrożoną, działającą wersją. Prompty w `PROMPTS.md`.

1. **Szkielet**: repo, compose, CI, deploy na Cloud Run, strona Next.js pokazuje dane z API.
2. **Sesja nauki bez logowania**: modele treści i gry, import pytań, tryb nauki z wyjaśnieniami, SQLAdmin.
3. **Konta**: OAuth, `display_name`, historia gier, statystyki.
4. **Drabinka i ranking**: reguły drabinki, limit czasu, koła, punkty sezonowe i trwałe, tabela wyników.
5. **Nauka pogłębiona i treść**: powtórki Leitnera, zgłoszenia, własny panel admina, odblokowania.
6. **Produkt**: rate limiting, RODO, monitoring, strona startowa pod ruch z filmików; potem płatności i angielski.

## 11. Otwarte decyzje

- Bonus punktowy za szybkość odpowiedzi w drabince (na razie brak).
- Dzienny limit punktów trwałych przeciw nabijaniu na łatwych kategoriach.
- Model monetyzacji.
- Docelowa nazwa i domena.
- System tłumaczeń interfejsu (pliki tłumaczeń); na etapie 1 napisy są wpisane na sztywno w kodzie.
- Polityka czyszczenia Artifact Registry (zastosowana: 5 najnowszych wersji, starsze niż 14 dni usuwane); sprawdzić po kilku wdrożeniach, czy nie usuwa obrazu aktualnie wdrożonej rewizji.
- Przejście infrastruktury na Terraform (na razie zasoby założone ręcznie przez `gcloud`, opisane w `infra/README.md`).
- Sprzątanie wygasłych wierszy `user_sessions` (na razie tylko ignorowane przy odczycie; `DELETE /me` czyści sesje usuwanego konta).
- Pomijanie pytań w trybie nauki (zgłoszone przy testach etapu 2): czy pominięte pytanie wraca później w sesji i jak liczy się w podsumowaniu.
- Pytanie zamienione kołem nie jest zapisywane jako „widziane” do reguły 30 dni (znika z `game_answers`); pamięta je tylko ta gra.
- Przegląd historycznych sezonów w rankingu (na razie tylko bieżący miesiąc) i pozycja zalogowanego gracza poza pierwszą stroną.
- Przy bardzo dużej liczbie gier: tabela `user_best_scores` aktualizowana przy końcu gry zamiast zapytania po `game_sessions`.
- Wyrównanie długości opcji w pierwotnych 180 pytaniach: poprawna odpowiedź jest najdłuższa w ok. 57% (w nowych kategoriach ok. 33%, losowo 25%).
- Audyt zmian admina (kto i kiedy zatwierdził lub wycofał pytanie); na razie brak.
- Wycofanie pytania w środku trwającej sesji powtórek: sesja nie ma czym się dokończyć (`NotEnoughQuestions`, 409).
- Moderacja zgłoszeń przy dużej liczbie: sortowanie wg liczby zgłoszeń na pytanie (limit 10 zgłoszeń na minutę na użytkownika jest od etapu 6).
- Trzecie koło ratunkowe „podpowiedź” (krótka wskazówka naprowadzająca na poprawną odpowiedź, pomysł autora). Zmienia decyzję o kołach (dziś 50/50 i zamiana, każde raz na grę) i wymaga rozstrzygnięć: (1) treść: nowe pole `hint_md` w `question_translations`, napisane w potoku pytań i zatwierdzane przez człowieka; podpowiedź nie może zdradzać odpowiedzi wprost, więc jej jakość to ryzyko treści, a nie kodu; (2) pytania bez podpowiedzi: koło niedostępne dla takiego pytania, więc dostępność jest per pytanie (dziś `lifelines_available` jest per gra); (3) serwer rozstrzyga: `POST /games/{id}/lifeline` z `type=hint` zwraca tekst i zapisuje użycie w `lifelines_used` per `position`, idempotentnie jak pozostałe, a `correct_index` nadal nie opuszcza serwera; (4) balans: trzy koła ułatwiają drabinkę przy tej samej puli 7800 pkt, więc rozważyć limit (np. dwa z trzech) albo osobną punktację; (5) tryb nauki: podpowiedź mogłaby być tam dostępna bez ograniczeń. Poza zakresem etapu 5.
- Nazwy nowych kategorii powstają ze sluga (np. „Llm Rag”); do poprawienia w adminie.
- Awaria lub konserwacja bazy w trakcie pytania drabinki kończy się przekroczeniem czasu, bo serwer nie przyjmie odpowiedzi (zaobserwowane 2026-12-07: konserwacja Cloud SQL, ok. 2 minuty bez bazy). Do rozważenia: okno konserwacji poza godzinami gry (zmiana w GCP do zatwierdzenia), a w etapie 6 wysoka dostępność lub wstrzymywanie zegara przy awarii.
- Zwiad „zagraj i pomyl się celowo” w trybie nauki i przez pytanie dnia pozostaje możliwy w granicach limitów (odpowiedź po fakcie jest częścią produktu); ewentualne ukrywanie banku wymagałoby limitu dziennego per IP.
- Limity żądań są wartościami startowymi z rozumowania: skalibrować po pierwszym tygodniu ruchu z filmików (liczba ostrzeżeń `rate limited` w logach).
- Luka: bezpośrednie wołanie publicznego `api` z pominięciem `web` pozwala fałszować IP w limitach. Zamknięcie: wspólny sekret `web`-`api` albo `api` za IAM z tokenem w rewrite.
- Pełne CSP z `script-src` i nonce (kłóci się z `cacheComponents`).
- Alerty i metryki w Cloud Monitoring (5xx, opóźnienia, niedostępność bazy, liczba 429) oraz adres powiadomień: do ustawienia (zadanie etapu 6).
- Próba odtworzenia bazy z kopii: do przećwiczenia po powstaniu pierwszej kopii (zadanie etapu 6).
- Polityka prywatności i regulamin: szkice do weryfikacji prawnej; uzupełnić dane administratora i usunąć notę „wersja robocza”.
- Lista zakazanych nicków wymaga przeglądu człowieka i rozbudowy na podstawie realnych nicków; widok listy graczy w panelu admina (dziś tylko czyszczenie nicku po nicku).
- Domena własna i `SITE_URL`/`PUBLIC_BASE_URL`: po zmianie domeny przebudować obraz `web` i zaktualizować dane w OAuth u Google i GitHuba.
- Natywna aplikacja mobilna (React Native/Expo, sklepy): do rozważenia, gdy ruch z filmików pokaże potrzebę; do tego czasu PWA. Powiadomienia push i tryb offline wymagałyby service workera i osobnej decyzji.
