# app_main.py
import os
import json
import logging
import threading
import tkinter as tk # Necesario para TclError
import customtkinter as ctk
from tkinter import ( # Importaciones de TK/TTK que aún necesitamos
    messagebox, StringVar, E, W, N, S,
    DISABLED, NORMAL, END, BooleanVar, Menu,
    ttk, # Necesario para Treeview y su Scrollbar
    filedialog
)

# Importaciones locales
import config
import organizer_logic as logic
from app_settings import SettingsWindow
from sentinel import SentinelController

# --- MODIFICADO: Handler de Logging para CTkTextbox ---
class TextWidgetHandler(logging.Handler):
    """Redirige los logs al widget CTkTextbox de la GUI."""
    def __init__(self, text_widget):
        logging.Handler.__init__(self)
        self.text_widget = text_widget
        # Configurar estado inicial de forma segura
        if self.text_widget and self.text_widget.winfo_exists():
            try: # Puede fallar si la ventana se está creando/destruyendo
                 self.text_widget.configure(state="disabled")
            except tk.TclError:
                 pass


    def emit(self, record):
        msg = self.format(record)
        try:
            # Asegurarse de que el widget no ha sido destruido
            if self.text_widget and self.text_widget.winfo_exists():
                self.text_widget.configure(state="normal") # CTk usa 'normal'
                self.text_widget.insert("end", msg + '\n') # CTk usa 'end'
                self.text_widget.see("end") # CTk usa 'end'
                self.text_widget.configure(state="disabled")
        except Exception as e:
            # Podría fallar si la app se está cerrando o el widget se destruye
            # print(f"Error en TextWidgetHandler: {e}") # Descomentar para depurar
            pass

