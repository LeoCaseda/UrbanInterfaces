"""Valida el JSON de PF-02 sin necesitar PyQt5.

Desde raíz del proyecto:
  python tests/rendimiento/PF-02/validar_pf_02.py
  python tests/rendimiento/PF-02/validar_pf_02.py --resultado ...

No ejecuta el experimento, sino que comprueba el reporte de la ejecución GUI.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[3]
SHA_ESCENARIO = "e0a09a0aaffce4472f526740cbdbb625bf756072232e01ecf6bce4c1245944cc"
SHA_MAIN_OPT04 = "5f80d7d7be8a110a0e4ee428bd4e91fca130f216cfd942ace4cccaf53e34ae40"
SHA_ENGINE = "ac64d21727b1b907972cd6d8199d2f58daa65073e2f050ae52ad5e3b40e341f7"


def percentile(values, p):
    vals = sorted(values)
    i = (len(vals) - 1) * p / 100
    j = int(i)
    k = min(j + 1, len(vals)-1)
    return vals[j] + (vals[k]-vals[j]) * (i-j)


def check(label, ok):
    print(f"  {label:<44} : {'APROBADO' if ok else 'FALLIDO'}")
    return bool(ok)


def validate(report):
    checks = []
    checks.append(check("Prueba PF-02 con resultado declarado APROBADO", report.get("prueba") == "PF-02" and report.get("estado") == "APROBADO"))
    checks.append(check("Hash escenario PF-01 exacto", report.get("sha256_escenario") == SHA_ESCENARIO))
    checks.append(check("Hash Main_Frame OPT-04 exacto", report.get("sha256_main_frame") == SHA_MAIN_OPT04))
    checks.append(check("Motor matemático sin modificaciones", report.get("sha256_simulation_engine") == SHA_ENGINE))
    config = report.get("configuracion") or {}
    checks.append(check("30 factores y 40 interfases", config.get("factores") == 30 and config.get("interfases") == 40))
    checks.append(check("Temporizador preciso 80 ms", config.get("intervalo_timer_ms") == 80 and config.get("tipo_timer") == "PreciseTimer"))
    checks.append(check("Instrumentación observacional", report.get("sin_forzar_repintados") is True and report.get("sin_modificar_productos") is True))
    runs = report.get("corridas") or []
    required = int(config.get("corridas_solicitadas") or 0)
    checks.append(check("3 corridas independientes registradas", required == 3 and len(runs) == 3))
    visual_latencies = []
    for idx, run in enumerate(runs, 1):
        samples = run.get("observaciones") or []
        valid_run = (len(samples) == 100 and run.get("muestras") == 100
                     and run.get("ticks_simulados") == 100
                     and run.get("intervalo_timer_ms") == 80
                     and run.get("estado") == "APROBADO")
        valid_times = []
        for tick_idx, rec in enumerate(samples, 1):
            try:
                if rec["tick"] != tick_idx or rec.get("cumple_1_s") is not True:
                    valid_run = False
                    continue
                t0 = float(rec["t_fin_motor_ms"])
                tdraw = float(rec["t_fin_draw_ms"])
                tcolors = float(rec["t_fin_colores_ms"])
                tch = float(rec["t_paint_grafico_confirmado_ms"])
                tv = float(rec["t_paint_lienzo_confirmado_ms"])
                lc = float(rec["latencia_grafico_ms"])
                lv = float(rec["latencia_lienzo_ms"])
                lmax = float(rec["latencia_visual_maxima_ms"])
                if not (tdraw >= t0 and tcolors >= t0 and tch >= tdraw and tv >= tcolors):
                    valid_run = False
                if not (0 <= lc <= 1000 and 0 <= lv <= 1000 and abs(lc - (tch-t0)) <= 0.002
                        and abs(lv - (tv-t0)) <= 0.002 and abs(lmax-max(lc,lv)) <= 0.0001):
                    valid_run = False
                valid_times.append(lmax)
            except (KeyError, TypeError, ValueError, OverflowError):
                valid_run = False
        summary = run.get("latencia_visual_maxima_por_tick") or {}
        if len(valid_times) != 100 or summary.get("n") != 100 or run.get("muestras_completas_ambas_vistas") != 100:
            valid_run = False
        if valid_times:
            if abs(summary.get("maximo_ms", -1) - max(valid_times)) > 0.001:
                valid_run = False
            if abs(summary.get("p95_ms", -1) - round(percentile(valid_times, 95), 3)) > 0.002:
                valid_run = False
            visual_latencies.extend(valid_times)
        checks.append(check(f"Corrida {idx}: 100 ticks + ambos Paint Qt <=1s", valid_run))
        if valid_times:
            print(f"    Mediana: {statistics.median(valid_times):.3f} ms; P95: {percentile(valid_times,95):.3f} ms; máximo: {max(valid_times):.3f} ms")
    checks.append(check("Reporte sin errores", report.get("error") is None))
    passed = all(checks)
    if visual_latencies:
        print(f"  LATENCIAS GLOBALES: n={len(visual_latencies)}, mediana={statistics.median(visual_latencies):.3f} ms; "
              f"P95={percentile(visual_latencies,95):.3f} ms; máx={max(visual_latencies):.3f} ms")
    print("RESULTADO VALIDACIÓN PF-02:", "APROBADO" if passed else "FALLIDO_O_INCOMPLETO")
    return passed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--resultado", type=Path, default=ROOT / "tests/rendimiento/PF-02/resultados/PF-02_resultado_gui.json")
    args = p.parse_args()
    if not args.resultado.is_file():
        p.error(f"No existe el reporte: {args.resultado}")
    data = json.loads(args.resultado.read_text(encoding="utf-8"))
    return 0 if validate(data) else 1


if __name__ == "__main__":
    raise SystemExit(main())
