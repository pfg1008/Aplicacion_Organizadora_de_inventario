# config.py
import pathlib
import locale
import sys
import logging # Usar logging en lugar de messagebox aquí

# --- Configuración de Locale (Idioma) ---
def setup_locale():
    """Establece la locale a Español para los nombres de los meses."""
    try:
        # Intentar configuraciones comunes para Español
        locale_settings = ['es_ES.UTF-8', 'es_ES', 'Spanish_Spain', 'Spanish']
        for setting in locale_settings:
            try:
                locale.setlocale(locale.LC_TIME, setting)
                logging.info(f"Locale de tiempo establecida a: {setting}")
                return # Salir al encontrar una válida
            except locale.Error:
                continue # Probar la siguiente
        # Si ninguna funcionó
        logging.warning("No se pudo establecer la locale a Español con las configuraciones probadas. Los meses pueden aparecer en el idioma del sistema.")
    except Exception as e:
         # Capturar cualquier otro error inesperado
         logging.error(f"Error inesperado al configurar la locale: {e}", exc_info=True)


# --- Directorios de Datos ---
def get_data_dir():
    """Obtiene la ruta del directorio de datos de la aplicación (~/.organizer_app_data)."""
    return pathlib.Path.home() / '.organizer_app_data'

def setup_data_directory():
    """Crea el directorio de datos si no existe. Sale si falla."""
    DATA_DIR = get_data_dir()
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        logging.info(f"Directorio de datos asegurado en: {DATA_DIR}")
    except OSError as e:
        # Usar logging y print antes de salir, ya que Tkinter puede no estar listo
        error_msg = f"Error Crítico de Permisos: No se pudo crear/acceder al directorio de datos en: {DATA_DIR}\nError: {e}\nEl programa no puede continuar."
        logging.error(error_msg)
        print(error_msg, file=sys.stderr) # Imprimir a stderr
        sys.exit(1) # Salir si no podemos escribir/leer datos
    except Exception as e:
         error_msg = f"Error inesperado al configurar directorio de datos: {e}"
         logging.exception(error_msg) # Loguear traceback completo
         print(error_msg, file=sys.stderr)
         sys.exit(1)


# --- Constantes de Archivos ---
DATA_DIR = get_data_dir()
UNDO_LOG_FILE = DATA_DIR / 'organizer_undo.json'
LOG_FILE = DATA_DIR / 'organizer_app.log'
CONFIG_FILE_PATH = DATA_DIR / 'config_reglas.json'

# --- Reglas por Defecto ---
DEFAULT_RULES = {
    '3mf': ('Archivos Impresión 3D', True), 'blend': ('Archivos Impresión 3D', True),
    'sv': ('Archivos Impresión 3D', True), 'stl': ('Archivos Impresión 3D', True),
    'obj': ('Archivos Impresión 3D', True), 'jpg': ('Imágenes', True),
    'jpeg': ('Imágenes', True), 'png': ('Imágenes', True), 'gif': ('Imágenes', True),
    'bmp': ('Imágenes', True), 'svg': ('Imágenes', True), 'webp': ('Imágenes', True),
    'heic': ('Imágenes', True), 'pdf': ('Documentos', True), 'docx': ('Documentos', True),
    'doc': ('Documentos', True), 'txt': ('Documentos', True), 'xlsx': ('Documentos', True),
    'pptx': ('Documentos', True), 'csv': ('Documentos', True), 'md': ('Documentos', True),
    'mp4': ('Vídeos', True), 'mov': ('Vídeos', True), 'avi': ('Vídeos', True),
    'mkv': ('Vídeos', True), 'wmv': ('Vídeos', True), 'mp3': ('Audio', True),
    'wav': ('Audio', True), 'ogg': ('Audio', True), 'flac': ('Audio', True),
    'zip': ('Comprimidos', True), 'rar': ('Comprimidos', True), '7z': ('Comprimidos', True),
    'exe': ('Ejecutables', True), 'msi': ('Ejecutables', True),
}

# --- Inicialización Temprana ---
# La llamada a setup_data_directory() se hace ahora en main.py