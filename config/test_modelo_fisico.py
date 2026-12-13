r"""El modelo físico MySQL (er/modelo_fisico_mysql.sql) debe estar al día con los modelos.

Si esta prueba falla, se cambió un modelo sin regenerar el script:
    .\.venv\Scripts\python.exe scripts\generar_ddl_mysql.py
"""
import importlib.util
from pathlib import Path
from django.conf import settings
from django.test import SimpleTestCase

SCRIPT = Path(settings.BASE_DIR) / 'scripts' / 'generar_ddl_mysql.py'


def cargar_generador():
    spec = importlib.util.spec_from_file_location('generar_ddl_mysql', SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class ModeloFisicoTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.generador = cargar_generador()
        cls.sql, cls.tablas, cls.fks, cls.unicas = cls.generador.generar()

    def test_el_archivo_esta_al_dia_con_los_modelos(self):
        # Sin importar CRLF/LF: git en Windows puede convertir los finales de línea al hacer checkout.
        guardado = self.generador.SALIDA.read_bytes().decode('utf-8').replace('\r\n', '\n')
        self.assertEqual(guardado, self.sql, 'Regenerar con scripts/generar_ddl_mysql.py')

    def test_incluye_el_dominio_y_auth_user_sin_tablas_internas(self):
        self.assertEqual(self.tablas, 14)
        for tabla in ('auth_user', 'personas_persona', 'accesos_invitacion', 'accesos_registroduracion'):
            self.assertIn(f'CREATE TABLE `{tabla}`', self.sql)
        for interna in ('django_session', 'django_content_type', 'auth_permission', 'auth_group',
                        'django_admin_log', 'django_migrations'):
            self.assertNotIn(f'`{interna}`', self.sql)

    def test_on_delete_y_comentarios_salen_del_modelo(self):
        self.assertIn('REFERENCES `auth_user` (`id`) ON DELETE SET NULL', self.sql)  # Persona.usuario
        self.assertIn("COMMENT 'ACTIVA|BLOQUEADA|REVOCADA'", self.sql)
        self.assertIn("COMMENT '1 a 1440'", self.sql)
        self.assertIn('UNIQUE KEY `trabajador_unico_por_terreno` (`persona_id`, `terreno_id`)', self.sql)
        self.assertEqual(self.sql.count('FOREIGN KEY ('), self.fks)
