# ¿Por qué y para qué?: Importamos 'os' para leer la variable de entorno DATABASE_URL de forma segura sin exponer credenciales en GitHub.
import os
# ¿Por qué y para qué?: Importamos 'urllib.parse' para inspeccionar y limpiar parámetros de la cadena URI (como channel_binding) si la librería libpq no los soporta.
from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse
# ¿Por qué y para qué?: Importamos 'psycopg2' como driver binario oficial para comunicar Python con PostgreSQL en Neon.
import psycopg2
# ¿Por qué y para qué?: Importamos 'load_dotenv' para cargar el archivo oculto '.env' en memoria cuando ejecutas el proyecto en entorno local.
from dotenv import load_dotenv

# ¿Por qué y para qué?: Ejecutamos la carga del '.env' al importar el módulo para asegurar disponibilidad inmediata de credenciales en desarrollo local.
load_dotenv()


# ¿Por qué y para qué?: Función auxiliar que elimina un parámetro específico de la query string de PostgreSQL sin alterar usuario, contraseña ni host.
def _remover_parametro_uri(uri, parametro_objetivo):
    # ¿Por qué y para qué?: Descomponemos la URI en sus 6 componentes estándar (scheme, netloc, path, params, query, fragment).
    partes = urlparse(uri)
    # ¿Por qué y para qué?: Filtramos los pares clave-valor de la query descartando únicamente el parámetro conflictivo.
    parametros_filtrados = [
        (clave, valor)
        for clave, valor in parse_qsl(partes.query, keep_blank_values=True)
        if clave.lower() != parametro_objetivo.lower()
    ]
    # ¿Por qué y para qué?: Reconstruimos la cadena de parámetros limpia en formato URL estándar.
    nueva_query = urlencode(parametros_filtrados)
    # ¿Por qué y para qué?: Reensamblamos y devolvemos la URI completa preservando SSL y credenciales intactas.
    return urlunparse((partes.scheme, partes.netloc, partes.path, partes.params, nueva_query, partes.fragment))


# ¿Por qué y para qué?: Función principal que entrega una conexión activa hacia Neon con validación defensiva y tolerancia a versiones de libpq.
def obtener_conexion_db():
    # ¿Por qué y para qué?: Obtenemos la cadena de conexión desde las variables de entorno del sistema o Render y eliminamos espacios accidentales al inicio/fin.
    database_url = (os.environ.get("DATABASE_URL") or "").strip()

    # ¿Por qué y para qué?: Detenemos el flujo con un mensaje explícito si falta la credencial, evitando errores crípticos de psycopg2.
    if not database_url:
        raise ValueError("Fallo Crítico: La variable de entorno DATABASE_URL no está configurada.")

    # ¿Por qué y para qué?: Normalizamos el prefijo antiguo 'postgres://' a 'postgresql://' para mantener compatibilidad estricta con drivers modernos.
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)

    try:
        # ¿Por qué y para qué?: Intentamos conectar con la URI completa (respetando sslmode=require y channel_binding=require) y un timeout de 10s para no congelar el worker.
        return psycopg2.connect(database_url, connect_timeout=10)
    except psycopg2.OperationalError as err:
        # ¿Por qué y para qué?: Si la versión de libpq en Render o local rechaza 'channel_binding', reintentamos manteniendo cifrado SSL obligatorio sin ese parámetro.
        if "channel_binding" in str(err).lower() and "channel_binding" in database_url.lower():
            uri_compatible = _remover_parametro_uri(database_url, "channel_binding")
            return psycopg2.connect(uri_compatible, connect_timeout=10)
        # ¿Por qué y para qué?: Si el error operativo es de red, credenciales o firewall, propagamos la excepción real para diagnosticarla en logs.
        raise