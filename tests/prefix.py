"""Der Praefix-Test: das Werkzeug, das Lookahead in Features findet.

Idee: Ein Feature ist kausal, wenn sein Wert in Bar i gleich bleibt, sobald man die Zukunft
abschneidet. Also das Feature einmal auf ALLEN Bars rechnen und einmal nur auf den ersten N --
die ersten N Werte muessen identisch sein. Schaut eine Funktion nach vorn (shift(-1), max
ueber die ganze Spalte ...), aendern sich Werte kurz vor dem Schnitt.
"""

import pandas as pd


def prefix_mismatches(build, bars: pd.DataFrame, cuts) -> dict[str, list[int]]:
    # build = Funktion Bars -> DataFrame mit Features. Rueckgabe: je Spalte die Schnitte N,
    # bei denen sie abweicht. Leeres dict = kausal (fuer diese Schnitte).
    full = build(bars)
    mismatches = {}
    for n in cuts:
        part = build(bars.iloc[:n]).reset_index(drop=True)
        # len(part) statt n: ein 5m-DataFrame hat weniger Zeilen als die 1m-Bars.
        head = full.iloc[:len(part)].reset_index(drop=True)
        for column in full.columns:
            a, b = head[column], part[column]
            # STRENG gleich (kein isclose: dessen Toleranz wuerde kleine Fehler schlucken).
            # NaN == NaN ist in pandas False -> "beide NaN" zaehlt hier ausdruecklich als gleich.
            same = (a == b) | (a.isna() & b.isna())
            if not same.all():
                mismatches.setdefault(column, []).append(int(n))
    return mismatches
