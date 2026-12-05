"""Compara la corrida de la laptop (results/timing_laptop.csv) con los maestros del cluster.

Para cada corrida de la laptop busca, en results/master_<campana>.csv, la corrida del mismo
algoritmo e instancia con la misma semilla, y comprueba si obtuvo exactamente la misma solucion
(mismo numero de vehiculos y misma distancia, con la precision con que se guardan).

Uso (desde Experiments/):
    python verificar_reproducibilidad.py
"""
import os
import csv
from collections import defaultdict

from automate import BASE_DIR, campana

RES = os.path.join(BASE_DIR, "results")


def leer(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def main():
    laptop_path = os.path.join(RES, "timing_laptop.csv")
    if not os.path.exists(laptop_path):
        print(f"No existe {laptop_path}. Corre primero timing_laptop.py.")
        return
    laptop = leer(laptop_path)

    maestros = {}
    por_tam = defaultdict(lambda: {"total": 0, "iguales": 0, "distintas": [], "sin_ref": 0, "invalidas": 0})
    for row in laptop:
        size = int(row["size"])
        s = por_tam[size]
        s["total"] += 1
        if row["valid"] != "1":
            s["invalidas"] += 1
        if size not in maestros:
            p = os.path.join(RES, f"master_{campana(size)}.csv")
            maestros[size] = {(r["instance"].lower(), r["algorithm"], r["seed"]): r for r in leer(p)} if os.path.exists(p) else {}
        ref = maestros[size].get((row["instance"].lower(), row["algorithm"], row["seed"]))
        if ref is None:
            s["sin_ref"] += 1
            continue
        if int(ref["best_veh"]) == int(row["best_veh"]) and float(ref["best_dist"]) == float(row["best_dist"]):
            s["iguales"] += 1
        else:
            s["distintas"].append((row["algorithm"], row["instance"], ref["best_veh"], ref["best_dist"],
                                   row["best_veh"], row["best_dist"]))

    print(f"{'Tamano':>7} {'Corridas':>9} {'Identicas':>10} {'Distintas':>10} {'Sin referencia':>15} {'Invalidas':>10}")
    tot = defaultdict(int)
    for size in sorted(por_tam):
        s = por_tam[size]
        print(f"{size:>7} {s['total']:>9} {s['iguales']:>10} {len(s['distintas']):>10} {s['sin_ref']:>15} {s['invalidas']:>10}")
        for k in ("total", "iguales", "sin_ref", "invalidas"):
            tot[k] += s[k]
        tot["distintas"] += len(s["distintas"])
    print(f"{'Total':>7} {tot['total']:>9} {tot['iguales']:>10} {tot['distintas']:>10} {tot['sin_ref']:>15} {tot['invalidas']:>10}")

    for size in sorted(por_tam):
        if por_tam[size]["distintas"]:
            print(f"\nCorridas distintas en tamano {size} (algoritmo, instancia, referencia veh/dist -> laptop veh/dist):")
            for a, i, rv, rd, lv, ld in por_tam[size]["distintas"]:
                print(f"   {a:9s} {i:10s} {rv}/{rd} -> {lv}/{ld}")


if __name__ == "__main__":
    main()