# --- Clase principal de la Aplicación ---
class FileOrganizerApp:

    def __init__(self, root: ctk.CTk, metadata_libs_loaded=False):
        self.root = root
        self.root.title("Organizador de Archivos Pro 6.1 (Robustez)") # Versión actualizada
        self.root.geometry("850x700")
        self.root.minsize(700, 500)

        # --- (Variables de estado sin cambios) ---
        self.folder_path = StringVar()
        self.organization_mode = StringVar(value="Por Extensión (Grupos)")
        self.recursive_scan = BooleanVar(value=False)
        self.grupos_especiales = {}
        self.move_plan_tree = {}
        self.move_plan_flat = []
        self.operation_mode = StringVar(value="Mover")
        self.metadata_libs_loaded = metadata_libs_loaded
        self.undo_lock = threading.Lock()
        self.sentinel_controller = SentinelController(self, self._process_sentinel_file)

        # Llamar a setup_logging ANTES de build_gui para que el handler esté listo
        self.setup_logging()
        self._load_rules_from_config()
        self.build_gui() # Crear todos los widgets
        self.check_undo_status()

        # --- MODIFICADO: Aplicar estilo DESPUÉS de crear widgets ---
        self.root.after(50, self._apply_treeview_style) # Aplicar estilo inicial con un pequeño retraso
        # Bind para cambios de tema
        self.root.bind("<<ThemeChanged>>", self._apply_treeview_style, add="+")


        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        logging.info("Aplicación iniciada. Lista para organizar.")


    # --- (setup_logging sin cambios) ---
    def setup_logging(self):
        log_format = '%(asctime)s - %(levelname)s - %(message)s'
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)
        # Limpiar handlers existentes excepto el de consola
        if root_logger.hasHandlers():
             # Crear una copia de la lista antes de iterar y eliminar
             handlers_to_remove = [h for h in root_logger.handlers if not isinstance(h, logging.StreamHandler)]
             for h in handlers_to_remove:
                  root_logger.removeHandler(h)

        try:
            log_dir = config.LOG_FILE.parent
            log_dir.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(config.LOG_FILE, mode='w', encoding='utf-8')
            file_handler.setFormatter(logging.Formatter(log_format))
            root_logger.addHandler(file_handler)
        except Exception as e:
             print(f"[ERROR DE LOG] No se pudo crear el archivo de log en {config.LOG_FILE}\nError: {e}")
        if not any(isinstance(h, logging.StreamHandler) for h in root_logger.handlers):
            console_handler = logging.StreamHandler()
            console_handler.setFormatter(logging.Formatter(log_format))
            root_logger.addHandler(console_handler)

    # --- (Carga/Guardado de Reglas y Perfiles sin cambios) ---
    def _load_rules_from_config(self):
        if not config.CONFIG_FILE_PATH.exists():
            self.grupos_especiales = config.DEFAULT_RULES
            self._save_rules_to_config()
        else:
            try:
                with open(config.CONFIG_FILE_PATH, 'r', encoding='utf-8') as f:
                    self.grupos_especiales = json.load(f)
            except Exception as e:
                logging.error(f"Error al cargar 'config_reglas.json': {e}. Usando reglas por defecto.")
                self.grupos_especiales = config.DEFAULT_RULES
    def _save_rules_to_config(self):
        try:
            with open(config.CONFIG_FILE_PATH, 'w', encoding='utf-8') as f:
                json.dump(self.grupos_especiales, f, indent=4, sort_keys=True)
        except Exception as e:
            raise e
    def _save_profile(self):
        filepath = filedialog.asksaveasfilename(title="Guardar Perfil Como...", defaultextension=".json", filetypes=[("Archivos de Perfil JSON", "*.json")], initialdir=config.DATA_DIR)
        if not filepath: return
        profile_data = { "mode": self.organization_mode.get(), "rules": self.grupos_especiales }
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(profile_data, f, indent=4, sort_keys=True)
            logging.info(f"Perfil guardado con éxito en {filepath}")
        except Exception as e:
            messagebox.showerror("Error al Guardar", f"No se pudo guardar el perfil:\n{e}")
    def _load_profile(self):
        filepath = filedialog.askopenfilename(title="Cargar Perfil...", filetypes=[("Archivos de Perfil JSON", "*.json")], initialdir=config.DATA_DIR)
        if not filepath: return
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                profile_data = json.load(f)
            if "mode" not in profile_data or "rules" not in profile_data:
                raise ValueError("Archivo de perfil inválido.")
            # Verificar si self.mode_combo existe antes de acceder a 'values'
            available_modes = ["Por Extensión (Grupos)", "Por Fecha (Año/Mes)"] # Default
            if hasattr(self, 'mode_combo') and self.mode_combo.winfo_exists():
                available_modes = self.mode_combo.cget('values')

            if profile_data["mode"] not in available_modes:
                logging.warning(f"Modo '{profile_data['mode']}' del perfil no disponible. Volviendo a 'Por Extensión'.")
                profile_data["mode"] = "Por Extensión (Grupos)"

            self.organization_mode.set(profile_data["mode"])
            self.grupos_especiales = profile_data["rules"]
            self._save_rules_to_config()
            logging.info(f"Perfil cargado desde {filepath}.")
            self.on_rules_updated() # Actualizar GUI
        except Exception as e:
            messagebox.showerror("Error al Cargar", f"No se pudo cargar el perfil:\n{e}")

    # --- Construcción de la GUI (¡MODIFICADA!) ---
    def build_gui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(2, weight=1) # Fila de previsualización
        self.root.rowconfigure(4, weight=0) # Fila de logs

        # --- 0. Barra de Menú ---
        self.menu_bar = Menu(self.root)
        file_menu = Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="Archivo", menu=file_menu)
        file_menu.add_command(label="Cargar Perfil...", command=self._load_profile)
        file_menu.add_command(label="Guardar Perfil Como...", command=self._save_profile)
        file_menu.add_separator()
        file_menu.add_command(label="Salir", command=self.on_closing)
        self.root.configure(menu=self.menu_bar) # Usar configure en CTk


        # --- 1. Frame Superior (Selección) ---
        top_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        top_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(5,0))
        top_frame.columnconfigure(1, weight=1)

        ctk.CTkLabel(top_frame, text="Carpeta:").grid(row=0, column=0, padx=(5,5), pady=5)
        self.path_entry = ctk.CTkEntry(top_frame, textvariable=self.folder_path, state="disabled")
        self.path_entry.grid(row=0, column=1, sticky="ew", padx=5, pady=5)
        self.select_button = ctk.CTkButton(top_frame, text="Seleccionar...", command=self.select_folder, width=120)
        self.select_button.grid(row=0, column=2, padx=(5,5), pady=5)

        # --- 2. Frame de Modo de Organización ---
        mode_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        mode_frame.grid(row=1, column=0, sticky="ew", padx=15, pady=0)

        ctk.CTkLabel(mode_frame, text="Modo:").pack(side="left")
        modo_values = ["Por Extensión (Grupos)", "Por Fecha (Año/Mes)"]
        if self.metadata_libs_loaded:
            modo_values.extend(["Por Fecha de Captura (Foto)", "Por Artista/Álbum (Música)"])
        current_mode = self.organization_mode.get()
        if current_mode not in modo_values:
            self.organization_mode.set(modo_values[0])

        self.mode_combo = ctk.CTkComboBox(
            mode_frame, variable=self.organization_mode,
            values=modo_values, state="readonly"
        )
        self.mode_combo.pack(side="left", padx=10)

        self.recursive_check = ctk.CTkCheckBox(
            mode_frame, text="Incluir subcarpetas",
            variable=self.recursive_scan
        )
        self.recursive_check.pack(side="left", padx=10)

        self.settings_button = ctk.CTkButton(mode_frame, text="⚙️ Ajustes de Reglas", command=self.open_settings_window, width=150)
        self.settings_button.pack(side="right", padx=(0,5))
        self.organization_mode.trace_add("write", self.toggle_settings_button)

        # --- 3. Frame Central (Previsualización) ---
        preview_frame = ctk.CTkFrame(self.root)
        preview_frame.grid(row=2, column=0, sticky="nsew", padx=10, pady=(5,5))
        preview_frame.columnconfigure(0, weight=1)
        preview_frame.rowconfigure(0, weight=1)

        # Crear el Treeview AHORA, el estilo se aplicará después en _apply_treeview_style
        self.tree = ttk.Treeview(preview_frame, show="tree headings") # No aplicar estilo aquí
        self.tree.heading('#0', text='Previsualización de Destino', anchor=W)
        self.tree.column('#0', anchor=W)

        vsb = ttk.Scrollbar(preview_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(preview_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew", padx=(10,0), pady=10)
        vsb.grid(row=0, column=1, sticky="ns", padx=(0,10), pady=10)
        hsb.grid(row=1, column=0, sticky="ew", padx=(10,0), pady=(0,10))


        # --- 4. Frame de Acciones ---
        action_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        action_frame.grid(row=3, column=0, sticky="ew", padx=15, pady=(0,5))

        self.sentinel_button = ctk.CTkButton(action_frame, text="🤖 Activar Centinela", command=self.toggle_sentinel, state=DISABLED)
        self.sentinel_button.pack(side="left")

        self.preview_button = ctk.CTkButton(action_frame, text="Previsualizar Cambios", command=self.preview_changes, state=DISABLED)
        self.preview_button.pack(side="left", padx=10)

        ctk.CTkLabel(action_frame, text="Acción:").pack(side="left", padx=(10, 5))
        self.operation_combo = ctk.CTkComboBox(
            action_frame, variable=self.operation_mode,
            values=["Mover", "Copiar"], state="readonly", width=100
        )
        self.operation_combo.pack(side="left", padx=5)

        self.organize_button = ctk.CTkButton(action_frame, text="✨ Organizar ¡Ahora!", command=self.confirm_and_execute, state=DISABLED)
        self.organize_button.pack(side="left", padx=10)

        self.undo_button = ctk.CTkButton(action_frame, text="🔄 Deshacer Última", command=self.confirm_and_undo, state=DISABLED, fg_color="#D32F2F", hover_color="#B71C1C")
        self.undo_button.pack(side="right", padx=(0,5))

        self.operation_mode.trace_add("write", self.check_undo_status)

        # --- 5. Frame Inferior (Logs) ---
        log_frame = ctk.CTkFrame(self.root)
        log_frame.grid(row=4, column=0, sticky="ew", padx=10, pady=(0,10))
        log_frame.columnconfigure(0, weight=1)

        ctk.CTkLabel(log_frame, text="Registro de Actividad", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, sticky="w", padx=10, pady=(5,0))

        self.log_widget = ctk.CTkTextbox(log_frame, height=120, state="disabled", font=('Consolas', 11))
        self.log_widget.grid(row=1, column=0, sticky="ew", padx=10, pady=(5,10))

        gui_log_handler = TextWidgetHandler(self.log_widget)
        gui_log_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', '%H:%M:%S'))
        logger = logging.getLogger()
        # Evitar añadir el handler múltiples veces si se recarga la GUI
        if not any(isinstance(h, TextWidgetHandler) for h in logger.handlers):
            logger.addHandler(gui_log_handler)

        # Asegurarse de que el botón existe antes de llamar a toggle
        if hasattr(self, 'settings_button'):
            self.toggle_settings_button()

    # --- (Función _apply_treeview_style sin cambios) ---
    def _apply_treeview_style(self, *args):
        """Aplica el estilo basado en el tema actual de CTk al Treeview."""
        # Comprobar si la ventana raíz existe
        if not self.root.winfo_exists(): return

        style = ttk.Style()
        try:
            # Función interna segura para obtener colores
            def get_color(widget_key, element_key, default_light, default_dark):
                try:
                    # Intentar obtener el color específico
                    color = ctk.ThemeManager.theme[widget_key][element_key]
                    # Si el color es None (transparente), usar el color de fondo del frame
                    if color is None and element_key == "fg_color":
                        color = ctk.ThemeManager.theme["CTkFrame"]["fg_color"]
                        # Si incluso ese es None, usar el top_fg_color
                        if color is None:
                            color = ctk.ThemeManager.theme["CTkFrame"]["top_fg_color"]

                    # Aplicar modo apariencia al color obtenido
                    return self.root._apply_appearance_mode(color) if color else \
                           (default_dark if ctk.get_appearance_mode() == "Dark" else default_light)

                except (KeyError, AttributeError, TypeError):
                    # logging.warning(f"No se pudo obtener el color '{widget_key}/{element_key}'. Usando fallback.")
                    return default_dark if ctk.get_appearance_mode() == "Dark" else default_light

            bg_color = get_color("CTkFrame", "fg_color", "#dbdbdb", "#2b2b2b")
            text_color = get_color("CTkLabel", "text_color", "#1f1f1f", "#dce4ee")
            heading_bg_color = get_color("CTkButton", "fg_color", "#9 PFA", "#555")
            select_color = get_color("CTkButton", "hover_color", "#B0BEC5", "#444")
            heading_text_color = get_color("CTkButton", "text_color", "#1f1f1f", "#dce4ee")

        except Exception as e:
            logging.error(f"Error crítico al obtener colores del tema CTk para Treeview: {e}.")
            is_dark = ctk.get_appearance_mode() == "Dark"
            bg_color="#2b2b2b" if is_dark else "#dbdbdb"; text_color="#dce4ee" if is_dark else "#1f1f1f"
            heading_bg_color="#555" if is_dark else "#c PFA"; heading_text_color=text_color; select_color="#444" if is_dark else "#c PFA"

        try:
            style.theme_use("default")

            style.configure("Custom.Treeview", background=bg_color, foreground=text_color,
                            fieldbackground=bg_color, borderwidth=0, rowheight=25)
            style.configure("Custom.Treeview.Heading", background=heading_bg_color, foreground=heading_text_color,
                            font=ctk.CTkFont(weight="bold"), relief="flat", padding=(5, 5))
            style.map("Custom.Treeview", background=[('selected', select_color)], foreground=[('selected', heading_text_color)])
            style.layout("Custom.Treeview", [('Treeview.treearea', {'sticky': 'nsew'})])

            # Forzar la re-aplicación del estilo si el treeview existe
            if hasattr(self, 'tree') and self.tree.winfo_exists():
                self.tree.configure(style="Custom.Treeview")
        except tk.TclError as e:
             # Puede ocurrir si el tema 'default' no está disponible o hay otros problemas de Tcl
             logging.error(f"Error Tcl al aplicar estilo al Treeview: {e}")
        except Exception as e:
             logging.exception(f"Error inesperado al aplicar estilo al Treeview: {e}")


    # --- Manejadores de Estado de la GUI (MODIFICADOS) ---
    def on_closing(self):
        logging.info("Cerrando aplicación...")
        if self.sentinel_controller.is_active():
            logging.info("Deteniendo el Modo Centinela antes de salir...")
            self.sentinel_controller.stop_sentinel()
        # Esperar un poco para asegurar que los hilos terminen limpiamente?
        # self.root.after(100, self.root.destroy) # Podría ayudar
        self.root.destroy()

    def _set_controls_state(self, state): # state es "normal" o "disabled"
        # Lista de nombres de atributos de widgets
        widget_names = [
            'select_button', 'preview_button', 'organize_button',
            'mode_combo', 'recursive_check', 'settings_button',
            'operation_combo', 'sentinel_button'
        ]
        for name in widget_names:
            widget = getattr(self, name, None)
            # Comprobar si el widget existe, es configurable y la ventana existe
            if widget and hasattr(widget, 'configure') and widget.winfo_exists():
                try:
                     widget.configure(state=state)
                except (tk.TclError, RuntimeError) as e:
                     # Ignorar errores que ocurren si la ventana se está cerrando
                     logging.debug(f"Error Tcl/Runtime al configurar estado de {name} (ignorado): {e}")

        # Manejar la barra de menú
        menu_state = "normal" if state == "normal" else "disabled"
        if hasattr(self, 'menu_bar') and self.menu_bar.winfo_exists():
             try:
                 # El índice 1 corresponde a "Archivo" (0 es el menú de la app en macOS)
                 # Usar entrycget para verificar estado actual si es necesario
                 self.menu_bar.entryconfigure(1, state=menu_state) # Usar índice 1
             except tk.TclError:
                 pass # Ignorar si la ventana se está destruyendo

        # Lógica adicional para botones específicos
        if state == "normal":
            self.toggle_settings_button()
        else:
             # Asegurarse de que Ajustes esté deshabilitado si todo lo demás lo está
             if hasattr(self, 'settings_button') and self.settings_button.winfo_exists():
                  try: self.settings_button.configure(state="disabled")
                  except tk.TclError: pass

    def toggle_settings_button(self, *args):
        # Comprobar si el botón y el controlador existen y son válidos
        if not hasattr(self, 'settings_button') or not self.settings_button.winfo_exists(): return
        if not hasattr(self, 'sentinel_controller'): return

        state = "normal"
        if self.sentinel_controller.is_active():
            state = "disabled"
        elif self.organization_mode.get() != "Por Extensión (Grupos)":
            state = "disabled"
        try:
             self.settings_button.configure(state=state)
        except tk.TclError:
             pass # Ignorar si el widget se destruye

    def open_settings_window(self):
        # Evitar abrir múltiples ventanas de ajustes
        if hasattr(self, 'settings_window') and self.settings_window.winfo_exists():
            self.settings_window.focus()
        else:
            try:
                 self.settings_window = SettingsWindow(self.root, self)
            except Exception as e:
                 logging.exception("Error al abrir la ventana de Ajustes.")
                 messagebox.showerror("Error", f"No se pudo abrir la ventana de Ajustes:\n{e}")


    def on_rules_updated(self):
        logging.info("Las reglas de organización han sido actualizadas.")
        # Solo refrescar previsualización si no está el centinela
        if self.folder_path.get() and not self.sentinel_controller.is_active():
            # Limpiar previsualización anterior antes de recalcular
            if hasattr(self, 'tree') and self.tree.winfo_exists():
                 self.tree.delete(*self.tree.get_children())
            if hasattr(self, 'organize_button') and self.organize_button.winfo_exists():
                 self.organize_button.configure(state="disabled")
            # Lanzar previsualización
            self.preview_changes()

    def check_undo_status(self, *args):
        log_exists = False
        try: # Comprobar existencia y tamaño de forma segura
             log_exists = (
                 os.path.exists(config.UNDO_LOG_FILE) and
                 os.path.getsize(config.UNDO_LOG_FILE) > 5 # > '[]\n'
             )
        except OSError as e:
             logging.warning(f"No se pudo comprobar el archivo de deshacer: {e}")

        is_move_mode = self.operation_mode.get() == "Mover"
        can_undo = log_exists and is_move_mode

        state = "normal" if can_undo else "disabled"
        # Comprobar si el botón existe y la ventana aún está activa
        if hasattr(self, 'undo_button') and self.undo_button.winfo_exists():
            try:
                 self.undo_button.configure(state=state)
            except tk.TclError:
                 pass # Ignorar si la ventana se cierra

        if log_exists and not is_move_mode and hasattr(self, 'undo_button') and self.undo_button.winfo_exists():
            logging.info("Modo 'Copiar' seleccionado. 'Deshacer' está deshabilitado.")

    # --- Comandos de Botones (Frontend) (select_folder sin cambios) ---
    def select_folder(self):
        try:
            path = filedialog.askdirectory(title="Selecciona la carpeta a organizar")
            if path:
                self.folder_path.set(path)
                # Actualizar estado de botones
                if hasattr(self, 'preview_button'): self.preview_button.configure(state="normal")
                if hasattr(self, 'sentinel_button'): self.sentinel_button.configure(state="normal")
                if hasattr(self, 'organize_button'): self.organize_button.configure(state="disabled")
                if hasattr(self, 'tree') and self.tree.winfo_exists():
                    self.tree.delete(*self.tree.get_children())
                logging.info(f"Carpeta seleccionada: {path}")
        except Exception as e:
             logging.exception("Error al seleccionar carpeta.")
             messagebox.showerror("Error", f"Ocurrió un error al seleccionar la carpeta:\n{e}")

    # --- Lógica de Previsualización (¡MODIFICADA CON ROBUSTEZ!) ---
    def preview_changes(self):
        # ... (Comprobación de carpeta y librerías sin cambios) ...
        if not self.folder_path.get(): logging.warning("..."); return
        mode = self.organization_mode.get()
        # ... (comprobación de librerías) ...
        if (mode == "..." or mode == "...") and not self.metadata_libs_loaded: messagebox.showerror(...); return

        logging.info("Generando previsualización...")
        # Deshabilitar botón de forma segura
        if hasattr(self, 'preview_button'): self.preview_button.configure(text="Generando...", state="disabled")
        # Limpiar árbol y planes
        if hasattr(self, 'tree') and self.tree.winfo_exists(): self.tree.delete(*self.tree.get_children())
        self.move_plan_flat.clear(); self.move_plan_tree.clear()
        # Iniciar hilo
        threading.Thread(target=self._preview_thread, daemon=True).start()

    def _preview_thread(self):
        preview_tree, move_plan_flat = None, None # Inicializar
        try:
             preview_tree, move_plan_flat = logic.plan_organization(
                 self.folder_path.get(),
                 self.organization_mode.get(),
                 self.recursive_scan.get(),
                 self.grupos_especiales
             )
        except Exception as e:
             logging.error(f"Error al planificar la organización: {e}", exc_info=True)
             # Mostrar error en hilo principal
             self.root.after(0, lambda: messagebox.showerror("Error de Planificación", f"No se pudo analizar la carpeta:\n{e}"))
        finally:
             # --- MODIFICADO: Llamar a _on_preview_complete SIEMPRE ---
             # Pasará None si hubo error, la función lo manejará
             self.root.after(0, self._on_preview_complete, preview_tree, move_plan_flat)


    def _on_preview_complete(self, preview_tree, move_plan_flat):
         # Resetear botón siempre
        if hasattr(self, 'preview_button') and self.preview_button.winfo_exists():
             self.preview_button.configure(text="Previsualizar Cambios", state="normal")

        # Comprobar si la planificación tuvo éxito
        if preview_tree is None or move_plan_flat is None:
             logging.error("La planificación falló (ver logs anteriores). Previsualización no generada.")
             if hasattr(self, 'organize_button'): self.organize_button.configure(state="disabled")
             return # No continuar si falló

        # La planificación tuvo éxito (puede que no haya archivos)
        self.move_plan_tree = preview_tree
        self.move_plan_flat = move_plan_flat

        if not self.move_plan_flat:
             logging.info("No se encontraron archivos para mover.")
             messagebox.showinfo("Previsualización", "La carpeta ya está organizada o no hay archivos que mover.")
             if hasattr(self, 'organize_button'): self.organize_button.configure(state="disabled")
             return

        # Poblar árbol (con comprobación)
        if hasattr(self, 'tree') and self.tree.winfo_exists():
            self._populate_treeview(self.move_plan_tree, "")
        if hasattr(self, 'organize_button'): self.organize_button.configure(state="normal")
        logging.info(f"Previsualización generada. {len(self.move_plan_flat)} archivos para mover.")

    def _populate_treeview(self, node, parent_id):
        # ... (Función sin cambios funcionales) ...
        if not hasattr(self, 'tree') or not self.tree.winfo_exists(): return
        # Asegurarse de que node es un dict
        if not isinstance(node, dict): return
        files = sorted(node.get('__files__', []))
        folders = sorted([k for k in node if k != '__files__'])
        for folder_name in folders:
            if parent_id == "" or self.tree.exists(parent_id):
                 try:
                      folder_id = self.tree.insert(parent_id, END, text=f"📂 {folder_name}", open=True)
                      # Pasar el sub-nodo que DEBE ser un dict
                      if isinstance(node.get(folder_name), dict):
                           self._populate_treeview(node[folder_name], folder_id)
                      else:
                           logging.warning(f"Estructura de árbol inválida en _populate_treeview para '{folder_name}'")
                 except tk.TclError: logging.warning("..."); return
        for file_name in files:
             if parent_id == "" or self.tree.exists(parent_id):
                 try: self.tree.insert(parent_id, END, text=f"📄 {file_name}", open=False)
                 except tk.TclError: logging.warning("..."); return


    # --- Comandos de Ejecución (MODIFICADOS) ---
    def confirm_and_execute(self):
        if not self.move_plan_flat: messagebox.showwarning(...); return
        op_mode = self.operation_mode.get()
        if op_mode == "Mover": msg = f"¿MOVER {len(self.move_plan_flat)} archivos?\n\nSe puede deshacer."
        else: msg = f"¿COPIAR {len(self.move_plan_flat)} archivos?\n\nNO se puede deshacer."
        respuesta = messagebox.askyesno(f"Confirmar {op_mode}", msg)
        if not respuesta: return

        logging.info(f"Organización ({op_mode}) confirmada.")
        self._set_controls_state("disabled") # Deshabilitar controles

        # --- Ventana de Carga CTk (con comprobación) ---
        self.loading_window = ctk.CTkToplevel(self.root)
        self.loading_window.title(f"{op_mode} archivos...")
        self.loading_window.geometry("300x120")
        self.loading_window.transient(self.root); self.loading_window.grab_set()
        self.loading_window.protocol("WM_DELETE_WINDOW", lambda: None) # Impedir cierre manual
        ctk.CTkLabel(self.loading_window, text=f"{op_mode} archivos,\npor favor espera...").pack(pady=20, padx=20)
        self.loading_window.progressbar = ctk.CTkProgressBar(self.loading_window, mode='indeterminate')
        self.loading_window.progressbar.pack(pady=10, padx=20, fill="x")
        self.loading_window.update()
        # Iniciar animación de forma segura usando after
        self.loading_window.after(50, lambda: self.loading_window.progressbar.start() if hasattr(self.loading_window, 'progressbar') and self.loading_window.winfo_exists() else None)

        threading.Thread(target=self._execute_organization_thread, args=(op_mode,), daemon=True).start()

    def _execute_organization_thread(self, operation_mode):
        success = False # Flag para saber si hubo éxito
        try:
            success = logic.execute_organization(
                self.move_plan_flat, config.UNDO_LOG_FILE,
                self.folder_path.get(), self.undo_lock, operation_mode
            )
        except Exception as e:
            logging.error(f"Error crítico durante la organización: {e}", exc_info=True)
            # Mostrar error en hilo principal
            self.root.after(0, lambda: messagebox.showerror("Error Crítico", f"Ocurrió un error grave durante la organización:\n{e}"))
        finally:
            # Pasar resultado (éxito/fallo) y modo al callback
            self.root.after(0, self._on_execute_complete, operation_mode, success)


    def _on_execute_complete(self, operation_mode, success):
         # Detener y destruir ventana de carga de forma segura
        if hasattr(self, 'loading_window') and self.loading_window.winfo_exists():
             try:
                  if hasattr(self.loading_window, 'progressbar') and self.loading_window.progressbar.winfo_exists():
                       self.loading_window.progressbar.stop()
                  self.loading_window.grab_release()
                  self.loading_window.destroy()
             except tk.TclError: pass # Ignorar si ya está destruida
             # Limpiar referencia
             if hasattr(self, 'loading_window'): del self.loading_window

        # Mostrar mensaje de éxito o fallo parcial
        if success:
             messagebox.showinfo("Completado", f"¡Organización ({operation_mode}) completada!")
        else:
             messagebox.showwarning("Completado con Errores", f"La organización ({operation_mode}) finalizó, pero ocurrieron errores (ver logs).")

        # Limpiar previsualización y planes
        if hasattr(self, 'tree') and self.tree.winfo_exists():
            self.tree.delete(*self.tree.get_children())
        self.move_plan_flat.clear(); self.move_plan_tree.clear()

        # Reactivar controles
        self._set_controls_state("normal")
        # Ajustar estado de botones post-ejecución
        if not self.folder_path.get():
             if hasattr(self, 'sentinel_button'): self.sentinel_button.configure(state="disabled")
             if hasattr(self, 'preview_button'): self.preview_button.configure(state="disabled")
        else:
             if hasattr(self, 'organize_button'): self.organize_button.configure(state="disabled") # Siempre desactivar Organizar después
             # Si no hay carpeta, sentinel debería estar desactivado por _set_controls, pero por si acaso:
             if hasattr(self, 'sentinel_button') and not self.folder_path.get():
                   self.sentinel_button.configure(state="disabled")


        self.check_undo_status()

    # --- (Undo sin cambios funcionales) ---
    def confirm_and_undo(self):
        if not messagebox.askyesno("Confirmar 'Deshacer'", "..."): return
        logging.info("'Deshacer' confirmado.")
        if hasattr(self, 'undo_button'): self.undo_button.configure(state="disabled")
        threading.Thread(target=self._perform_undo_thread, daemon=True).start()
    def _perform_undo_thread(self):
        success = False
        try:
            success = logic.perform_undo(...)
        except Exception as e: logging.error(...)
        finally: self.root.after(0, self._on_undo_complete, success) # Pasar resultado
    def _on_undo_complete(self, success):
        if success: messagebox.showinfo("Completado", "Operación 'Deshacer' completada.")
        else: messagebox.showwarning("Error en Deshacer", "Ocurrieron errores al deshacer (ver logs). El log puede haber sido eliminado.")
        self.check_undo_status() # Actualizará el botón (lo desactivará)

    # --- (Centinela sin cambios funcionales) ---
    def toggle_sentinel(self):
        try:
             is_now_active = self.sentinel_controller.toggle_sentinel(self.folder_path.get())
             button_text = "🤖 Detener Centinela" if is_now_active else "🤖 Activar Centinela"
             # Actualizar botón y controles
             if hasattr(self, 'sentinel_button'): self.sentinel_button.configure(text=button_text)
             if is_now_active:
                 self._set_controls_state("disabled")
                 if hasattr(self, 'sentinel_button'): self.sentinel_button.configure(state="normal")
                 logging.info("El Centinela SIEMPRE 'Mueve' archivos.")
             else:
                 self._set_controls_state("normal")
        except Exception as e: messagebox.showerror(...)

    def _process_sentinel_file(self, file_path):
        # ... (comprobaciones y llamada a logic.plan_single_file) ...
        try:
            # Comprobar si el archivo está DENTRO de la carpeta vigilada (on_moved puede dar falsos positivos)
            if not file_path.startswith(self.sentinel_controller.watched_path):
                 logging.debug(f"CENTINELA: Archivo '{file_path}' omitido (fuera de la carpeta vigilada).")
                 return
            # ... (resto de comprobaciones: existencia, modo, librerías) ...
            plan = logic.plan_single_file(...)
            if plan:
                threading.Thread(target=self._move_sentinel_file_when_ready, args=(plan,), daemon=True).start()
        except Exception as e: logging.error(...)

    def _move_sentinel_file_when_ready(self, plan):
        # ... (llama a logic.is_file_ready, shutil.move, logic.append_to_undo_log) ...
        src, dst = plan
        try:
            if logic.is_file_ready(src):
                # ... (mover y log) ...
                logic.append_to_undo_log(plan, config.UNDO_LOG_FILE, self.undo_lock)
                # Actualizar GUI de forma segura
                self.root.after(0, self.check_undo_status)
        except Exception as e: logging.error(...)