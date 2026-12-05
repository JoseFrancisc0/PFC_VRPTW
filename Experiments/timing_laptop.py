"""Corrida de tiempos en una sola maquina: una ejecucion por (instancia, algoritmo), SECUENCIAL.

Objetivo: medir el tiempo de CPU de CLASSIC y QLEARNING en la misma maquina, sin otras
corridas compitiendo por el procesador, y de paso verificar que la calidad de las soluciones
reproduce la del cluster (misma semilla -> misma solucion; ver verificar_reproducibilidad.py).

- Una sola corrida a la vez (nunca en paralelo: contaminaria los tiempos).
- Semilla fija (por defecto 1, que corresponde a run=1 en los maestros del cluster).
- CLASSIC y QLEARNING intercalados por instancia, alternando cual va primero, para que
  cualquier variacion de la maquina (temperatura, turbo) afecte a ambos por igual.
- Guarda fila a fila en results/timing_laptop.csv (no toca los maestros del cluster).
- Si se corta (Ctrl+C, apagado), al volver a ejecutar el mismo comando continua donde quedo.
- En Windows evita que el equipo entre en suspension mientras corre.

Uso (desde Experiments/):
    python timing_laptop.py                    # G&H 200, 400, 600 y 800 (480 corridas)
    python timing_laptop.py --sizes 200 400    # solo algunos tamanos (para partirlo en tandas)
    python timing_laptop.py --sizes 100        # Solomon
    python timing_laptop.py --dry-run          # muestra que se correria, sin ejecutar
    python timing_laptop.py --overwrite        # borra timing_laptop.csv y empieza de cero
"""
import os
import csv
import sys
import time
import argparse
import subprocess

from automate import (BASE_DIR, EXEC_PATH, ITERACIONES, instancias, parse_result_line)

OUT_DEFAULT = os.path.join(BASE_DIR, "results", "timing_laptop.csv")
FIELDS = ["instance", "size", "class", "algorithm", "seed", "run",
          "best_veh", "best_dist", "cpu_time", "iters", "phase1_iters", "valid", "wall_time"]


def evitar_suspension(activar):
    """Windows: pide al sistema no suspenderse mientras el script corre (la pantalla si puede apagarse)."""
    if os.name != "nt":
        return
    import ctypes
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if activar else 0)
    ctypes.windll.kernel32.SetThreadExecutionState(flags)


def cargar_hechas(path):
    hechas = set()
    if os.path.exists(path):
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                hechas.add((row["instance"].strip().lower(), row["algorithm"], str(row["seed"])))
    return hechas


def formato_duracion(seg):
    h, rem = divmod(int(seg), 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02d}m {s:02d}s"


def main():
    ap = argparse.ArgumentParser(description="Corrida de tiempos secuencial (una ejecucion por instancia y algoritmo)")
    ap.add_argument("--sizes", type=int, nargs="+", default=[200, 400, 600, 800],
                    choices=[100, 200, 400, 600, 800, 1000])
    ap.add_argument("--seed", type=int, default=1, help="semilla de todas las corridas (default 1 = run 1 del cluster)")
    ap.add_argument("--iters", type=int, default=ITERACIONES)
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--overwrite", action="store_true", help="borra el CSV de salida y empieza de cero")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.overwrite and os.path.exists(args.out) and not args.dry_run:
        os.remove(args.out)
    hechas = cargar_hechas(args.out)

    # Orden: tamano -> instancia -> algoritmos intercalados, alternando cual va primero
    jobs, total, k = [], 0, 0
    for size in args.sizes:
        insts = instancias(size)
        if not insts:
            print(f"[AVISO] No hay instancias de tamano {size} (falta la carpeta del benchmark).")
        for cls, name, path in insts:
            algos = ["CLASSIC", "QLEARNING"] if k % 2 == 0 else ["QLEARNING", "CLASSIC"]
            k += 1
            for algo in algos:
                total += 1
                if (name.lower(), algo, str(args.seed)) not in hechas:
                    jobs.append((size, cls, name, path, algo))

    print(f"=== Corrida de tiempos SECUENCIAL | tamanos: {args.sizes} | semilla: {args.seed} | iters: {args.iters} ===")
    print(f"=== Corridas objetivo: {total} | ya hechas: {total - len(jobs)} | pendientes: {len(jobs)} ===")
    print(f"=== Salida: {args.out} ===")

    if args.dry_run:
        for j in jobs[:10]:
            print(f"   {j[4]:9s} {j[2]:10s} ({j[0]}) -> {j[3]}")
        print(f"   ... ({len(jobs)} en total)")
        return
    if not jobs:
        print("Nada pendiente.")
        return
    if not os.path.exists(EXEC_PATH):
        sys.exit(f"[ERROR] No existe el ejecutable {EXEC_PATH}. Compila primero en Release.")

    nuevo = not os.path.exists(args.out) or os.path.getsize(args.out) == 0
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    f = open(args.out, "a", newline="")
    writer = csv.DictWriter(f, fieldnames=FIELDS)
    if nuevo:
        writer.writeheader()
        f.flush()

    evitar_suspension(True)
    t0, hechas_ahora, errores, wall_acum = time.time(), 0, 0, 0.0
    try:
        for i, (size, cls, name, path, algo) in enumerate(jobs, 1):
            cmd = [EXEC_PATH, path, algo, str(args.iters), str(args.seed)]
            w0 = time.perf_counter()
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, check=True)
            except subprocess.CalledProcessError as e:
                errores += 1
                print(f"[ERROR] {algo} {name}: exit {e.returncode}: {e.stderr.strip()[-300:]}")
                continue
            wall = time.perf_counter() - w0
            res = parse_result_line(r.stdout)
            if res is None:
                errores += 1
                print(f"[ERROR] {algo} {name}: sin linea RESULT")
                continue
            fila = {"instance": name, "size": size, "class": cls, "algorithm": algo,
                    "seed": args.seed, "run": args.seed, "wall_time": f"{wall:.3f}"}
            for key in ("best_veh", "best_dist", "cpu_time", "iters", "phase1_iters", "valid"):
                fila[key] = res.get(key, "")
            writer.writerow(fila)
            f.flush()
            hechas_ahora += 1
            wall_acum += wall
            restante = wall_acum / hechas_ahora * (len(jobs) - i)
            print(f"[{total - len(jobs) + i}/{total}] {algo:9s} {name:10s} veh={fila['best_veh']} "
                  f"dist={fila['best_dist']} cpu={float(fila['cpu_time']):.2f}s valid={fila['valid']} "
                  f"| transcurrido {formato_duracion(time.time() - t0)} | restante aprox. {formato_duracion(restante)}")
    except KeyboardInterrupt:
        print("\n[INTERRUPCION] Lo ya hecho quedo guardado; vuelve a ejecutar el mismo comando para continuar.")
    finally:
        f.close()
        evitar_suspension(False)

    print(f"=== Fin. Nuevas: {hechas_ahora} | errores: {errores} | tiempo total: {formato_duracion(time.time() - t0)} ===")


if __name__ == "__main__":
    main()
