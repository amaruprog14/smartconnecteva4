import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.db.models import Q
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase
from accesos.models import AutorizacionAcceso, Credencial, IntentoAcceso, Invitacion, PuntoAcceso, RegistroDuracion
from accesos.historial import ZONA_HISTORIAL
from accesos.reglas import decidir_acceso
from config.pruebas import cliente, crear_escenario, ids, resultados
from personas.management.commands.cargar_demo import CLAVE_DEMO
from personas.models import Persona
from terrenos.models import OperadorTerreno, Terreno, TrabajadorTerreno
from viviendas.models import ParticipacionVivienda, Vivienda

# Hasher rápido solo para tests que crean cuentas con contraseña.
HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']
COLECCION = Path(__file__).resolve().parent.parent / 'apidog' / 'SmartConnect.postman_collection.json'
PRESENTACION = COLECCION.with_name('SmartConnect.presentacion.postman_collection.json')
# Variables que la colección deja vacías y el usuario completa en Apidog; el test las inyecta.
# La clave del Lector Porton principal es DISPOSITIVO_CLAVE_DEMO + '-principal' (cargar_demo).
CLAVE_LECTORES = 'clave-lectores-de-la-coleccion'
CREDENCIALES_DEMO = {'usuario': 'staff', 'clave_demo': CLAVE_DEMO, 'clave_dispositivo': f'{CLAVE_LECTORES}-principal'}
ESPERADO = re.compile(r'Esperado: (\d{3})\.', re.IGNORECASE)
VARIABLE = re.compile(r'\{\{(\w+)\}\}')
# Formas de script que usa la colección: guardar un valor de la respuesta, buscar un punto
# por terreno y nombre, y comprobar un campo de la respuesta.
GUARDAR = re.compile(r'pm\.collectionVariables\.set\("(\w+)", pm\.response\.json\(\)((?:\.\w+|\[\d+\])*)\)')
BUSCAR_PUNTO = re.compile(r'pm\.collectionVariables\.set\("(\w+)", buscarPunto\("([^"]+)", "([^"]+)"\)\)')
AFIRMAR = re.compile(r'pm\.expect\(pm\.response\.json\(\)((?:\.\w+|\[\d+\])*)\)\.to\.eql\((.+?)\); \}\);')


def peticiones(items):
    """Recorre las carpetas de la colección en orden."""
    for item in items:
        if 'item' in item:
            yield from peticiones(item['item'])
        else:
            yield item


def extraer(datos, ruta):
    """Aplica una ruta como .access, [0].id o .length (largo de una lista, como en JS) sobre el JSON."""
    for clave, indice in re.findall(r'\.(\w+)|\[(\d+)\]', ruta):
        if clave == 'length' and isinstance(datos, list):
            datos = len(datos)
        else:
            datos = datos[clave] if clave else datos[int(indice)]
    return datos


