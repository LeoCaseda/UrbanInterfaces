LICENCIA DE EVALUACIÓN - NOTAS PARA EL DESARROLLADOR
=====================================================

0. Dependencia nueva de ejecución/firma: cryptography (pip install cryptography).

1. El ejecutable contiene únicamente la CLAVE PÚBLICA Ed25519.
2. La CLAVE PRIVADA debe conservarse fuera del proyecto y NO debe distribuirse
   junto con el ejecutable, el código fuente ni el archivo license.json.
3. Para emitir o renovar una licencia sin recompilar:

   python tools/sign_license.py --private-key RUTA_A_LA_CLAVE_PRIVADA.pem \
       --recipient "Equipo de evaluación" \
       --expires "2026-12-17T23:59:59-03:00" \
       --output license.json

4. El archivo license.json debe colocarse junto al ejecutable final.
5. Si se modifica cualquier campo de license.json manualmente, la firma deja de
   ser válida y la aplicación no inicia.
6. El programa guarda además el último instante válido conocido en los datos
   locales del usuario para detectar retrocesos significativos del reloj.

IMPORTANTE: si se pierde la clave privada actual, no podrá emitirse una nueva
licencia compatible con el mismo ejecutable. Habría que generar un nuevo par de
claves, reemplazar la clave pública del código y recompilar.

7. Para Nuitka, NO incrustar license.json como recurso interno si se desea poder
   renovarlo sin recompilar. Debe copiarse junto al .exe después de compilar.
