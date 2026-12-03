# Pipeline pytań

Pytania powstają offline: generowanie → weryfikacja drugim przebiegiem → import jako `draft` → zatwierdzenie przez człowieka. Do gry trafiają tylko `approved`.

## Format pliku (`content/<track>/<category>/<nazwa>.json`)

```json
{
  "track": "python-fullstack",
  "category": "databases",
  "locale": "pl",
  "questions": [
    {
      "external_id": "db-0001",
      "difficulty": 2,
      "time_limit_s": 30,
      "body_md": "Który poziom izolacji transakcji w PostgreSQL jest domyślny?",
      "options": ["Read Uncommitted", "Read Committed", "Repeatable Read", "Serializable"],
      "correct_index": 1,
      "explanation_md": "Domyślny jest Read Committed: każde zapytanie widzi dane zatwierdzone przed jego rozpoczęciem.",
      "source_url": "https://www.postgresql.org/docs/current/transaction-iso.html",
      "video_hook": "Dwa zapytania w jednej transakcji mogą zobaczyć różne dane. Wiesz dlaczego?"
    }
  ]
}
```

Zasady formatu:

- `external_id` jest stabilny i unikalny; import po nim aktualizuje zamiast duplikować.
- `options` ma dokładnie 4 pozycje w kolejności kanonicznej; aplikacja tasuje je sama.
- `time_limit_s`: 30 dla krótkich pytań, 45 dla średnich, 60 dla pytań z kodem lub długim opisem.
- `video_hook` to jedno zdanie otwierające filmik; nie jest importowane do gry.
- Kod wyłącznie w blokach markdown z oznaczeniem języka.

## Skala trudności

| Poziom | Znaczenie |
|---|---|
| 1 | podstawowe pojęcie, definicja |
| 2 | typowe użycie, codzienna praktyka |
| 3 | zrozumienie mechanizmu, przewidywanie wyniku kodu |
| 4 | przypadki brzegowe, kompromisy projektowe |
| 5 | wiedza ekspercka, nieoczywiste zachowania |

## Prompt generujący

```
Jesteś autorem pytań do quizu dla programistów uczących się fullstacka.

Wygeneruj {N} pytań jednokrotnego wyboru w języku polskim.
Ścieżka: {track}. Kategoria: {category}. Zakres tematyczny: {topics}.
Rozkład trudności: {difficulty_distribution} według skali poniżej.
{difficulty_scale}

Wymagania dla każdego pytania:
- sprawdza zrozumienie, a nie pamięć do nazw; od poziomu 3 chętnie przez
  krótki fragment kodu i pytanie o wynik lub błąd
- dokładnie jedna odpowiedź jest bezspornie poprawna, a trzy pozostałe są
  wiarygodne i opierają się na typowych nieporozumieniach
- odpowiedź nie zależy od wersji narzędzia; jeśli zależy, podaj wersję w treści
- opcje mają podobną długość i formę; bez „wszystkie powyższe” i „żadna z powyższych”
- wyjaśnienie w 2–4 zdaniach mówi, dlaczego poprawna opcja jest poprawna
  i dlaczego najbardziej kusząca błędna jest błędna
- source_url wskazuje oficjalną dokumentację; jeśli nie masz pewności co do
  adresu, zostaw pusty ciąg zamiast zgadywać
- terminy techniczne zostają po angielsku, reszta po polsku
- nie powtarzaj tematów z listy istniejących pytań: {existing_summaries}

Zwróć wyłącznie JSON zgodny z tym schematem, bez komentarzy:
{json_schema}
```

## Prompt weryfikujący

Uruchamiany osobno, bez dostępu do `correct_index` i wyjaśnienia, żeby model nie potwierdzał cudzej odpowiedzi.

```
Jesteś recenzentem technicznym pytań quizowych. Dostajesz pytanie i cztery
opcje bez wskazania poprawnej.

1. Rozwiąż pytanie samodzielnie i podaj indeks odpowiedzi oraz uzasadnienie.
2. Oceń, czy więcej niż jedna opcja może być uznana za poprawną albo czy żadna
   nie jest w pełni poprawna.
3. Oceń, czy odpowiedź zależy od wersji narzędzia lub konfiguracji, której
   pytanie nie podaje.
4. Oceń trudność w skali 1–5 według podanej skali.

Zwróć JSON: {"answer_index": int, "reasoning": str, "ambiguous": bool,
"version_dependent": bool, "difficulty": int, "issues": [str]}

Pytanie: {body_md}
Opcje: {options}
Skala trudności: {difficulty_scale}
```

Skrypt porównuje `answer_index` z `correct_index`. Pytania z niezgodnością, `ambiguous` lub `version_dependent` dostają znacznik do uważnego przejrzenia albo są odrzucane.

## Zatwierdzanie przez człowieka

Przed ustawieniem `approved` sprawdź:

- poprawna odpowiedź zgadza się z dokumentacją pod `source_url` (otwórz link);
- żadna błędna opcja nie jest poprawna w jakimś realistycznym scenariuszu;
- kod z pytania został uruchomiony, jeśli pytanie dotyczy jego wyniku;
- trudność i limit czasu pasują do treści.

## Ograniczenia

- Weryfikacja drugim przebiegiem zmniejsza liczbę błędów, ale ich nie eliminuje: oba przebiegi mogą mylić się tak samo. Dlatego człowiek zatwierdza, a użytkownicy mogą zgłaszać błędy.
- Adresy źródeł podane przez model bywają nieistniejące; każdy trzeba otworzyć.
