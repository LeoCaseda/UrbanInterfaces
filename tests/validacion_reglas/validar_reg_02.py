#!/usr/bin/env python3
"""REG-02: verifica el estado incompleto y el completado de una regla interna.
La habilitacion real del boton Simular se coteja manualmente con capturas.
"""
from __future__ import annotations
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = ROOT / 'projects' / 'REG-01_01_configurado_2_factores.json'
ANTES = ROOT / 'projects' / 'REG-02_01_pendiente.json'
DESPUES = ROOT / 'projects' / 'REG-02_02_completo.json'
OUT = ROOT / 'tests' / 'validacion_reglas' / 'resultados' / 'REG-02_resultado.json'
KEY = '1 - TRAZADO|1 - TRAZADO'
REQUIRED = {
    '1 - TRAZADO|1 - TRAZADO',
    '1 - TRAZADO|2 - PARCELARIO',
    '2 - PARCELARIO|1 - TRAZADO',
    '2 - PARCELARIO|2 - PARCELARIO',
}

def has_conditions(matrix):
    return isinstance(matrix, dict) and any(
        isinstance(cell, dict) and any(
            isinstance(cond, list) and len(cond) == 3 for cond in cell.get('data', [])
        )
        for row in matrix.values() if isinstance(row, dict)
        for cell in row.values()
    )

def load(path):
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return json.loads(path.read_text(encoding='utf-8-sig'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

def main():
    paths = {'origen_reg01': ORIGINAL, 'antes_pendiente': ANTES, 'despues_completo': DESPUES}
    report = {
        'caso': 'REG-02', 'fecha_utc': datetime.now(timezone.utc).isoformat(),
        'objetivo': 'Bloqueo de simulacion por regla interna obligatoria ausente y habilitacion posterior.',
        'rutas': {k:str(v) for k,v in paths.items()},
        'sha256': {k:sha(v) for k,v in paths.items()},
        'comprobaciones': {}, 'errores': [],
        'evidencia_gui': 'PENDIENTE_COTEJO_MANUAL',
        'limitacion': 'Este validador no observa PyQt, botones ni apertura real del simulador.',
    }
    print('\n=== REG-02 · REGLAS INTERNAS OBLIGATORIAS ===')
    data = {}
    for name, path in paths.items():
        try:
            data[name] = load(path)
            print(f'  {name:18s}: OK · {path}')
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            report['errores'].append(f'{name}: {exc}')
            print(f'  {name:18s}: ERROR · {exc}')
    checks = report['comprobaciones']
    def add(key, ok, detail):
        checks[key] = {'aprobado': bool(ok), 'detalle': str(detail)}
        print(f'  {key:45s}: {"APROBADO" if ok else "NO_APROBADO"}')
        if not ok: print(f'    {detail}')
    if len(data)==3:
        src,bef,aft = (data[k] for k in ('origen_reg01','antes_pendiente','despues_completo'))
        try:
            before_rules = bef['rules']['reglas']
            after_rules = aft['rules']['reglas']
            src_rules = src['rules']['reglas']
            target_bef = before_rules[KEY]['1']['2']
            target_aft = after_rules[KEY]['1']['2']
            target_src = src_rules[KEY]['1']['2']
        except (TypeError,KeyError,IndexError) as exc:
            report['errores'].append(f'La estructura de reglas difiere: {exc}')
        else:
            add('mismo_alcance_cuatro_relaciones', all(set(d.get('required_rules',[]))==REQUIRED for d in (src,bef,aft)), 'Las cuatro relaciones requeridas deben permanecer constantes.')
            add('escenario_conservado', all(bef.get(k)==src.get(k)==aft.get(k) for k in ('canvas_width','canvas_height','items','factors')), 'Lienzo, figuras y factores identicos en tres etapas.')
            add('interna_trazado_pendiente_antes', not has_conditions(before_rules[KEY]) and target_bef.get('data')==[], 'La matriz Trazado|Trazado debe estar sin condiciones antes de completar.')
            add('otras_tres_relaciones_completas_antes', all(has_conditions(before_rules[k]) for k in REQUIRED-{KEY}), 'Las otras tres matrices mantienen reglas con condiciones.')
            add('solamente_celda_objetivo_modificada_antes',
                all(bef.get(k)==src.get(k) for k in set(src.keys())|set(bef.keys()) if k!='rules')
                and all(bef['rules'].get(k)==src['rules'].get(k) for k in set(src['rules'])|set(bef['rules']) if k!='reglas')
                and all(before_rules.get(k)==src_rules.get(k) for k in set(src_rules)|set(before_rules) if k!=KEY)
                and {k:v for k,v in before_rules[KEY].items() if k!='1'}=={k:v for k,v in src_rules[KEY].items() if k!='1'}
                and all(before_rules[KEY]['1'].get(k)==src_rules[KEY]['1'].get(k) for k in set(src_rules[KEY]['1'])|set(before_rules[KEY]['1']) if k!='2'),
                'La unica alteracion del proyecto original debe ser la celda MC x OR interna de Trazado.'
            )
            add('interna_trazado_completa_despues', has_conditions(after_rules[KEY]) and target_aft == target_src, 'La regla interna vuelve a tener condicion, intensidad 60% y probabilidad 75%.')
            add('cuatro_relaciones_completas_despues', all(has_conditions(after_rules[k]) for k in REQUIRED), 'Todas las relaciones requieren al menos una condicion en la etapa final de REG-02.')
            add('snapshot_final_igual_a_reg01', aft.get('rules')==src.get('rules'), 'Al restaurar los valores se recupera el snapshot completo de reglas de REG-01.')
            add('proyecto_final_igual_a_reg01', aft==src, 'El resultado final debe ser estructuralmente identico al proyecto aprobado REG-01.')
    passed = bool(checks) and all(v['aprobado'] for v in checks.values()) and not report['errores']
    report['resultado_datos'] = 'APROBADO' if passed else 'NO_APROBADO'
    report['resultado_integral'] = 'APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI' if passed else 'NO_APROBADO'
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n',encoding='utf8')
    print('\nRESULTADO REG-02 (datos):',report['resultado_datos'])
    print('RESULTADO REG-02 (integral):',report['resultado_integral'])
    print('Archivo de evidencia:',OUT)
    return 0 if passed else 1

if __name__ == '__main__':
    raise SystemExit(main())
