#!/usr/bin/env python3
"""Registro GUI ASISTIDO: no controla PyQt ni sustituye las capturas."""
from __future__ import annotations
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'tests' / 'sim_04_comandos'
RESULTS = BASE / 'resultados'
PREP = RESULTS / 'SIM-04_preparacion.json'
PROPS = ('Masa Crítica', 'Diversidad', 'Orden', 'Calidad', 'Entropía')

def ask_int(label: str) -> int:
    while True:
        s = input(f'{label}: ').strip()
        try:
            n = int(s)
            if n >= 0: return n
        except ValueError: pass
        print('  Ingresá un tick entero no negativo, observado en pantalla.')

def ask_float(label: str) -> float:
    while True:
        s = input(f'    {label}: ').strip().replace(',', '.')
        try:
            n = float(s)
            if n == n and abs(n) < float('inf'): return n
        except ValueError: pass
        print('  Usá un número, por ejemplo 4.0 o 4,0.')

def ask_yes(label: str) -> bool:
    while True:
        s = input(f'{label} [s/n]: ').strip().lower()
        if s in ('s','si','sí','y','yes'): return True
        if s in ('n','no'): return False
        print('  Respondé s o n.')

def snapshot(label: str) -> dict:
    print(f'  {label} (seleccioná SIEMPRE el mismo factor, leé el panel izquierdo)')
    return {k: ask_float(k) for k in PROPS}

def sha(p: Path) -> str: return hashlib.sha256(p.read_bytes()).hexdigest()

def main() -> int:
    if not PREP.exists():
        print('ERROR: ejecutá primero preparar_sim_04.py')
        return 2
    try: meta = json.loads(PREP.read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        print('ERROR en preparación:',e); return 2
    project = Path(meta['proyecto_de_trabajo'])
    if not project.is_file():
        print('ERROR: falta el proyecto de trabajo:', project); return 2
    print('=== SIM-04 · REGISTRO ASISTIDO DE OBSERVACIONES ===')
    print('IMPORTANTE: rellená esto DESPUÉS de completar el recorrido GUI y guardar capturas.')
    print('El programa solo analiza TUS observaciones. No verifica la pantalla automáticamente.')
    factor = input('ID o nombre del factor que seleccionaste (mismo en todo el recorrido): ').strip()
    print('--- Estado previo a INICIAR ---')
    t0 = ask_int('Ticks iniciales')
    p0 = snapshot('Propiedades iniciales')
    print('--- INICIAR, luego DETENER ---')
    t1 = ask_int('Ticks al detener la primera corrida (ideal >= 5)')
    print('--- Esperar 3 segundos SIN pulsar botones ---')
    tp1 = ask_int('Ticks después de esperar 3 segundos detenido')
    print('--- CONTINUAR, luego DETENER nuevamente ---')
    t2 = ask_int('Ticks al detener segunda vez')
    print('--- Esperar 3 segundos SIN pulsar botones ---')
    tp2 = ask_int('Ticks después de esperar 3 segundos detenido')
    print('--- REINICIAR ---')
    tr = ask_int('Ticks después de reiniciar')
    pr = snapshot('Propiedades después del reinicio')
    start_enabled = ask_yes('Después de reiniciar, ¿Iniciar/Continuar quedó habilitado?')
    stop_disabled = ask_yes('Después de reiniciar, ¿Detener quedó deshabilitado?')
    print('--- INICIAR otra vez, DETENER y REINICIAR ---')
    t3 = ask_int('Ticks al detener la nueva corrida')
    tr2 = ask_int('Ticks después del segundo reinicio')
    errors_visible = ask_yes('¿Aparecieron excepciones, mensajes de error o anomalías visibles?')
    screenshots = ask_yes('¿Conservaste capturas de los estados inicial, pausado, continuado y reiniciado?')
    checks = {
        'proyecto_intacto_en_disco': sha(project) == meta.get('sha256_trabajo'),
        'contador_inicial_cero': t0 == 0,
        'iniciar_avanza_ticks': t1 > t0,
        'detener_congela_ticks': tp1 == t1,
        'continuar_retoma_sin_reiniciar': t2 > t1,
        'segunda_detencion_congela_ticks': tp2 == t2,
        'reinicio_restaura_tick_cero': tr == 0,
        'reinicio_restaura_propiedades': all(abs(p0[k] - pr[k]) <= 0.011 for k in PROPS),
        'controles_coherentes_tras_reinicio': start_enabled and stop_disabled,
        'segunda_ejecucion_avanza': t3 > 0,
        'segundo_reinicio_tick_cero': tr2 == 0,
        'sin_errores_reportados': not errors_visible,
    }
    if not factor:
        checks['mismo_factor_identificado'] = False
    else:
        checks['mismo_factor_identificado'] = True
    ok = all(checks.values())
    result = {
        'caso': 'SIM-04',
        'fecha_utc': datetime.now(timezone.utc).isoformat(),
        'metodologia': 'Observaciones manuales de interfaz; NO instrumentación ni inspección GUI automática.',
        'plan': 'Plan de Pruebas 6.1 SIM-04, actividad 6.3',
        'evidencia_preparacion': str(PREP),
        'proyecto': str(project),
        'sha256_proyecto_actual': sha(project),
        'factor_controlado': factor,
        'ticks': dict(inicial=t0, detenido_1=t1, espera_1=tp1, detenido_2=t2, espera_2=tp2, reinicio_1=tr, nueva_corrida=t3, reinicio_2=tr2),
        'propiedades_iniciales': p0,
        'propiedades_reiniciadas': pr,
        'observaciones': {
            'iniciar_habilitado_tras_reinicio': start_enabled,
            'detener_deshabilitado_tras_reinicio': stop_disabled,
            'hubo_errores': errors_visible,
            'capturas_conservadas': screenshots,
        },
        'comprobaciones_sobre_observaciones': {k: 'APROBADO' if v else 'NO_APROBADO' for k,v in checks.items()},
        'resultado_registro_manual': 'APROBADO' if ok else 'NO_APROBADO',
        'resultado_integral': 'PENDIENTE_COTEJO_GUI' if ok else 'NO_APROBADO',
        'limitacion': 'El script valida consistencia del registro manual, no interacciona con PyQt ni inspecciona capturas. El cierre integral exige cotejo de las evidencias visuales.'
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    output = RESULTS / 'SIM-04_resultado.json'
    if output.exists():
        suffix = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
        output = RESULTS / f'SIM-04_resultado_{suffix}.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n=== SIM-04 · ANÁLISIS DEL REGISTRO MANUAL ===')
    for k, v in checks.items():print(f'  {k:44s}: {"APROBADO" if v else "NO_APROBADO"}')
    print('RESULTADO REGISTRO MANUAL:', result['resultado_registro_manual'])
    print('RESULTADO SIM-04 (integral):', result['resultado_integral'])
    print('Archivo:', output)
    print('Enviá el JSON junto con capturas; no confundas resultado manual con inspección automática.')
    return 0 if ok else 1

if __name__ == '__main__':
    try: sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print('\nRegistro cancelado, no se escribió la evidencia.')
        sys.exit(130)
