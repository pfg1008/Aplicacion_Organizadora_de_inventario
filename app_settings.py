# app_settings.py
import customtkinter as ctk
from tkinter import ttk, messagebox, StringVar, BooleanVar, Menu # Menu no se usa aquí pero lo dejamos por si acaso
from tkinter import N, S, E, W, END, DISABLED, NORMAL, TclError

class SettingsWindow(ctk.CTkToplevel):
    def __init__(self, master, app_ref):
        super().__init__(master)
        self.title("⚙️ Editor de Reglas de Organización")
        self.geometry("700x500")
        self.transient(master)
        self.grab_set()

        self.app = app_ref

        self.ext_var = StringVar()
        self.group_var = StringVar()
        self.subfolder_var = BooleanVar(value=True)

        # Crear widgets antes de cargar reglas
        self.build_gui()
        self.load_rules_to_tree()

        # Asegurar que se libera el grab al cerrar con la 'X'
        self.protocol("WM_DELETE_WINDOW", self.cancel_and_close)


    def build_gui(self):
        # Frame principal
        main_frame = ctk.CTkFrame(self, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=10, pady=10)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(0, weight=1)

        # --- Frame Izquierdo: Editor ---
        editor_frame = ctk.CTkFrame(main_frame)
        editor_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        editor_frame.pack_propagate(False)
        editor_frame.configure(width=220)

        ctk.CTkLabel(editor_frame, text="Editor de Regla", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=15, pady=(10, 10))
        ctk.CTkLabel(editor_frame, text="Extensión (ej: pdf):").pack(anchor="w", padx=15, pady=(0, 2))
        self.ext_entry = ctk.CTkEntry(editor_frame, textvariable=self.ext_var)
        self.ext_entry.pack(fill="x", anchor="w", padx=15, pady=(0, 10))
        ctk.CTkLabel(editor_frame, text="Carpeta Grupo (ej: Documentos):").pack(anchor="w", padx=15, pady=(0, 2))
        self.group_entry = ctk.CTkEntry(editor_frame, textvariable=self.group_var)
        self.group_entry.pack(fill="x", anchor="w", padx=15, pady=(0, 10))
        self.subfolder_check = ctk.CTkCheckBox(editor_frame, text="Crear subcarpeta", variable=self.subfolder_var)
        self.subfolder_check.pack(anchor="w", padx=15, pady=(0, 15))

        btn_frame = ctk.CTkFrame(editor_frame, fg_color="transparent")
        btn_frame.pack(fill="x", padx=15, pady=(0, 15))
        btn_frame.columnconfigure((0, 1), weight=1) # Ambas columnas pesan igual

        self.add_btn = ctk.CTkButton(btn_frame, text="Añadir/Actualizar", command=self.add_or_update_rule)
        self.add_btn.grid(row=0, column=0, padx=(0, 5), sticky="ew")
        self.clear_btn = ctk.CTkButton(btn_frame, text="Limpiar", command=self.clear_fields, fg_color="gray")
        self.clear_btn.grid(row=0, column=1, padx=(5, 0), sticky="ew")

        # --- Frame Derecho: Lista de Reglas ---
        tree_frame = ctk.CTkFrame(main_frame)
        tree_frame.grid(row=0, column=1, sticky="nsew")
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)

        # Aplicar estilo al Treeview (igual que en app_main)
        self._apply_treeview_style()

        cols = ('ext', 'grupo', 'subcarpeta')
        self.tree = ttk.Treeview(tree_frame, columns=cols, show='headings', style="Custom.Treeview") # Usar estilo
        self.tree.heading('ext', text='Extensión')
        self.tree.heading('grupo', text='Grupo')
        self.tree.heading('subcarpeta', text='Subcarpeta')
        self.tree.column('ext', width=80, anchor=W, stretch=False) # No estirar extensión
        self.tree.column('grupo', width=150, anchor=W, stretch=True) # Estirar grupo
        self.tree.column('subcarpeta', width=100, anchor=W, stretch=False) # No estirar subcarpeta

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew", padx=(10,0), pady=10)
        vsb.grid(row=0, column=1, sticky="ns", padx=(0,10), pady=10)

        self.tree.bind("<<TreeviewSelect>>", self.on_rule_select)

        self.remove_btn = ctk.CTkButton(tree_frame, text="Eliminar Seleccionada", command=self.remove_rule, fg_color="#D32F2F", hover_color="#B71C1C")
        self.remove_btn.grid(row=1, column=0, columnspan=2, sticky="e", pady=(0, 10), padx=10)

        # --- Frame Inferior: Guardar/Cancelar ---
        bottom_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        bottom_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        # Añadir un spacer para empujar botones a la derecha
        bottom_frame.columnconfigure(0, weight=1)

        self.save_btn = ctk.CTkButton(bottom_frame, text="✅ Guardar y Cerrar", command=self.save_and_close)
        self.save_btn.grid(row=0, column=2, padx=(10, 0)) # Columna 2

        self.cancel_btn = ctk.CTkButton(bottom_frame, text="Cancelar", command=self.cancel_and_close, fg_color="gray")
        self.cancel_btn.grid(row=0, column=1, padx=(0,0)) # Columna 1


    def _apply_treeview_style(self):
        """Aplica estilo ttk basado en el tema CTk actual."""
        # Esta función es idéntica a la de app_main.py
        style = ttk.Style()
        try:
            # Función interna segura para obtener colores
            def get_color(widget_key, element_key, default_light, default_dark):
                try:
                    # Usar _fg_color para el fondo base, comprobando None
                    if widget_key == "CTkFrame" and element_key == "fg_color":
                         color = ctk.ThemeManager.theme[widget_key][element_key]
                         return self._apply_appearance_mode(color) if color is not None else self._apply_appearance_mode(ctk.ThemeManager.theme["CTkFrame"]["top_fg_color"])
                    return self._apply_appearance_mode(ctk.ThemeManager.theme[widget_key][element_key])
                except (KeyError, AttributeError, TypeError):
                    # logging.warning(f"No se pudo obtener el color '{widget_key}/{element_key}' del tema CTk.") # Evitar log excesivo
                    return default_dark if ctk.get_appearance_mode() == "Dark" else default_light

            bg_color = get_color("CTkFrame", "fg_color", "#dbdbdb", "#2b2b2b")
            text_color = get_color("CTkLabel", "text_color", "#1f1f1f", "#dce4ee")
            heading_bg_color = get_color("CTkButton", "fg_color", "#9 PFA", "#555")
            select_color = get_color("CTkButton", "hover_color", "#B0BEC5", "#444")
            heading_text_color = get_color("CTkButton", "text_color", "#1f1f1f", "#dce4ee")

        except Exception as e:
            # logging.error(f"Error al obtener colores CTk para Treeview: {e}.") # Evitar log excesivo
            is_dark = ctk.get_appearance_mode() == "Dark"
            bg_color="#2b2b2b" if is_dark else "#dbdbdb"; text_color="#dce4ee" if is_dark else "#1f1f1f"
            heading_bg_color="#555" if is_dark else "#c PFA"; heading_text_color=text_color; select_color="#444" if is_dark else "#c PFA"

        style.theme_use("default")
        style.configure("Custom.Treeview", background=bg_color, foreground=text_color, fieldbackground=bg_color, borderwidth=0, rowheight=25)
        style.configure("Custom.Treeview.Heading", background=heading_bg_color, foreground=heading_text_color, font=ctk.CTkFont(weight="bold"), relief="flat", padding=(5,5))
        style.map("Custom.Treeview", background=[('selected', select_color)], foreground=[('selected', heading_text_color)])
        style.layout("Custom.Treeview", [('Treeview.treearea', {'sticky': 'nsew'})])

        # Re-aplicar estilo si el treeview ya existe
        if hasattr(self, 'tree') and self.tree.winfo_exists():
            self.tree.configure(style="Custom.Treeview")


    def load_rules_to_tree(self):
        # Comprobar si self.tree existe y es válido
        if not hasattr(self, 'tree') or not self.tree.winfo_exists():
            return
        try:
            # Limpiar árbol
            for item in self.tree.get_children():
                self.tree.delete(item)
            # Recargar desde el diccionario de la app principal
            for ext, rule_data in sorted(self.app.grupos_especiales.items()):
                # Validar regla antes de insertarla
                if isinstance(rule_data, (list, tuple)) and len(rule_data) == 2:
                    group, subfolder = rule_data
                    subfolder_str = 'Sí' if subfolder else 'No'
                    self.tree.insert('', END, values=(ext, group, subfolder_str), iid=ext)
                else:
                    logging.warning(f"Regla ignorada en la carga del árbol (formato inválido): {ext} -> {rule_data}")
        except TclError as e:
             logging.error(f"Error Tcl al cargar reglas en Treeview: {e}")
        except Exception as e:
            logging.exception(f"Error inesperado al cargar reglas en Treeview: {e}")


    def on_rule_select(self, event=None):
        if not hasattr(self, 'tree') or not self.tree.winfo_exists(): return
        try:
            selected_items = self.tree.selection()
            if not selected_items: return # Nada seleccionado
            selected_iid = selected_items[0] # Tomar el primero si hay selección múltiple

            values = self.tree.item(selected_iid, 'values')
            if len(values) == 3: # Asegurar que tenemos los 3 valores
                self.ext_var.set(values[0])
                self.group_var.set(values[1])
                self.subfolder_var.set(values[2] == 'Sí')
                if hasattr(self, 'ext_entry'): self.ext_entry.configure(state=DISABLED)
            else:
                 self.clear_fields() # Limpiar si los datos son inválidos
        except TclError:
             self.clear_fields() # Limpiar si el widget ya no existe
        except Exception as e:
            logging.exception(f"Error al seleccionar regla: {e}")
            self.clear_fields()

    def clear_fields(self):
        self.ext_var.set("")
        self.group_var.set("")
        self.subfolder_var.set(True)
        if hasattr(self, 'ext_entry'): self.ext_entry.configure(state=NORMAL)
        # Deseleccionar en el árbol
        if hasattr(self, 'tree') and self.tree.winfo_exists():
             selection = self.tree.selection()
             if selection:
                  self.tree.selection_remove(selection)


    def add_or_update_rule(self):
        ext = self.ext_var.get().lower().strip().replace('.', '')
        group = self.group_var.get().strip()
        subfolder = self.subfolder_var.get()
        if not ext or not group:
            messagebox.showwarning("Campos incompletos", "La 'Extensión' y el 'Grupo' no pueden estar vacíos.", parent=self)
            return

        # Actualiza el diccionario en la app principal (más seguro)
        try:
            self.app.grupos_especiales[ext] = (group, subfolder)
        except Exception as e:
             messagebox.showerror("Error", f"No se pudo actualizar la regla: {e}", parent=self)
             return

        self.load_rules_to_tree() # Recargar vista
        # Intentar seleccionar la fila recién añadida/editada
        try:
             if hasattr(self, 'tree') and self.tree.winfo_exists() and self.tree.exists(ext):
                  self.tree.selection_set(ext)
                  self.tree.see(ext)
                  # Rellenar campos de nuevo y deshabilitar ext para modo edición
                  self.on_rule_select()
             else:
                  self.clear_fields() # Limpiar si no se puede seleccionar
        except TclError:
             self.clear_fields()


    def remove_rule(self):
        if not hasattr(self, 'tree') or not self.tree.winfo_exists(): return
        selected_items = self.tree.selection()
        if not selected_items:
            messagebox.showwarning("Sin selección", "Selecciona una regla para eliminar.", parent=self)
            return
        selected_iid = selected_items[0]

        if messagebox.askyesno("Confirmar Eliminación", f"¿Eliminar regla para '.{selected_iid}'?", parent=self):
            try:
                # Eliminar del diccionario en la app principal
                if selected_iid in self.app.grupos_especiales:
                    del self.app.grupos_especiales[selected_iid]
                    self.load_rules_to_tree()
                    self.clear_fields()
                else:
                     messagebox.showerror("Error", "La regla seleccionada ya no existe.", parent=self)
                     self.load_rules_to_tree() # Refrescar por si acaso
                     self.clear_fields()
            except Exception as e:
                 messagebox.showerror("Error", f"No se pudo eliminar la regla: {e}", parent=self)

    def save_and_close(self):
        try:
            self.app._save_rules_to_config() # Guardar en config_reglas.json
            # messagebox.showinfo("Guardado", "Reglas guardadas.", parent=self) # Opcional, quizás molesto
            self.app.on_rules_updated() # Notificar a la app principal para refrescar
            self.grab_release() # Liberar grab antes de destruir
            self.destroy()
        except Exception as e:
            messagebox.showerror("Error al Guardar", f"No se pudo escribir el archivo:\n{e}", parent=self)

    def cancel_and_close(self):
        """Cierra la ventana sin guardar."""
        # Recargar reglas desde el archivo por si se modificaron en memoria
        try:
            self.app._load_rules_from_config()
        except Exception as e:
             logging.error(f"Error al recargar reglas al cancelar: {e}")
        self.grab_release()
        self.destroy()