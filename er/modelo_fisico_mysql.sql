-- Modelo físico de SmartConnect para MySQL 8 (InnoDB, utf8mb4).
-- GENERADO por scripts/generar_ddl_mysql.py desde los modelos de Django: no editar a mano.
-- Para regenerarlo: .\.venv\Scripts\python.exe scripts\generar_ddl_mysql.py
-- ON DELETE refleja on_delete del modelo; en Django la integridad la aplica también el ORM.
-- 14 tablas, 26 FOREIGN KEY y 14 UNIQUE.

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- auth.User: usuarios
CREATE TABLE `auth_user` (
  `id` int NOT NULL AUTO_INCREMENT,
  `password` varchar(128) NOT NULL,
  `last_login` datetime(6) NULL,
  `is_superuser` bool NOT NULL,
  `username` varchar(150) NOT NULL COMMENT 'formato ^[\\w.@+-]+\\Z',
  `first_name` varchar(150) NOT NULL,
  `last_name` varchar(150) NOT NULL,
  `email` varchar(254) NOT NULL,
  `is_staff` bool NOT NULL,
  `is_active` bool NOT NULL,
  `date_joined` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `username` (`username`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- personas.Persona: personas
CREATE TABLE `personas_persona` (
  `id` int NOT NULL AUTO_INCREMENT,
  `codigo` varchar(20) NOT NULL,
  `nombres` varchar(100) NOT NULL COMMENT 'mín. 3 caracteres',
  `apellidos` varchar(100) NOT NULL COMMENT 'mín. 3 caracteres',
  `email` varchar(254) NOT NULL,
  `usuario_id` int NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `codigo` (`codigo`),
  UNIQUE KEY `email` (`email`),
  UNIQUE KEY `usuario_id` (`usuario_id`),
  CONSTRAINT `personas_persona_usuario_id_757630d6_fk_auth_user_id` FOREIGN KEY (`usuario_id`) REFERENCES `auth_user` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- accesos.Credencial: credenciales
CREATE TABLE `accesos_credencial` (
  `id` int NOT NULL AUTO_INCREMENT,
  `uid` varchar(64) NOT NULL,
  `persona_id` int NOT NULL,
  `estado` varchar(20) NOT NULL COMMENT 'ACTIVA|BLOQUEADA|REVOCADA',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uid` (`uid`),
  KEY `accesos_credencial_persona_id_bcb478be` (`persona_id`),
  CONSTRAINT `accesos_credencial_persona_id_bcb478be_fk_personas_persona_id` FOREIGN KEY (`persona_id`) REFERENCES `personas_persona` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- terrenos.Terreno: terrenos
CREATE TABLE `terrenos_terreno` (
  `id` int NOT NULL AUTO_INCREMENT,
  `codigo` varchar(20) NOT NULL,
  `nombre` varchar(100) NOT NULL COMMENT 'mín. 3 caracteres',
  `direccion` varchar(200) NOT NULL,
  `administrador_id` int NOT NULL,
  `duracion_invitacion_minutos` smallint unsigned NOT NULL COMMENT '1 a 1440' CHECK (`duracion_invitacion_minutos` >= 0),
  PRIMARY KEY (`id`),
  UNIQUE KEY `codigo` (`codigo`),
  KEY `terrenos_terreno_administrador_id_6d88d2fa` (`administrador_id`),
  CONSTRAINT `terrenos_terreno_administrador_id_6d88d2fa_fk_personas_` FOREIGN KEY (`administrador_id`) REFERENCES `personas_persona` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- terrenos.OperadorTerreno: operadores del terreno
CREATE TABLE `terrenos_operadorterreno` (
  `id` int NOT NULL AUTO_INCREMENT,
  `persona_id` int NOT NULL,
  `terreno_id` int NOT NULL,
  `activo` bool NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `operador_unico_por_terreno` (`persona_id`, `terreno_id`),
  KEY `terrenos_operadorterreno_persona_id_0a04b4ce` (`persona_id`),
  KEY `terrenos_operadorterreno_terreno_id_261c12ee` (`terreno_id`),
  CONSTRAINT `terrenos_operadorter_persona_id_0a04b4ce_fk_personas_` FOREIGN KEY (`persona_id`) REFERENCES `personas_persona` (`id`) ON DELETE CASCADE,
  CONSTRAINT `terrenos_operadorter_terreno_id_261c12ee_fk_terrenos_` FOREIGN KEY (`terreno_id`) REFERENCES `terrenos_terreno` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- terrenos.TrabajadorTerreno: trabajadores del terreno
CREATE TABLE `terrenos_trabajadorterreno` (
  `id` int NOT NULL AUTO_INCREMENT,
  `persona_id` int NOT NULL,
  `terreno_id` int NOT NULL,
  `funcion` varchar(100) NOT NULL,
  `activo` bool NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `trabajador_unico_por_terreno` (`persona_id`, `terreno_id`),
  KEY `terrenos_trabajadorterreno_persona_id_f7c5b2e3` (`persona_id`),
  KEY `terrenos_trabajadorterreno_terreno_id_8e27e4d2` (`terreno_id`),
  CONSTRAINT `terrenos_trabajadort_persona_id_f7c5b2e3_fk_personas_` FOREIGN KEY (`persona_id`) REFERENCES `personas_persona` (`id`) ON DELETE CASCADE,
  CONSTRAINT `terrenos_trabajadort_terreno_id_8e27e4d2_fk_terrenos_` FOREIGN KEY (`terreno_id`) REFERENCES `terrenos_terreno` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- viviendas.Vivienda: viviendas
CREATE TABLE `viviendas_vivienda` (
  `id` int NOT NULL AUTO_INCREMENT,
  `terreno_id` int NOT NULL,
  `identificador` varchar(50) NOT NULL COMMENT 'mín. 3 caracteres',
  `tipo` varchar(20) NOT NULL COMMENT 'CASA|DEPARTAMENTO',
  PRIMARY KEY (`id`),
  UNIQUE KEY `vivienda_unica_por_terreno` (`terreno_id`, `identificador`),
  KEY `viviendas_vivienda_terreno_id_ddcccfc0` (`terreno_id`),
  CONSTRAINT `viviendas_vivienda_terreno_id_ddcccfc0_fk_terrenos_terreno_id` FOREIGN KEY (`terreno_id`) REFERENCES `terrenos_terreno` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- accesos.PuntoAcceso: puntos de acceso
CREATE TABLE `accesos_puntoacceso` (
  `id` int NOT NULL AUTO_INCREMENT,
  `terreno_id` int NOT NULL,
  `vivienda_id` int NULL,
  `nombre` varchar(100) NOT NULL COMMENT 'mín. 3 caracteres',
  `tipo` varchar(20) NOT NULL COMMENT 'PUERTA|PORTON',
  `activo` bool NOT NULL,
  PRIMARY KEY (`id`),
  KEY `accesos_puntoacceso_terreno_id_b8b792b0` (`terreno_id`),
  KEY `accesos_puntoacceso_vivienda_id_f5cf4fd5` (`vivienda_id`),
  CONSTRAINT `accesos_puntoacceso_terreno_id_b8b792b0_fk_terrenos_terreno_id` FOREIGN KEY (`terreno_id`) REFERENCES `terrenos_terreno` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `accesos_puntoacceso_vivienda_id_f5cf4fd5_fk_viviendas` FOREIGN KEY (`vivienda_id`) REFERENCES `viviendas_vivienda` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- accesos.AutorizacionAcceso: autorizaciones de acceso
CREATE TABLE `accesos_autorizacionacceso` (
  `id` int NOT NULL AUTO_INCREMENT,
  `persona_id` int NOT NULL,
  `punto_acceso_id` int NOT NULL,
  `activa` bool NOT NULL,
  `valida_desde` datetime(6) NULL,
  `valida_hasta` datetime(6) NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `autorizacion_unica_persona_punto` (`persona_id`, `punto_acceso_id`),
  KEY `accesos_autorizacionacceso_persona_id_b32fe6b4` (`persona_id`),
  KEY `accesos_autorizacionacceso_punto_acceso_id_5ecc5798` (`punto_acceso_id`),
  CONSTRAINT `accesos_autorizacion_persona_id_b32fe6b4_fk_personas_` FOREIGN KEY (`persona_id`) REFERENCES `personas_persona` (`id`) ON DELETE CASCADE,
  CONSTRAINT `accesos_autorizacion_punto_acceso_id_5ecc5798_fk_accesos_p` FOREIGN KEY (`punto_acceso_id`) REFERENCES `accesos_puntoacceso` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- accesos.Dispositivo: dispositivos
CREATE TABLE `accesos_dispositivo` (
  `id` int NOT NULL AUTO_INCREMENT,
  `nombre` varchar(100) NOT NULL COMMENT 'mín. 3 caracteres',
  `punto_acceso_id` int NOT NULL,
  `clave_hash` varchar(64) NOT NULL,
  `mac` varchar(17) NULL COMMENT 'formato ^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$',
  `activo` bool NOT NULL,
  `creado_en` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `clave_hash` (`clave_hash`),
  UNIQUE KEY `mac` (`mac`),
  KEY `accesos_dispositivo_punto_acceso_id_f9586890` (`punto_acceso_id`),
  CONSTRAINT `accesos_dispositivo_punto_acceso_id_f9586890_fk_accesos_p` FOREIGN KEY (`punto_acceso_id`) REFERENCES `accesos_puntoacceso` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- accesos.Invitacion: invitaciones
CREATE TABLE `accesos_invitacion` (
  `id` int NOT NULL AUTO_INCREMENT,
  `solicitante_id` int NOT NULL,
  `nombre_invitado` varchar(100) NOT NULL COMMENT 'mín. 3 caracteres',
  `punto_acceso_id` int NOT NULL,
  `codigo` varchar(64) NOT NULL,
  `emitida_en` datetime(6) NOT NULL,
  `duracion_minutos` smallint unsigned NOT NULL COMMENT '1 a 1440' CHECK (`duracion_minutos` >= 0),
  `vence_en` datetime(6) NOT NULL,
  `estado` varchar(10) NOT NULL COMMENT 'VIGENTE|UTILIZADA|REVOCADA',
  `utilizada_en` datetime(6) NULL,
  `revocada_en` datetime(6) NULL,
  `revocada_por_id` int NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `codigo` (`codigo`),
  KEY `invitacion_estado_vence_idx` (`estado`, `vence_en`),
  KEY `accesos_invitacion_solicitante_id_32ab8d77` (`solicitante_id`),
  KEY `accesos_invitacion_punto_acceso_id_7648b5c9` (`punto_acceso_id`),
  KEY `accesos_invitacion_revocada_por_id_89b225b1` (`revocada_por_id`),
  CONSTRAINT `accesos_invitacion_solicitante_id_32ab8d77_fk_personas_` FOREIGN KEY (`solicitante_id`) REFERENCES `personas_persona` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `accesos_invitacion_punto_acceso_id_7648b5c9_fk_accesos_p` FOREIGN KEY (`punto_acceso_id`) REFERENCES `accesos_puntoacceso` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `accesos_invitacion_revocada_por_id_89b225b1_fk_auth_user_id` FOREIGN KEY (`revocada_por_id`) REFERENCES `auth_user` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- accesos.IntentoAcceso: intentos de acceso
CREATE TABLE `accesos_intentoacceso` (
  `id` int NOT NULL AUTO_INCREMENT,
  `persona_id` int NULL,
  `punto_acceso_id` int NOT NULL,
  `medio` varchar(10) NOT NULL COMMENT 'uid|movil|qr',
  `fecha_hora` datetime(6) NOT NULL,
  `resultado` varchar(10) NOT NULL COMMENT 'PERMITIDO|DENEGADO',
  `motivo` varchar(40) NOT NULL COMMENT 'AUTORIZADO|SIN_AUTORIZACION|AUTORIZACION_INACTIVA|AUTORIZACION_FUERA_DE_VIGENCIA|ACCESO_INACTIVO|CREDENCIAL_DESCONOCIDA|CREDENCIAL_INACTIVA|INVITACION_VIGENTE|CODIGO_DESCONOCIDO|ACCESO_INCORRECTO|INVITACION_VENCIDA|INVITACION_REVOCADA|INVITACION_UTILIZADA',
  `credencial_id` int NULL,
  `uid_recibido` varchar(64) NULL,
  `estado_dispositivo` varchar(40) NULL,
  `contexto_proximidad` varchar(100) NULL,
  `invitacion_id` int NULL,
  `invitado_nombre` varchar(100) NULL,
  `solicitante_id` int NULL,
  PRIMARY KEY (`id`),
  KEY `intento_punto_fecha_idx` (`punto_acceso_id`, `fecha_hora`),
  KEY `intento_persona_fecha_idx` (`persona_id`, `fecha_hora`),
  KEY `accesos_intentoacceso_persona_id_9d2b4bb1` (`persona_id`),
  KEY `accesos_intentoacceso_punto_acceso_id_a02607b5` (`punto_acceso_id`),
  KEY `accesos_intentoacceso_credencial_id_68bdf615` (`credencial_id`),
  KEY `accesos_intentoacceso_invitacion_id_774a8ac4` (`invitacion_id`),
  KEY `accesos_intentoacceso_solicitante_id_def2a487` (`solicitante_id`),
  CONSTRAINT `accesos_intentoacceso_persona_id_9d2b4bb1_fk_personas_persona_id` FOREIGN KEY (`persona_id`) REFERENCES `personas_persona` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `accesos_intentoacces_punto_acceso_id_a02607b5_fk_accesos_p` FOREIGN KEY (`punto_acceso_id`) REFERENCES `accesos_puntoacceso` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `accesos_intentoacces_credencial_id_68bdf615_fk_accesos_c` FOREIGN KEY (`credencial_id`) REFERENCES `accesos_credencial` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `accesos_intentoacces_invitacion_id_774a8ac4_fk_accesos_i` FOREIGN KEY (`invitacion_id`) REFERENCES `accesos_invitacion` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `accesos_intentoacces_solicitante_id_def2a487_fk_personas_` FOREIGN KEY (`solicitante_id`) REFERENCES `personas_persona` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- accesos.RegistroDuracion: registros de duración
CREATE TABLE `accesos_registroduracion` (
  `id` int NOT NULL AUTO_INCREMENT,
  `terreno_id` int NOT NULL,
  `invitacion_id` int NULL,
  `usuario_id` int NOT NULL,
  `valor_anterior` smallint unsigned NOT NULL CHECK (`valor_anterior` >= 0),
  `valor_nuevo` smallint unsigned NOT NULL CHECK (`valor_nuevo` >= 0),
  `fecha` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `accesos_registroduracion_terreno_id_57f09f04` (`terreno_id`),
  KEY `accesos_registroduracion_invitacion_id_989f4cae` (`invitacion_id`),
  KEY `accesos_registroduracion_usuario_id_9623e4dd` (`usuario_id`),
  CONSTRAINT `accesos_registrodura_terreno_id_57f09f04_fk_terrenos_` FOREIGN KEY (`terreno_id`) REFERENCES `terrenos_terreno` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `accesos_registrodura_invitacion_id_989f4cae_fk_accesos_i` FOREIGN KEY (`invitacion_id`) REFERENCES `accesos_invitacion` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `accesos_registroduracion_usuario_id_9623e4dd_fk_auth_user_id` FOREIGN KEY (`usuario_id`) REFERENCES `auth_user` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- viviendas.ParticipacionVivienda: participaciones en viviendas
CREATE TABLE `viviendas_participacionvivienda` (
  `id` int NOT NULL AUTO_INCREMENT,
  `persona_id` int NOT NULL,
  `vivienda_id` int NOT NULL,
  `rol` varchar(20) NOT NULL COMMENT 'PROPIETARIO_ADMIN|PROPIETARIO|ARRENDATARIO|CONVIVIENTE',
  `activa` bool NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `participacion_unica_persona_vivienda` (`persona_id`, `vivienda_id`),
  KEY `viviendas_participacionvivienda_persona_id_05cbbf96` (`persona_id`),
  KEY `viviendas_participacionvivienda_vivienda_id_2b2e20b6` (`vivienda_id`),
  CONSTRAINT `viviendas_participac_persona_id_05cbbf96_fk_personas_` FOREIGN KEY (`persona_id`) REFERENCES `personas_persona` (`id`) ON DELETE CASCADE,
  CONSTRAINT `viviendas_participac_vivienda_id_2b2e20b6_fk_viviendas` FOREIGN KEY (`vivienda_id`) REFERENCES `viviendas_vivienda` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

SET FOREIGN_KEY_CHECKS = 1;
