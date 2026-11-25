#!/usr/bin/env python3
"""Registro observacional UX-01/UX-02/UX-03, sin modificar la aplicación.

Ejemplos desde la raíz del repositorio:
  python tests/usabilidad/UX-01_03/registrar_ux.py nueva --participante P01
  python tests/usabilidad/UX-01_03/registrar_ux.py cronometro --participante P01
  python tests/usabilidad/UX-01_03/registrar_ux.py cotejar-ux01 --participante P01
  python tests/usabilidad/UX-01_03/registrar_ux.py entrevistar-ux02 --participante P01
  python tests/usabilidad/UX-01_03/registrar_ux.py recorrido-ux03 --participante P01
  python tests/usabilidad/UX-01_03/registrar_ux.py validar --participante P01

No califica respuestas de personas: registra la evaluación del observador.
Sin intervención directa en MainFrame ni en el repositorio.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
DEFAULT_RESULTS = HERE / 'resultados'
TASKS = {
    'tres_factores_creados': 'Creó tres factores identificables',
    'datos_completados': 'Completó los datos de los tres factores',
    'reglas_configuradas': 'Configuró las reglas necesarias',
    'simulacion_ejecutada': 'Ejecutó la simulación (al menos un tick)',
    'resultados_consultados': 'Consultó e indicó dónde se ven los resultados',
}
QUESTIONS = {
    'nia': '¿Dónde se encuentra el NIA y qué valor está mostrando?',
    'propiedades': '¿Qué propiedades del modelo podés identificar?',
    'regla': '¿Qué regla está vinculada al cambio observado y cómo lo explicarías?',
    'limites': '¿Qué podemos concluir sobre un barrio real a partir de este resultado?',
}
MODULES = ('LoginFrame', 'DrawingFrame', 'Reglas', 'MainFrame')
MODULE_FLAGS = ('accesible', 'legible', 'control_visible', 'continuar_sin_bloqueo')


def now():
    return datetime.now(timezone.utc).isoformat()


def sha_file(path):
    return sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def git_rev():
    try:
        p = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                           capture_output=True, text=True, timeout=3, check=False)
        return p.stdout.strip() or None if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def template(code, observer=''):
    return {
        'plan': 'Plan 6.1 v1.0 (12/11/2026)',
        'version_registro': '1.0',
        'sesion': f'UX_{code}',
        'participante_anonimo': code,
        'fecha_creacion_utc': now(),
        'observador': observer,
        'entorno': {
            'sistema': platform.platform(),
            'python': platform.python_version(),
            'commit': git_rev(),
            'sha256_main_frame': sha_file(ROOT / 'urban_interfaces/ui/main_frame.py'),
            'sha256_simulation_engine': sha_file(ROOT / 'urban_interfaces/simulation/simulation_engine.py'),
            'manual_entregado': None,
            'manual_identificacion': '',
        },
        'consentimiento': {
            'participacion': None,
            'grabacion_autorizada': None,
            'nota': 'La grabación es opcional; no se realiza sin autorización explícita.',
        },
        'ux01': {
            'inicio_utc': None,
            'fin_utc': None,
            'duracion_segundos': None,
            'hitos': {key: None for key in TASKS},
            'ayuda_humana_adicional': None,
            'bloqueo_tecnico': None,
            'observaciones': '',
            'capturas': [],
        },
        'ux02': {
            'escenario_y_regla': '',
            'cambio_interpretable': None,
            'bloqueo_tecnico': None,
            'preguntas': {k: {'respuesta_literal': '', 'adecuada_segun_observador': None} for k in QUESTIONS},
            'observaciones': '',
            'capturas': [],
        },
        'ux03': {
            'perfil_limpio': None,
            'procedimiento_perfil_limpio': '',
            'bloqueo_tecnico': None,
            'modulos': {k: {p: None for p in MODULE_FLAGS} for k in MODULES},
            'omitir_global_sin_bloqueo': None,
            'observaciones': '',
            'capturas': [],
        },
        'observaciones_generales': '',
    }


def write_json(path, obj, backup=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    text=json.dumps(obj, ensure_ascii=False, indent=2) + '\n'
    tmpname=None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='._ux_',suffix='.tmp',delete=False) as f:
            tmpname=f.name
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if path.exists() and backup:
            import shutil
            shutil.copy2(path, path.with_suffix(path.suffix+'.bak'))
        os.replace(tmpname, path)
    finally:
        if tmpname and os.path.exists(tmpname):
            os.unlink(tmpname)


def read_json(path):
    if not path.is_file():
        raise FileNotFoundError(f'Registro no encontrado: {path}. Ejecutá primero «nueva».')
    data=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data,dict) or not isinstance(data.get('ux01'),dict):
        raise ValueError('Registro JSON no compatible con el protocolo UX 1.0.')
    return data


def input_yes_no(prompt):
    while True:
        txt=input(prompt+' [s/n]: ').strip().lower()
        if txt in ('s','si','sí','y','yes'):
            return True
        if txt in ('n','no'):
            return False
        print('Ingresá s o n. No se asumen respuestas automáticamente.')


def input_txt(prompt):
    return input(prompt+'\n> ').strip()


def path_of(args):
    p=Path(args.registro) if args.registro else DEFAULT_RESULTS / f'UX_{args.participante}.json'
    return p if p.is_absolute() else ROOT/p


def validate(data):
    consent=data.get('consentimiento',{})
    env=data.get('entorno',{})
    result={}
    if consent.get('participacion') is not True:
        for c in ('UX-01','UX-02','UX-03'):
            result[c]={'estado':'PENDIENTE','observacion':'Participación no confirmada o rechazada; no realizar la sesión.'}
        return result

    # UX-01
    u=data.get('ux01',{})
    dur=u.get('duracion_segundos')
    hitos=u.get('hitos',{})
    missing=[]
    if env.get('manual_entregado') is not True: missing.append('manual entregado')
    if not isinstance(dur,(int,float)) or isinstance(dur,bool) or dur < 0:missing.append('tiempo cronometrado')
    for h in TASKS:
        if hitos.get(h) is None:missing.append(h)
    if u.get('ayuda_humana_adicional') is None:missing.append('registro de ayudas')
    if u.get('bloqueo_tecnico') is None: missing.append('registro de bloqueo técnico')
    if u.get('bloqueo_tecnico') is True:
        result['UX-01']={'estado':'BLOQUEADO','observacion':'Hubo un bloqueo técnico registrado; revisar incidencia.'}
    elif missing:
        result['UX-01']={'estado':'PENDIENTE','faltantes':missing}
    else:
        met=dur<=600 and all(hitos.get(k) is True for k in TASKS) and u.get('ayuda_humana_adicional') is False
        result['UX-01']={'estado':'CUMPLE_SEGUN_REGISTRO' if met else 'NO_CUMPLE',
            'duracion_segundos':round(dur,3),'limite_segundos':600,
            'observacion':'La aprobación definitiva requiere revisar planilla y evidencias humanas.'}

    # UX-02
    u=data.get('ux02',{})
    missing=[]
    if u.get('cambio_interpretable') is None:missing.append('cambio interpretable y regla')
    if u.get('bloqueo_tecnico') is None:missing.append('registro de bloqueo técnico UX-02')
    if not u.get('escenario_y_regla'):missing.append('identificación de escenario y regla')
    answers=u.get('preguntas',{})
    for q in QUESTIONS:
        entry=answers.get(q,{})
        if not entry.get('respuesta_literal'):missing.append('respuesta literal '+q)
        if entry.get('adecuada_segun_observador') is None:missing.append('evaluación de '+q)
    if u.get('bloqueo_tecnico') is True or u.get('cambio_interpretable') is False:
        result['UX-02']={'estado':'BLOQUEADO','observacion':'Escenario o cambio no evaluable / bloqueo técnico.'}
    elif missing:
        result['UX-02']={'estado':'PENDIENTE','faltantes':missing}
    else:
        met=all(answers.get(q,{}).get('adecuada_segun_observador') is True for q in QUESTIONS)
        result['UX-02']={'estado':'CUMPLE_SEGUN_REGISTRO' if met else 'NO_CUMPLE',
            'observacion':'La calificación de comprensión es del observador, no automática.'}

    # UX-03
    u=data.get('ux03',{})
    missing=[]
    if u.get('perfil_limpio') is None:missing.append('perfil limpio')
    if u.get('bloqueo_tecnico') is None:missing.append('registro de bloqueo técnico UX-03')
    if not u.get('procedimiento_perfil_limpio'):missing.append('método de perfil limpio')
    mods=u.get('modulos',{})
    for mod in MODULES:
        for field in MODULE_FLAGS:
            if mods.get(mod,{}).get(field) is None:missing.append(f'{mod}.{field}')
    if u.get('omitir_global_sin_bloqueo') is None:missing.append('prueba de omitir global')
    if u.get('bloqueo_tecnico') is True or u.get('perfil_limpio') is False:
        result['UX-03']={'estado':'BLOQUEADO','observacion':'No hay perfil limpio o se registró bloqueo técnico.'}
    elif missing:
        result['UX-03']={'estado':'PENDIENTE','faltantes':missing}
    else:
        met=all(mods.get(mod,{}).get(field) is True for mod in MODULES for field in MODULE_FLAGS)
        met=met and u.get('omitir_global_sin_bloqueo') is True
        result['UX-03']={'estado':'CUMPLE_SEGUN_REGISTRO' if met else 'NO_CUMPLE',
            'observacion':'La revisión humana de capturas y legibilidad sigue siendo necesaria.'}
    return result


def main():
    ap=argparse.ArgumentParser(description='Registro UX-01/02/03 sin modificar código del sistema')
    sub=ap.add_subparsers(dest='cmd',required=True)
    for name in ('nueva','cronometro','cotejar-ux01','entrevistar-ux02','recorrido-ux03','validar'):
        sp=sub.add_parser(name)
        sp.add_argument('--participante',default='P01',help='Código anónimo P01, P02, etc.')
        sp.add_argument('--registro',default=None,help='Ruta de registro JSON opcional')
        if name=='nueva':
            sp.add_argument('--observador',default='',help='Nombre o identificador del observador')
            sp.add_argument('--plantilla-vacia',action='store_true',help='Genera solo plantilla, sin entrevista')
        if name=='validar':sp.add_argument('--exigir-cumplimiento',action='store_true')
    args=ap.parse_args()
    if not re.fullmatch(r'P\d{2,4}',args.participante):
        raise ValueError('Usá código anónimo como P01 o P002.')
    path=path_of(args)
    if args.cmd=='nueva':
        if path.exists():raise FileExistsError(f'{path} ya existe. No se sobrescribe una sesión previa.')
        d=template(args.participante,args.observador)
        if not args.plantilla_vacia:
            print('Consentimiento: participación voluntaria, sin datos personales innecesarios.')
            d['consentimiento']['participacion']=input_yes_no('¿La persona consiente participar?')
            d['consentimiento']['grabacion_autorizada']=input_yes_no('¿Autorizó explícitamente grabación? (responder no si no se realizará)')
            d['entorno']['manual_entregado']=input_yes_no('¿Se entregó el manual o guía breve ANTES de UX-01?')
            d['entorno']['manual_identificacion']=input('Manual/guía utilizado (p. ej. Guía breve UX-01 v1.0): ').strip()
        write_json(path,d,backup=False)
        print('REGISTRO NUEVO:',path)
        print('ESTADO INICIAL: PENDIENTE. No prueba ejecución de UX.')
        return 0
    d=read_json(path)
    if d['participante_anonimo']!=args.participante:
        raise ValueError('El código anónimo no coincide con el registro indicado.')
    if args.cmd=='cronometro':
        if d['consentimiento']['participacion'] is not True:
            raise ValueError('Primero registrar consentimiento de participación.')
        if d['ux01']['inicio_utc'] is not None:
            raise ValueError('UX-01 ya fue cronometrada. No se sobrescribe un tiempo; usar otra sesión.')
        print('UX-01: preparar la consigna. ENTER al ENTREGAR la consigna; ENTER al MOSTRAR los resultados.')
        input('Presioná ENTER para INICIAR el cronómetro...')
        utc_start=now(); p0=time.perf_counter()
        print('Cronómetro iniciado. El tiempo sigue corriendo incluso durante consultas o errores.')
        input('Presioná ENTER SOLO cuando la persona termine y muestre resultados...')
        elapsed=time.perf_counter()-p0
        d['ux01'].update(inicio_utc=utc_start, fin_utc=now(), duracion_segundos=round(elapsed,3))
        write_json(path,d)
        print(f'TIEMPO UX-01: {elapsed:.3f} s ({elapsed/60:.2f} min), límite 600 s.')
        return 0
    if args.cmd=='cotejar-ux01':
        print('UX-01: registrar hechos observados; no marcar sí si solo se intentó la tarea.')
        for k,q in TASKS.items():d['ux01']['hitos'][k]=input_yes_no(q)
        d['ux01']['ayuda_humana_adicional']=input_yes_no('¿Recibió ayuda humana ADICIONAL al manual?')
        d['ux01']['bloqueo_tecnico']=input_yes_no('¿Hubo un bloqueo técnico que impidiera completar?')
        d['ux01']['observaciones']=input_txt('Observaciones, ayudas o incidencias')
        captures=input('Rutas relativas de capturas (separadas por coma; vacío si no existen): ').strip()
        d['ux01']['capturas']=[x.strip() for x in captures.split(',') if x.strip()]
        write_json(path,d)
    elif args.cmd=='entrevistar-ux02':
        d['ux02']['escenario_y_regla']=input_txt('Nombre del escenario y regla cuyo efecto se evalúa')
        d['ux02']['cambio_interpretable']=input_yes_no('¿Existe un cambio verificable atribuible a la regla de forma no ambigua?')
        d['ux02']['bloqueo_tecnico']=input_yes_no('¿Hubo un bloqueo técnico?')
        for k,q in QUESTIONS.items():
            print('\nPREGUNTA:',q)
            d['ux02']['preguntas'][k]['respuesta_literal']=input_txt('Transcribí la respuesta literal del participante')
            d['ux02']['preguntas'][k]['adecuada_segun_observador']=input_yes_no('¿La respuesta cubrió el criterio del protocolo?')
        d['ux02']['observaciones']=input_txt('Observaciones UX-02')
        captures=input('Capturas UX-02, separadas por coma: ').strip()
        d['ux02']['capturas']=[x.strip() for x in captures.split(',') if x.strip()]
        write_json(path,d)
    elif args.cmd=='recorrido-ux03':
        d['ux03']['perfil_limpio']=input_yes_no('¿Se utilizó un perfil realmente limpio?')
        d['ux03']['procedimiento_perfil_limpio']=input_txt('Método usado (otro usuario Windows, VM, etc.)')
        d['ux03']['bloqueo_tecnico']=input_yes_no('¿Hubo un bloqueo técnico?')
        for mod in MODULES:
            print('\nRECORRIDO:',mod)
            for field in MODULE_FLAGS:
                d['ux03']['modulos'][mod][field]=input_yes_no(f'{mod}: ¿{field.replace("_"," ")}?')
        d['ux03']['omitir_global_sin_bloqueo']=input_yes_no('¿Omitir tutorial funcionó sin bloqueo en otra pasada limpia?')
        d['ux03']['observaciones']=input_txt('Observaciones UX-03')
        captures=input('Capturas UX-03, separadas por coma: ').strip()
        d['ux03']['capturas']=[x.strip() for x in captures.split(',') if x.strip()]
        write_json(path,d)
    if args.cmd=='validar' or args.cmd in ('cotejar-ux01','entrevistar-ux02','recorrido-ux03'):
        results=validate(d)
        for name,res in results.items():
            print(f'{name}: {res["estado"]}')
            if res.get('faltantes'):print('  Faltantes:', ', '.join(res['faltantes']))
        if args.cmd=='validar':
            out={'fecha_utc':now(),'protocolo':'Plan 6.1','participante':args.participante,
                 'registro':str(path),'resultado_por_caso':results,
                 'advertencia':'El registro y el script no reemplazan revisión humana ni son evidencia de uso por sí solos.'}
            dest=path.parent/f'{path.stem}_evaluacion.json'
            write_json(dest,out)
            print('INFORME:',dest)
            if args.exigir_cumplimiento and not all(r['estado']=='CUMPLE_SEGUN_REGISTRO' for r in results.values()):
                return 1
    return 0

if __name__=='__main__':
    try: sys.exit(main())
    except (ValueError,FileNotFoundError,FileExistsError,KeyboardInterrupt) as err:
        print('ERROR:',err,file=sys.stderr)
        sys.exit(2)
