"""Считает медианы по ВАШИМ реальным замерам. Заполните trials.csv: participant,condition,minutes
condition: list_only | list_plus_telegram. Скрипт ничего не придумывает: нет данных — нет результата."""
import csv, statistics, sys, collections
path = sys.argv[1] if len(sys.argv) > 1 else "trials.csv"
d = collections.defaultdict(list); people = set()
for r in csv.DictReader(open(path, encoding="utf-8")):
    if r["minutes"].strip():
        d[r["condition"]].append(float(r["minutes"].replace(",", "."))); people.add(r["participant"])
if len(d) < 2: sys.exit("Нужны замеры в обоих условиях.")
a, b = statistics.median(d["list_only"]), statistics.median(d["list_plus_telegram"])
print(f"Участников: {len(people)}; прогонов: {sum(map(len, d.values()))}")
print(f"Медиана без уведомления: {a} мин; с Telegram: {b} мин; разница: {round(a-b,2)} мин")
print("Критерий (уменьшение ≥ 2 мин):", "ДОСТИГНУТ" if a - b >= 2 else "НЕ достигнут")
