# sentinel.py
import os
import logging
import time

# Importar watchdog con manejo de errores
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, DirModifiedEvent, FileModifiedEvent
    WATCHDOG_LOADED = True
except ImportError:
    logging.error("Librería 'watchdog' no encontrada. El Modo Centinela no funcionará.")
    logging.error("Instálala con: pip install watchdog")
    # Crear clases dummy para evitar NameError si no está instalado
    FileSystemEventHandler = object
    Observer = None
    DirModifiedEvent = object
    FileModifiedEvent = object
    WATCHDOG_LOADED = False


class _SentinelEventHandler(FileSystemEventHandler):
    """Maneja los eventos del sistema de archivos para el Modo Centinela."""
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        # Usar un set para archivos pendientes de procesar, evita duplicados
        self.pending_files = set()
        self.last_event_times = {} # Para rate limiting simple

    def _should_process(self, event_path):
        """Filtra eventos no deseados y aplica rate limiting."""
        # Ignorar directorios
        # Comprobar existencia primero para evitar errores con isfile
        if not os.path.exists(event_path):
             # logging.debug(f"CENTINELA: Evento ignorado (ya no existe): {event_path}")
             return False
        # Comprobar si es archivo (puede fallar por permisos)
        try:
             if not os.path.isfile(event_path):
                  # logging.debug(f"CENTINELA: Evento ignorado (no es archivo regular): {event_path}")
                  return False
        except OSError as e:
             logging.warning(f"CENTINELA: Error al comprobar si es archivo '{event_path}': {e}. Omitiendo.")
             return False


        # Ignorar archivos temporales
        if event_path.endswith(('.tmp', '.crdownload', '.~lock', '.part')):
            logging.debug(f"CENTINELA: Evento ignorado (archivo temporal): {os.path.basename(event_path)}")
            return False

        # Rate limiting simple: ignorar eventos para el mismo archivo si ocurren muy rápido
        current_time = time.time()
        last_time = self.last_event_times.get(event_path, 0)
        if (current_time - last_time) < 0.5: # Menos de 0.5 segundos desde el último evento
            # logging.debug(f"CENTINELA: Evento ignorado (demasiado rápido): {os.path.basename(event_path)}")
            return False
        self.last_event_times[event_path] = current_time

        return True

    def _schedule_processing(self, event_path):
        """Añade el archivo a la cola y programa su procesamiento."""
        # Comprobar si la app todavía existe
        if not self.controller.app.root or not self.controller.app.root.winfo_exists():
            logging.warning("CENTINELA: La ventana principal ya no existe. Deteniendo programación.")
            return

        if event_path not in self.pending_files:
            self.pending_files.add(event_path)
            logging.info(f"CENTINELA: Detectado archivo: {os.path.basename(event_path)}. Programando procesamiento.")
            # Llamar al callback de la app principal (con after para hilo GUI)
            self.controller.app.root.after(100, self.controller.process_callback, event_path)
        # else: logging.debug(f"CENTINELA: Archivo ya pendiente: {os.path.basename(event_path)}")


    # --- Eventos a Monitorear ---
    def on_created(self, event):
        """Se llama cuando un archivo/directorio es CREADO."""
        # logging.debug(f"on_created: {event.src_path}, is_directory={event.is_directory}")
        if not event.is_directory and self._should_process(event.src_path):
            self._schedule_processing(event.src_path)

    def on_moved(self, event):
        """Se llama cuando un archivo/directorio es MOVIDO o RENOMBRADO."""
        # logging.debug(f"on_moved: {event.src_path} -> {event.dest_path}, is_directory={event.is_directory}")
        # Interesa el DESTINO si fue movido *hacia* la carpeta vigilada
        if not event.is_directory and self._should_process(event.dest_path):
             # La comprobación de si está dentro de la carpeta vigilada se hace en el callback
             self._schedule_processing(event.dest_path)

    # --- Eventos a Ignorar (Opcional, pero reduce ruido) ---
    # on_modified a menudo se dispara repetidamente mientras se escribe.
    # Confiamos en que on_created o on_moved se disparen al final.
    # Si un archivo se modifica in-place, este sistema no lo detectará.


class SentinelController:
    """Controla el observador de Watchdog."""
    def __init__(self, app_instance, process_callback):
        self.app = app_instance # Referencia a la GUI principal
        self.process_callback = process_callback # Función a llamar al detectar archivo
        self.observer = None
        self.active = False
        self.watched_path = None

    def is_active(self):
        return self.active

    def toggle_sentinel(self, path):
        if not WATCHDOG_LOADED:
             raise RuntimeError("La librería 'watchdog' no está instalada.")

        if self.active:
            self.stop_sentinel()
            return False
        else:
            self.start_sentinel(path)
            return True

    def start_sentinel(self, path):
        """Inicia el observador de watchdog."""
        if not path or not os.path.isdir(path):
            logging.warning(f"CENTINELA: Se intentó iniciar con una ruta inválida: {path}")
            raise ValueError("Por favor, selecciona una carpeta válida para vigilar.")
        if self.observer:
            self.stop_sentinel() # Detener observador anterior si existe

        self.watched_path = path
        event_handler = _SentinelEventHandler(self)
        # Crear observador específico para la plataforma si es posible
        self.observer = Observer() # Observer genérico funciona bien
        self.observer.schedule(event_handler, self.watched_path, recursive=False)

        try:
            self.observer.start()
            self.active = True
            logging.info(f"Modo Centinela ACTIVADO en: {self.watched_path}")
        except Exception as e:
             logging.exception(f"Error al iniciar el observador de Watchdog en {self.watched_path}")
             self.observer = None # Limpiar estado
             self.watched_path = None
             raise RuntimeError(f"No se pudo iniciar el vigilante:\n{e}")


    def stop_sentinel(self):
        """Detiene el observador de watchdog."""
        if self.observer:
            try:
                if self.observer.is_alive():
                    self.observer.stop()
                    # Aumentar timeout por si el SO tarda en liberar recursos
                    self.observer.join(timeout=5)
                    if self.observer.is_alive():
                         logging.warning("El hilo del observador de Watchdog no terminó a tiempo.")
                logging.info(f"Modo Centinela DESACTIVADO para: {self.watched_path}")
            except Exception as e:
                logging.exception("Error al detener el observador de Watchdog.")
            finally:
                self.observer = None
                self.watched_path = None
        self.active = False # Asegurarse de marcar como inactivo