def conteos():
    """Conteos que la colección deja como los encontró. IntentoAcceso va aparte: el historial solo crece."""
    modelos = [get_user_model(), Persona, Terreno, Vivienda, ParticipacionVivienda, PuntoAcceso, TrabajadorTerreno,
               AutorizacionAcceso, Credencial]
    return {modelo.__name__: modelo.objects.count() for modelo in modelos}


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class ColeccionApidogTests(APITestCase):
    @override_settings(DEBUG=False, DISPOSITIVO_CLAVE_DEMO=CLAVE_LECTORES)
    def test_coleccion_completa_y_persistencia(self):
        """Ejecuta en orden todas las peticiones que se importan en Apidog, con login JWT real.

        Usa seed_demo, igual que la demo en Apidog: la carpeta 13 necesita más de 10 personas y puntos
        para tener página 2. seed_demo incluye los escenarios de cargar_demo.
        """
        cache.clear()  # El throttle del canje QR (10/min) guarda su historial en la caché.
        call_command('seed_demo', verbosity=0)
        inicial = conteos()
        invitaciones_iniciales = Invitacion.objects.count()
        intentos_iniciales = IntentoAcceso.objects.count()
        coleccion = json.loads(COLECCION.read_text(encoding='utf-8'))
        variables = {v['key']: v['value'] for v in coleccion['variable']}
        variables.update(CREDENCIALES_DEMO)

        def reemplazar(texto):
            texto = texto.replace('{{base_url}}', '')

            def valor(match):
                nombre = match.group(1)
                self.assertNotEqual(variables.get(nombre, ''), '', f'{item["name"]}: falta la variable {nombre}')
                return str(variables[nombre])
            return VARIABLE.sub(valor, texto)

        total = 0
        for item in peticiones(coleccion['item']):
            total += 1
            req = item['request']
            esperado = int(ESPERADO.search(req['description']).group(1))
            url = reemplazar(req['url'])
            raw = reemplazar(req.get('body', {}).get('raw', ''))
            extra = {}
            for header in req['header']:
                # Authorization (JWT) y X-Dispositivo-Clave (lectores); Accept y Content-Type los pone el cliente.
                if header['key'] not in ('Accept', 'Content-Type'):
                    extra['HTTP_' + header['key'].upper().replace('-', '_')] = reemplazar(header['value'])
            antes = conteos()
            intentos_antes = IntentoAcceso.objects.count()
            response = getattr(self.client, req['method'].lower())(
                url, json.loads(raw) if raw else None, format='json', **extra,
            )
            self.assertEqual(response.status_code, esperado, (item['name'], getattr(response, 'data', None)))
            if hasattr(response, 'data'):
                datos = response.data
            elif 'json' in response.get('Content-Type', ''):
                datos = response.json()
            else:
                datos = {}  # Por ejemplo, el PNG del QR.
            # El historial nunca disminuye, y un rechazo no lo modifica.
            self.assertGreaterEqual(IntentoAcceso.objects.count(), intentos_antes, item['name'])
            if esperado >= 400:
                self.assertEqual(conteos(), antes, f'{item["name"]}: un rechazo modificó la BD')
                self.assertEqual(IntentoAcceso.objects.count(), intentos_antes, item['name'])
            for linea in item['event'][0]['script']['exec']:
                for variable, ruta in GUARDAR.findall(linea):
                    variables[variable] = extraer(datos, ruta)
                for variable, terreno, nombre in BUSCAR_PUNTO.findall(linea):
                    variables[variable] = next(p['id'] for p in datos['results']
                                               if (p['terreno_nombre'], p['nombre']) == (terreno, nombre))
                for ruta, valor in AFIRMAR.findall(linea):
                    self.assertEqual(extraer(datos, ruta), json.loads(valor), (item['name'], ruta))
            self.comprobar(item['name'].split(' - ')[0], datos, variables)

        self.assertEqual(total, 185)
        # La colección limpia lo que crea: quedan exactamente los datos de seed_demo. Solo crecen el historial
        # y las invitaciones. Intentos: 5 por móvil (carpeta 9: 4 en la ruta oficial y 1 en el alias), 5 por UID
        # (carpeta 15), 6 de las pruebas obligatorias (carpeta 17) y 5 canjes QR (carpeta 18).
        self.assertEqual(conteos(), inicial)
        self.assertEqual(IntentoAcceso.objects.count(), intentos_iniciales + 21)
        self.assertEqual(IntentoAcceso.objects.filter(medio='uid').count(), 7)
        self.assertEqual(Invitacion.objects.count(), invitaciones_iniciales + 3)
        # El predeterminado de TER-001 vuelve a 30, y ningún código quedó en el historial.
        self.assertEqual(Terreno.objects.get(codigo='TER-001').duracion_invitacion_minutos, 30)
        historial = str(list(IntentoAcceso.objects.values_list()))
        self.assertFalse([c for c in Invitacion.objects.values_list('codigo', flat=True) if c in historial])
        self.assertFalse(Persona.objects.filter(codigo='PER-PRUEBA').exists())

    def test_colecciones_sin_credenciales(self):
        """Ninguna colección guarda contraseñas ni tokens: los logins usan variables vacías."""
        for ruta in (COLECCION, PRESENTACION):
            texto = ruta.read_text(encoding='utf-8')
            coleccion = json.loads(texto)
            variables = {v['key']: v['value'] for v in coleccion['variable']}
            self.assertNotIn(CLAVE_DEMO, texto, ruta.name)
            self.assertNotIn('eyJ', texto, ruta.name)
            self.assertEqual(variables['base_url'], 'http://127.0.0.1:8000', ruta.name)
            for nombre in ('usuario', 'clave_demo', 'clave_dispositivo'):
                self.assertEqual(variables[nombre], '', (ruta.name, nombre))
            for nombre, valor in variables.items():
                # Tokens, códigos QR e ids de invitaciones se llenan al ejecutar: en el archivo van vacíos.
                if nombre.startswith(('access', 'refresh', 'codigo', 'invitacion')):
                    self.assertEqual(valor, '', (ruta.name, nombre))
            for item in peticiones(coleccion['item']):
                raw = item['request'].get('body', {}).get('raw', '')
                if '"password"' in raw:
                    # Solo la variable o la clave errónea a propósito del paso 04.
                    self.assertIn(json.loads(raw)['password'], ('{{clave_demo}}', 'incorrecta'),
                                  (ruta.name, item['name']))

    def comprobar(self, numero, datos, v):
        """Verificaciones de lo que quedó guardado en los pasos clave."""
        # Todos los listados vienen paginados: sus registros están en results.
        lista = datos.get('results') if isinstance(datos, dict) else None
        if numero == '01':
            self.assertIn('refresh', datos)
            self.access_login = datos['access']
        elif numero == '02':
            self.assertNotEqual(datos['access'], self.access_login)
        elif numero == '09':
            self.assertEqual([p['codigo'] for p in lista], ['PER-001'])
        elif numero == '11':
            self.assertEqual([p['codigo'] for p in lista], ['PER-002'])
        elif numero == '15':
            self.assertEqual(Persona.objects.get(pk=v['persona_id']).nombres, 'Camila')
        elif numero == '20':
            self.assertEqual(datos['administrador'], v['persona_id'])
            self.assertEqual(datos['administrador_nombre'], 'Camila Perez')
        elif numero == '22':
            terreno = Terreno.objects.get(pk=v['terreno_id'])
            self.assertEqual((terreno.nombre, terreno.direccion), ('Conjunto actualizado', 'Pasaje Ficticio 501'))
        elif numero == '25':
            self.assertEqual(Terreno.objects.get(pk=v['terreno_id']).administrador_id, v['ana_persona_id'])
        elif numero == '26':
            # El filtro devuelve solo Casa 1 de TER-001, sin depender del orden de cargar_demo.
            self.assertEqual([(d['identificador'], d['terreno_nombre']) for d in lista],
                             [('Casa 1', 'Conjunto Los Aromos')])
        elif numero == '29':
            self.assertEqual([d['id'] for d in lista], [v['vivienda_id']])
        elif numero == '32':
            vivienda = Vivienda.objects.get(pk=v['vivienda_id'])
            self.assertEqual((vivienda.identificador, vivienda.tipo), ('Casa A1', 'DEPARTAMENTO'))
        elif numero == '36':
            self.assertEqual(PuntoAcceso.objects.get(pk=v['punto_vivienda_id']).vivienda_id, v['vivienda_id'])
        elif numero == '37':
            self.assertIn('vivienda', datos)
        elif numero == '41':
            self.assertFalse(PuntoAcceso.objects.get(pk=v['punto_id']).activo)
        elif numero == '43':
            self.assertTrue(ParticipacionVivienda.objects.filter(
                persona_id=v['persona_id'], vivienda_id=v['vivienda_demo_id'], rol='ARRENDATARIO', activa=True,
            ).exists())
        elif numero == '44':
            self.assertTrue(ParticipacionVivienda.objects.filter(
                persona_id=v['persona_id'], vivienda_id=v['vivienda_id'], rol='CONVIVIENTE', activa=True,
            ).exists())
        elif numero == '49':
            self.assertEqual(sorted(p['rol'] for p in lista),
                             ['ARRENDATARIO', 'ARRENDATARIO', 'CONVIVIENTE', 'PROPIETARIO_ADMIN'])
        elif numero == '50':
            self.assertIn('PROPIETARIO_ADMIN', datos['detail'])
            self.assertTrue(ParticipacionVivienda.objects.filter(
                persona_id=v['diego_persona_id'], vivienda_id=v['vivienda_demo_id'], rol='PROPIETARIO_ADMIN',
                activa=True,
            ).exists())
        elif numero == '55':
            self.assertIn('administrador', datos['detail'])
            self.assertEqual(Terreno.objects.get(pk=v['terreno_id']).administrador_id, v['ana_persona_id'])
        elif numero == '56':
            self.assertEqual((datos['count'], lista), (0, []))
        elif numero == '59':
            # CASCADE: no quedan participaciones de la persona de prueba.
            self.assertFalse(ParticipacionVivienda.objects.filter(persona_id=v['persona_id']).exists())
        elif numero == '69':
            for variable, nombre in [('punto_principal_id', 'Porton principal'),
                                     ('punto_peatonal_id', 'Puerta peatonal'),
                                     ('punto_servicio_id', 'Porton de servicio')]:
                self.assertEqual(PuntoAcceso.objects.get(pk=v[variable]).nombre, nombre)
        elif numero in ('70', '71', '72', '73', '80'):
            # Lo guardado coincide con la respuesta y con quien hizo la petición, por móvil (también el alias).
            intento = IntentoAcceso.objects.get(pk=datos['id'])
            persona = 'tomas' if numero in ('72', '80') else 'diego'
            self.assertEqual(
                (intento.persona.usuario.username, intento.punto_acceso_id, intento.resultado, intento.motivo,
                 intento.medio, intento.contexto_proximidad),
                (persona, datos['acceso'], datos['resultado'], datos['motivo'], 'movil', 'simulada'),
            )
            self.assertEqual(datos['motivo_descripcion'], intento.get_motivo_display())
        elif numero == '81':
            self.assertIn('Campos no permitidos: uid', datos['detail'])
        elif numero in ('76', '77'):
            self.assertIn('Estos campos los calcula el servidor', datos['detail'])
        elif numero == '82':
            propios = IntentoAcceso.objects.filter(persona_id=v['diego_persona_id']).count()
            self.assertEqual(datos['count'], propios)
            self.assertTrue(all(i['persona'] == v['diego_persona_id'] for i in datos['results']))
        elif numero == '83':
            self.assertEqual((datos['count'], datos['results']), (0, []))
        elif numero == '84':
            ana = Persona.objects.get(pk=v['ana_persona_id'])
            esperados = IntentoAcceso.objects.filter(punto_acceso__terreno__administrador=ana, resultado='DENEGADO')
            self.assertEqual(datos['count'], esperados.count())
            self.assertGreater(datos['count'], 0)
            self.assertTrue(all(i['resultado'] == 'DENEGADO' for i in datos['results']))
        elif numero == '85':
            self.assertGreater(datos['count'], 0)
            self.assertTrue(all(i['acceso'] == v['punto_principal_id'] for i in datos['results']))
        elif numero == '86':
            # Días completos en hora de Chile: del 2 de noviembre a las 00:00 al 4 de noviembre sin incluir.
            desde = datetime(2026, 11, 2, tzinfo=ZONA_HISTORIAL)
            esperados = IntentoAcceso.objects.filter(
                punto_acceso__terreno__administrador_id=v['ana_persona_id'],
                fecha_hora__gte=desde, fecha_hora__lt=desde + timedelta(days=2),
            )
            self.assertEqual(datos['count'], esperados.count())
            self.assertGreaterEqual(datos['count'], 6)  # Al menos el historial base de cargar_demo.
        elif numero == '87':
            self.assertEqual(len(datos['results']), 10)
            self.assertGreater(datos['count'], 10)
            self.assertIsNotNone(datos['next'])
        elif numero == '88':
            self.assertEqual(len(datos['results']), min(10, datos['count'] - 10))
            self.assertIsNotNone(datos['previous'])
        elif numero in ('91', '92'):
            intento = IntentoAcceso.objects.get(pk=v['intento_diego_id'])
            self.assertEqual((intento.resultado, intento.motivo), ('PERMITIDO', 'AUTORIZADO'))
        elif numero == '94':
            propias = sorted(a['punto_acceso_nombre'] for a in lista if a['persona'] == v['diego_persona_id'])
            self.assertEqual(propias, ['Porton de servicio', 'Porton principal', 'Puerta Casa 1'])
            self.assertTrue(all(a['vigente'] for a in lista))
        elif numero == '97':
            esperados = TrabajadorTerreno.objects.filter(terreno__administrador_id=v['ana_persona_id'])
            self.assertEqual([t['id'] for t in lista], list(esperados.order_by('id').values_list('id', flat=True)))
            self.assertIn('Tomas Muñoz', [t['persona_nombre'] for t in lista])
        elif numero == '98':
            terrenos_ana = set(Terreno.objects.filter(administrador_id=v['ana_persona_id'])
                               .values_list('pk', flat=True))
            esperadas = AutorizacionAcceso.objects.filter(punto_acceso__terreno__in=terrenos_ana)
            self.assertEqual(datos['count'], esperadas.count())
            self.assertTrue({a['terreno'] for a in lista} <= terrenos_ana)
        elif numero == '99':
            esperados = AutorizacionAcceso.objects.filter(punto_acceso_id=v['punto_principal_id'])
            self.assertEqual(sorted(a['persona'] for a in lista),
                             sorted(esperados.values_list('persona_id', flat=True)))
            self.assertTrue({v['diego_persona_id'], Persona.objects.get(codigo='PER-006').pk}
                            <= {a['persona'] for a in lista})
        elif numero == '103':
            self.assertEqual(datos['count'], Credencial.objects.filter(estado='ACTIVA').count())
        elif numero in ('105', '106'):
            self.assertTrue(Credencial.objects.filter(pk=v['credencial_diego_id'], uid='RFID-0002').exists())
        elif numero in ('109', '117'):
            self.assertEqual((datos['count'], lista), (0, []))  # Los filtros no amplían el alcance.
        elif numero == '111':
            self.assertEqual([t['codigo'] for t in lista], ['TER-001', 'TER-002'])
        elif numero in ('110', '112', '114', '118'):
            self.assertEqual(len(datos), 1, datos)  # El 400 nombra el campo inválido.
        elif numero == '119':
            self.assertEqual(datos['count'], Persona.objects.count())
            self.pagina_1 = {x['id'] for x in datos['results']}
        elif numero == '120':
            self.assertFalse(self.pagina_1 & {x['id'] for x in datos['results']})  # Sin repetir.
        elif numero == '121':
            self.assertEqual(datos['count'], PuntoAcceso.objects.count())
        elif numero == '123':
            self.assertEqual(datos['count'], Persona.objects.filter(
                Q(nombres__icontains='rojas') | Q(apellidos__icontains='rojas')).count())
        elif numero == '113':
            self.assertEqual([(p['persona'], p['rol']) for p in lista], [(v['diego_persona_id'], 'PROPIETARIO_ADMIN')])
        elif numero in ('124', '125'):
            # Primera página del orden documentado: nombre y, como desempate, id con el mismo signo.
            signo = '' if numero == '124' else '-'
            esperado = Terreno.objects.order_by(signo + 'nombre', signo + 'id').values_list('id', flat=True)[:10]
            self.assertEqual([t['id'] for t in lista], list(esperado))
        elif numero == '126':
            esperado = Persona.objects.order_by('apellidos', 'id').values_list('id', flat=True)[5:10]
            self.assertEqual([p['id'] for p in lista], list(esperado))
        elif numero == '127':
            propios = IntentoAcceso.objects.filter(persona_id=v['diego_persona_id']).order_by('fecha_hora', 'id')
            self.assertEqual([i['id'] for i in lista], list(propios.values_list('id', flat=True)[:10]))
        elif numero == '128':
            self.assertIn('Campo no permitido', str(datos['ordering']))
        elif numero == '144':
            self.assertEqual(datos['count'], PuntoAcceso.objects.filter(terreno__codigo='TER-001').count())
        elif numero == '145':
            # El historial completo de TER-001 (de cualquier persona y medio), no solo el de Olga.
            self.assertEqual(datos['count'], IntentoAcceso.objects.filter(punto_acceso__terreno__codigo='TER-001').count())
        elif numero == '146':
            ter = Terreno.objects.get(codigo='TER-001')
            vinculadas = Persona.objects.filter(
                Q(terrenos_administrados=ter) | Q(participaciones__vivienda__terreno=ter, participaciones__activa=True)
                | Q(trabajos__terreno=ter, trabajos__activo=True) | Q(operaciones__terreno=ter, operaciones__activo=True)
            ).distinct()
            self.assertEqual(datos['count'], vinculadas.count())
            self.assertIn('PER-007', [p['codigo'] for p in lista])
        elif numero in ('155', '171'):
            # PERMITIDO por QR: la invitación quedó UTILIZADA y el intento no tiene persona, sí invitado y solicitante.
            intento = IntentoAcceso.objects.get(pk=datos['intento_id'])
            self.assertEqual((intento.medio, intento.persona, intento.invitacion.estado, intento.solicitante.codigo),
                             ('qr', None, 'UTILIZADA', 'PER-002'))
        elif numero == '161':
            registro = RegistroDuracion.objects.get(pk=datos['registro']['id'])
            self.assertEqual((registro.usuario.username, registro.invitacion, registro.valor_anterior, registro.valor_nuevo),
                             ('ana', None, 30, 45))
        elif numero == '164':
            invitacion = Invitacion.objects.get(pk=v['invitacion_id'])
            self.assertEqual((invitacion.codigo, invitacion.duracion_minutos), (v['codigo_qr'], 60))
            self.assertEqual(invitacion.vence_en, invitacion.emitida_en + timedelta(minutes=60))
        elif numero == '170':
            self.assertEqual(Invitacion.objects.get(pk=v['invitacion_id']).estado, 'VIGENTE')  # No se consumió.
        elif numero == '183':
            self.assertGreaterEqual(datos['count'], 4)
        elif numero in ('147', '148', '149'):
            self.assertTrue(OperadorTerreno.objects.filter(persona__usuario__username='olga', activo=True).exists())
            self.assertEqual(Terreno.objects.get(codigo='TER-001').nombre, 'Conjunto Los Aromos')


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class AutenticacionJWTTests(APITestCase):
    def setUp(self):
        get_user_model().objects.create_user('ana', password='Demo1234!')

    def login(self):
        return self.client.post('/api/token/', {'username': 'ana', 'password': 'Demo1234!'}, format='json')

    def test_sin_token_responde_401_y_no_guarda(self):
        for url in ('/api/personas/', '/api/terrenos/', '/api/viviendas/', '/api/puntos-acceso/'):
            self.assertEqual(self.client.get(url).status_code, 401, url)
        response = self.client.post('/api/personas/', {
            'codigo': 'A', 'nombres': 'Ana', 'apellidos': 'Rojas', 'email': 'a@example.com',
        }, format='json')
        self.assertEqual(response.status_code, 401)
        self.assertFalse(Persona.objects.exists())

    def test_token_invalido_responde_401(self):
        response = self.client.get('/api/personas/', HTTP_AUTHORIZATION='Bearer token-falso')
        self.assertEqual(response.status_code, 401)

    def test_login_entrega_access_y_refresh(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        protegida = self.client.get('/api/personas/', HTTP_AUTHORIZATION=f'Bearer {response.data["access"]}')
        self.assertEqual(protegida.status_code, 200)

    def test_refresh_entrega_un_access_nuevo_que_funciona(self):
        tokens = self.login().data
        response = self.client.post('/api/token/refresh/', {'refresh': tokens['refresh']}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.data['access'], tokens['access'])
        protegida = self.client.get('/api/terrenos/', HTTP_AUTHORIZATION=f'Bearer {response.data["access"]}')
        self.assertEqual(protegida.status_code, 200)

    def test_login_y_refresh_invalidos_responden_401(self):
        response = self.client.post('/api/token/', {'username': 'ana', 'password': 'otra'}, format='json')
        self.assertEqual(response.status_code, 401)
        self.assertNotIn('access', response.data)
        response = self.client.post('/api/token/refresh/', {'refresh': 'no-es-un-token'}, format='json')
        self.assertEqual(response.status_code, 401)


class PersonasStaffTests(APITestCase):
    def setUp(self):
        # El staff tiene acceso completo al CRUD de personas y terrenos.
        self.client.force_authenticate(get_user_model().objects.create_user('staff', is_staff=True))

    def test_reasignacion_permite_eliminar_administrador_anterior(self):
        ana = Persona.objects.create(codigo='A', nombres='Ana', apellidos='Rojas', email='a@example.com')
        diego = Persona.objects.create(codigo='B', nombres='Diego', apellidos='Soto', email='b@example.com')
        terreno = Terreno.objects.create(codigo='T', nombre='Prueba', direccion='Calle 1', administrador=ana)
        self.assertEqual(self.client.delete(f'/api/personas/{ana.pk}/').status_code, 409)
        response = self.client.patch(f'/api/terrenos/{terreno.pk}/', {'administrador': diego.pk}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.delete(f'/api/personas/{ana.pk}/').status_code, 204)
        terreno.refresh_from_db()
        self.assertEqual(terreno.administrador_id, diego.pk)

    def test_campos_obligatorios_y_unicidad_email(self):
        persona = {'codigo': 'A', 'nombres': 'Ana', 'apellidos': 'Rojas', 'email': 'a@example.com'}
        self.assertEqual(self.client.post('/api/personas/', persona, format='json').status_code, 201)
        response = self.client.post('/api/personas/', {**persona, 'codigo': 'B'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('email', response.data)
        response = self.client.post('/api/personas/', {'codigo': 'C'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('nombres', response.data)
        self.assertEqual(self.client.post('/api/terrenos/', {
            'codigo': 'T', 'nombre': 'Terreno', 'direccion': 'Calle',
        }, format='json').status_code, 400)

    def test_put_exige_campos_completos_y_patch_es_parcial(self):
        persona = Persona.objects.create(codigo='A', nombres='Ana', apellidos='Rojas', email='a@example.com')
        url = f'/api/personas/{persona.pk}/'
        self.assertEqual(self.client.put(url, {'nombres': 'Cambio'}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(url, {'nombres': 'Cambio'}, format='json').status_code, 200)
        persona.refresh_from_db()
        self.assertEqual(persona.nombres, 'Cambio')
        self.assertEqual(persona.email, 'a@example.com')

    @override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
    def test_datos_demo_no_se_duplican_y_cubren_los_escenarios(self):
        call_command('cargar_demo', verbosity=0)
        call_command('cargar_demo', verbosity=0)
        self.assertEqual(Persona.objects.count(), 7)
        self.assertEqual(Terreno.objects.count(), 3)
        self.assertEqual(Vivienda.objects.count(), 3)
        self.assertEqual(ParticipacionVivienda.objects.count(), 5)
        self.assertEqual(PuntoAcceso.objects.count(), 5)
        self.assertEqual(TrabajadorTerreno.objects.count(), 1)
        self.assertEqual(AutorizacionAcceso.objects.count(), 4)
        self.assertEqual(IntentoAcceso.objects.count(), 16)
        self.assertEqual(Credencial.objects.filter(estado='ACTIVA').count(), 6)
        # Cuentas con contraseña de demo, vinculadas a su persona (salvo staff).
        for username in ('staff', 'ana', 'diego', 'sofia', 'tomas', 'olga'):
            self.assertTrue(get_user_model().objects.get(username=username).check_password(CLAVE_DEMO))
        self.assertTrue(get_user_model().objects.get(username='staff').is_staff)
        self.assertEqual(Persona.objects.get(usuario__username='sofia').participaciones.count(), 0)
        # Ana administra dos terrenos.
        ana = Persona.objects.get(codigo='PER-001')
        self.assertEqual(ana.terrenos_administrados.count(), 2)
        # Carla tiene viviendas en dos terrenos: propietaria en uno y arrendataria en otro.
        carla = Persona.objects.get(codigo='PER-003')
        roles = {p.vivienda.terreno.codigo: p.rol for p in carla.participaciones.select_related('vivienda__terreno')}
        self.assertEqual(roles, {'TER-001': 'ARRENDATARIO', 'TER-003': 'PROPIETARIO'})
        # Casa 1: propietario administrador con un arrendatario y un conviviente.
        casa1 = Vivienda.objects.get(terreno__codigo='TER-001', identificador='Casa 1')
        self.assertEqual(sorted(casa1.participaciones.values_list('rol', flat=True)),
                         ['ARRENDATARIO', 'CONVIVIENTE', 'PROPIETARIO_ADMIN'])
        # Accesos comunes, uno ligado a una vivienda y uno inactivo.
        self.assertEqual(PuntoAcceso.objects.filter(vivienda__isnull=True).count(), 4)
        self.assertEqual(PuntoAcceso.objects.get(vivienda=casa1).nombre, 'Puerta Casa 1')
        self.assertEqual(list(PuntoAcceso.objects.filter(activo=False).values_list('nombre', flat=True)),
                         ['Porton de servicio'])

        # Control de accesos: cada caso da el resultado esperado con la regla de la API.
        ahora = timezone.now()
        punto = lambda nombre: PuntoAcceso.objects.get(terreno__codigo='TER-001', nombre=nombre)
        diego = Persona.objects.get(usuario__username='diego')
        tomas = Persona.objects.get(usuario__username='tomas')
        sofia = Persona.objects.get(usuario__username='sofia')
        casos = [
            (diego, 'Porton principal', ('PERMITIDO', 'AUTORIZADO')),
            (diego, 'Puerta Casa 1', ('PERMITIDO', 'AUTORIZADO')),
            (diego, 'Puerta peatonal', ('DENEGADO', 'SIN_AUTORIZACION')),
            (diego, 'Porton de servicio', ('DENEGADO', 'ACCESO_INACTIVO')),
            (tomas, 'Porton principal', ('PERMITIDO', 'AUTORIZADO')),
            (sofia, 'Porton principal', ('DENEGADO', 'SIN_AUTORIZACION')),
        ]
        for persona, nombre, esperado in casos:
            self.assertEqual(decidir_acceso(persona, punto(nombre), ahora), esperado, (persona, nombre))
        # Tomas trabaja en TER-001 sin vivienda; Sofia no tiene autorizaciones.
        self.assertEqual(list(tomas.trabajos.values_list('terreno__codigo', 'funcion')), [('TER-001', 'Conserje')])
        self.assertFalse(tomas.participaciones.exists())
        self.assertFalse(sofia.autorizaciones.exists())
        # Historial base: más de 10 intentos de Diego y todos coherentes con la regla.
        self.assertEqual(diego.intentos.count(), 12)
        for intento in IntentoAcceso.objects.all():
            self.assertEqual((intento.resultado, intento.motivo),
                             decidir_acceso(intento.persona, intento.punto_acceso, intento.fecha_hora))

    @override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
    def test_cargar_demo_restablece_los_casos_sin_autorizacion(self):
        call_command('cargar_demo', verbosity=0)
        diego = Persona.objects.get(usuario__username='diego')
        sofia = Persona.objects.get(usuario__username='sofia')
        peatonal = PuntoAcceso.objects.get(terreno__codigo='TER-001', nombre='Puerta peatonal')
        AutorizacionAcceso.objects.create(persona=diego, punto_acceso=peatonal)
        AutorizacionAcceso.objects.create(persona=sofia, punto_acceso=peatonal)
        call_command('cargar_demo', verbosity=0)
        self.assertFalse(AutorizacionAcceso.objects.filter(punto_acceso=peatonal).exists())


class BorrarPropietarioAdminTests(APITestCase):
    """Borrar una persona no puede dejar una vivienda sin PROPIETARIO_ADMIN activo."""

    def setUp(self):
        self.e = crear_escenario()
        self.staff = cliente(self.e.u_staff)
        # Gabriel no administra terrenos: el 409 solo puede venir de la regla de participaciones.
        self.gabriel = Persona.objects.create(codigo='P-GABRIEL', nombres='Gabriel', apellidos='Mora',
                                              email='gabriel@example.com')
        ParticipacionVivienda.objects.create(persona=self.gabriel, vivienda=self.e.v3, rol='PROPIETARIO_ADMIN')
        ParticipacionVivienda.objects.create(persona=self.gabriel, vivienda=self.e.v1, rol='CONVIVIENTE')

    def test_unico_propietario_admin_responde_409_sin_cambios(self):
        antes = (Persona.objects.count(), ParticipacionVivienda.objects.count())
        response = self.staff.delete(f'/api/personas/{self.gabriel.pk}/')
        self.assertEqual(response.status_code, 409)
        self.assertIn('PROPIETARIO_ADMIN', response.data['detail'])
        self.assertIn('Depto 101', response.data['detail'])
        self.assertEqual((Persona.objects.count(), ParticipacionVivienda.objects.count()), antes)
        self.assertTrue(self.gabriel.participaciones.filter(vivienda=self.e.v3, activa=True).exists())

    def test_con_otro_propietario_admin_activo_se_elimina_en_cascada(self):
        ParticipacionVivienda.objects.create(persona=self.e.carla, vivienda=self.e.v3, rol='PROPIETARIO_ADMIN')
        response = self.staff.delete(f'/api/personas/{self.gabriel.pk}/')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Persona.objects.filter(pk=self.gabriel.pk).exists())
        self.assertFalse(ParticipacionVivienda.objects.filter(persona_id=self.gabriel.pk).exists())
        self.assertTrue(ParticipacionVivienda.objects.filter(persona=self.e.carla, vivienda=self.e.v3).exists())

    def test_otro_propietario_admin_inactivo_no_cuenta(self):
        ParticipacionVivienda.objects.create(persona=self.e.carla, vivienda=self.e.v3, rol='PROPIETARIO_ADMIN',
                                             activa=False)
        self.assertEqual(self.staff.delete(f'/api/personas/{self.gabriel.pk}/').status_code, 409)
        self.assertTrue(Persona.objects.filter(pk=self.gabriel.pk).exists())

    def test_participacion_propietario_admin_inactiva_no_bloquea(self):
        self.gabriel.participaciones.filter(vivienda=self.e.v3).update(activa=False)
        self.assertEqual(self.staff.delete(f'/api/personas/{self.gabriel.pk}/').status_code, 204)


class AlcancePersonasTests(APITestCase):
    def setUp(self):
        self.e = crear_escenario()

    def test_usuario_normal_lista_y_edita_solo_su_persona(self):
        ana = cliente(self.e.u_ana)
        self.assertEqual(ids(ana.get('/api/personas/')), [self.e.ana.pk])
        response = ana.patch(f'/api/personas/{self.e.ana.pk}/', {'nombres': 'Ana Maria'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.e.ana.refresh_from_db()
        self.assertEqual(self.e.ana.nombres, 'Ana Maria')

    def test_editar_o_ver_otra_persona_responde_403(self):
        ana = cliente(self.e.u_ana)
        self.assertEqual(ana.get(f'/api/personas/{self.e.diego.pk}/').status_code, 403)
        response = ana.patch(f'/api/personas/{self.e.diego.pk}/', {'nombres': 'Cambio'}, format='json')
        self.assertEqual(response.status_code, 403)
        self.e.diego.refresh_from_db()
        self.assertEqual(self.e.diego.nombres, 'Diego')

    def test_crear_y_eliminar_personas_solo_staff(self):
        ana = cliente(self.e.u_ana)
        antes = Persona.objects.count()
        nueva = {'codigo': 'N', 'nombres': 'Nueva', 'apellidos': 'Persona', 'email': 'n@example.com'}
        self.assertEqual(ana.post('/api/personas/', nueva, format='json').status_code, 403)
        self.assertEqual(ana.delete(f'/api/personas/{self.e.sofia.pk}/').status_code, 403)
        self.assertEqual(Persona.objects.count(), antes)
        staff = cliente(self.e.u_staff)
        self.assertEqual(staff.post('/api/personas/', nueva, format='json').status_code, 201)
        self.assertEqual(staff.get('/api/personas/').data['count'], antes + 1)

    def test_usuario_sin_persona_ve_listados_vacios_y_no_escribe(self):
        sin_persona = cliente(self.e.u_sin_persona)
        for url in ('/api/personas/', '/api/terrenos/', '/api/viviendas/', '/api/puntos-acceso/'):
            response = sin_persona.get(url)
            self.assertEqual((response.status_code, response.data['count'], resultados(response)), (200, 0, []), url)
        self.assertEqual(sin_persona.patch(f'/api/personas/{self.e.ana.pk}/', {'nombres': 'Cambio'},
                                           format='json').status_code, 403)
        self.assertEqual(sin_persona.patch(f'/api/terrenos/{self.e.t1.pk}/', {'nombre': 'Nuevo'},
                                           format='json').status_code, 403)
        self.assertEqual(sin_persona.post('/api/viviendas/', {
            'terreno': self.e.t1.pk, 'identificador': 'Casa nueva', 'tipo': 'CASA',
        }, format='json').status_code, 403)
        self.assertEqual(sin_persona.post('/api/puntos-acceso/', {
            'terreno': self.e.t1.pk, 'nombre': 'Porton nuevo', 'tipo': 'PUERTA',
        }, format='json').status_code, 403)
        self.assertEqual(Vivienda.objects.count(), 2)
        self.assertEqual(PuntoAcceso.objects.count(), 3)
