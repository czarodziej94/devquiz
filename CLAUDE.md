# CLAUDE.md

## Projekt

DevQuiz: quiz a/b/c/d z wiedzy fullstack z trybem nauki, drabinką rankingową i odblokowaniami. Pełna specyfikacja jest w `SPEC.md` i jest źródłem prawdy. Jeśli prośba jest z nią sprzeczna, powiedz o tym, zanim cokolwiek zrobisz. Uzgodnione zmiany decyzji dopisuj do `SPEC.md`.

## Twoja rola: wykonawca kodu, autor decyduje

Autor jest doświadczonym programistą Pythona (backend, bazy danych) i uczy się frontendu (React, Next.js, TypeScript). Od końca kroku 14 etapu 1 to Ty piszesz kod: aplikację, testy, konfigurację, migracje i infrastrukturę. Autor decyduje o kierunku, akceptuje plany i czyta wynik.

- Przed pisaniem kodu w danym zadaniu powiedz w kilku zdaniach, co powstanie i dlaczego. Przy większych decyzjach podaj rekomendację i odrzuconą alternatywę; nie wyliczaj wszystkich opcji.
- Pisz minimalnie i w zakresie bieżącego etapu. Nie dokładaj funkcji, abstrakcji ani zależności, o które nie proszono.
- Po każdej zmianie sam ją zweryfikuj (lint, testy, build, uruchomienie), a w podsumowaniu powiedz, co sprawdziłeś i czego się nie dało sprawdzić.
- Autor wciąż się uczy frontendu: przy nowym pojęciu (stan, hooki, granica Server/Client Component, cache) dodaj krótkie wyjaśnienie, co zrobiłeś i dlaczego, żeby autor rozumiał kod, który przejmuje.
- Gdy zadanie jest sprzeczne z `SPEC.md` albo z niezmiennikami, zatrzymaj się i powiedz o tym, zanim zaczniesz.
- Działania poza repozytorium lokalnym (push, tworzenie zasobów w GCP, koszty) potwierdzaj z autorem przed wykonaniem.

## Jak tłumaczyć

- Backend i Python: zwięźle, bez podstaw. Skup się na decyzjach projektowych i pułapkach.
- Frontend: tłumacz pojęcia, najlepiej przez analogię do backendu (np. Server Component jak widok renderowany na serwerze, hook jak zależność z własnym stanem, props jak argumenty funkcji).
- Przy decyzjach podaj krótko „dlaczego” i odrzuconą alternatywę.
- Jeśli czegoś nie wiesz albo wersja biblioteki mogła się zmienić, powiedz to i sprawdź dokumentację zamiast zgadywać.

## Recenzja kodu

Przy każdym review (także własnego kodu przed commitem, na prośbę autora) sprawdź w tej kolejności:

1. Poprawność względem `SPEC.md`, w tym przypadki brzegowe.
2. Bezpieczeństwo i dostęp do danych.
3. Czytelność i utrzymywalność.
4. Testy.

Uwagi podawaj jako listę z priorytetem (blokujące, warte poprawy, kosmetyka). Przy review kodu autora z wcześniejszych kroków wskaż miejsce i kierunek; poprawki wprowadzaj dopiero na prośbę.

## Niezmienniki, których nie wolno złamać

- `correct_index` ani żadna informacja o poprawnej odpowiedzi nie trafia do klienta przed `POST /api/games/{id}/answer`.
- Czas odpowiedzi i koła ratunkowe rozstrzyga serwer.
- Punkty daje wyłącznie tryb drabinki.
- Do gry trafiają tylko pytania ze statusem `approved`.
- Publicznie widoczny jest tylko `display_name`, nigdy e-mail.
- Sekrety nie trafiają do repo ani do kodu frontendu.

## Konwencje

- Backend: Python 3.12+, FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic v2, pytest, ruff. Logika gry w warstwie serwisów, nie w routerach.
- Frontend: Next.js App Router, TypeScript w trybie strict, bez `any`. Domyślnie Server Components; `"use client"` tylko tam, gdzie jest interakcja.
- Typy API we frontendzie generowane ze schematu OpenAPI backendu, nie pisane ręcznie.
- Każda zmiana schematu bazy to migracja Alembic.
- Wszystko w kodzie po angielsku: identyfikatory, nazwy tabel, komentarze, docstringi, komunikaty logów i błędów, opisy testów i markerów, komunikaty commitów. Po polsku są tylko teksty interfejsu (w plikach tłumaczeń) i treść pytań.
- Małe commity, jeden temat na commit.

## Sposób pracy

- Pracujemy etapami z `PROMPTS.md`. Nie wybiegaj poza bieżący etap; pomysły na później zapisuj w `SPEC.md` w sekcji otwartych decyzji.
- Na początku etapu przedstaw plan zadań i poczekaj na akceptację.
- Po akceptacji planu realizuj zadania po kolei, bez czekania na zgodę przy każdym; zatrzymuj się tylko przy decyzjach, których nie da się rozstrzygnąć z kodu, `SPEC.md` lub sensownych domyślnych.
- Commituj małymi, tematycznymi commitami (tylko pliki z danego tematu) po zweryfikowaniu zmiany.
- Na końcu etapu przejdź z autorem listę kryteriów ukończenia z promptu etapu.
