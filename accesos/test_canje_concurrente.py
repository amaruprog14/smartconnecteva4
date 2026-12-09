"""Dos canjes simultáneos del mismo código: exactamente uno PERMITIDO y una sola invitación UTILIZADA.

El canje consume la invitación con un UPDATE condicional (estado=VIGENTE y vence_en > ahora) en
la misma transacción que registra el intento. Solo una de las dos transacciones puede cambiar la
fila; la otra ve 0 filas actualizadas, vuelve a leer y responde INVITACION_UTILIZADA.

La prueba manual contra un servidor está en scripts/canje_concurrente.py (README, sección 10).
"""
import threading
from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone
from accesos.invitaciones import canjear_invitacion, registrar_canje
from accesos.models import IntentoAcceso, Invitacion
from config.pruebas import agregar_control_accesos, crear_escenario


class CanjeConcurrenteTests(TransactionTestCase):
    def setUp(self):
        self.e = agregar_control_accesos(crear_escenario())
        self.invitacion = Invitacion.objects.create(solicitante=self.e.diego, nombre_invitado='Juan Perez',
                                                    punto_acceso=self.e.p1, duracion_minutos=30)

    def assertUnSoloExito(self, resultados):
        self.assertEqual(sorted(resultados), ['DENEGADO', 'PERMITIDO'])
        self.assertEqual(Invitacion.objects.filter(estado='UTILIZADA').count(), 1)
        motivos = sorted(IntentoAcceso.objects.values_list('motivo', flat=True))
        self.assertEqual(motivos, ['INVITACION_UTILIZADA', 'INVITACION_VIGENTE'])

    def test_dos_hilos_canjean_el_mismo_codigo(self):
        """Dos hilos, cada uno con su conexión, salen juntos de una barrera y canjean el mismo código."""
        barrera = threading.Barrier(2)
        resultados, errores = [], []
        datos = {'codigo_qr': self.invitacion.codigo, 'acceso': self.e.p1.pk}

        def canjear():
            try:
                barrera.wait(timeout=10)
                resultados.append(canjear_invitacion(dict(datos)).resultado)
            except Exception as error:  # Se informa abajo: un hilo no puede fallar la prueba directamente.
                errores.append(repr(error))
            finally:
                connection.close()

        hilos = [threading.Thread(target=canjear) for _ in range(2)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join(timeout=30)
        self.assertEqual(errores, [])
        self.assertUnSoloExito(resultados)

    def test_segundo_canje_con_el_objeto_ya_leido(self):
        """La carrera sin hilos: las dos llamadas leyeron la invitación VIGENTE antes de que la otra la consumiera."""
        ahora = timezone.now()
        primera_lectura = Invitacion.objects.get(pk=self.invitacion.pk)
        segunda_lectura = Invitacion.objects.get(pk=self.invitacion.pk)  # Desactualizada tras el primer canje.
        primero = registrar_canje(primera_lectura, self.e.p1, ahora)
        self.assertEqual(segunda_lectura.estado, 'VIGENTE')
        segundo = registrar_canje(segunda_lectura, self.e.p1, ahora)
        self.assertUnSoloExito([primero.resultado, segundo.resultado])
        self.assertEqual(segundo.motivo, 'INVITACION_UTILIZADA')
