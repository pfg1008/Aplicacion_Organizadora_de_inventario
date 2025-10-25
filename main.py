# main.py
import customtkinter as ctk
import config
import logging
import sys

# --- Comprobación de dependencias ---
METADATA_LIBS_LOADED = True
try:
    # Ignorar errores individuales si Pillow o sus submódulos no están
    # @PydevCodeAnalysisIgnore
    from PIL import Image, ExifTags, UnidentifiedImageError
    PIL_LOADED = True
except ImportError:
    # Usar logging configurado TEMPRANO
    logging.warning("Librería 'Pillow' no encontrada. 'Organizar por EXIF' no estará disponible.")
    logging.warning("Instálala con: pip install Pillow")
    METADATA_LIBS_LOADED = False
    PIL_LOADED = False # Asegurar que PIL_LOADED es False
    # Definir UnidentifiedImageError como Exception base si Pillow no está
    UnidentifiedImageError = Exception
try:
    import mutagen
    MUTAGEN_LOADED = True
except ImportError:
    logging.warning("Librería 'mutagen' no encontrada. 'Organizar por ID3' no estará disponible.")
    logging.warning("Instálala con: pip install mutagen")
    METADATA_LIBS_LOADED = False
    MUTAGEN_LOADED = False # Asegurar que MUTAGEN_LOADED es False

# Importar la app principal DESPUÉS de comprobar dependencias
try:
    from app_main import FileOrganizerApp
except ImportError as e:
     logging.exception(f"Error al importar app_main: {e}. ¿Faltan archivos o hay errores de sintaxis?")
     print(f"Error Crítico: No se pudo importar la aplicación principal: {e}", file=sys.stderr)
     sys.exit(1)


def main():
    # --- Orden de inicialización CRÍTICO ---
    # 1. Configurar directorio de datos PRIMERO (necesario para logs)
    config.setup_data_directory()

    # 2. Configurar locale (mejor esfuerzo)
    config.setup_locale()

    # 3. Configurar apariencia ANTES de crear la ventana raíz
    ctk.set_appearance_mode("System")  # Opciones: "System", "Light", "Dark"
    ctk.set_default_color_theme("blue") # Opciones: "blue", "dark-blue", "green"

    # 4. Crear la ventana raíz CTk
    root = ctk.CTk()

    # 5. Crear e iniciar la aplicación
    try:
        # Pasar el estado de las librerías a la app
        app = FileOrganizerApp(root, metadata_libs_loaded=METADATA_LIBS_LOADED)
        root.mainloop()
    except Exception as e:
         logging.exception("Error fatal al iniciar la aplicación.")
         # Mostrar error en consola si la GUI falla completamente
         print(f"Error Fatal: {e}", file=sys.stderr)
         # Intentar mostrar un messagebox como último recurso
         try:
              from tkinter import messagebox
              messagebox.showerror("Error Fatal", f"No se pudo iniciar la aplicación:\n{e}")
         except:
              pass # Si incluso Tkinter falla, no podemos hacer más
         sys.exit(1)


if __name__ == "__main__":
    # Configurar logging básico inicial para capturar errores tempranos
    # (El handler de archivo se añadirá en app_main)
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s - %(levelname)s - %(message)s',
                        handlers=[logging.StreamHandler()]) # Log a consola inicialmente
    main()