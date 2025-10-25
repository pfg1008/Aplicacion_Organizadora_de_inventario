# organizer_logic.py
import os
import shutil
import json
import logging
import datetime
import pathlib
import time

# --- Importaciones para Metadatos (con comprobación) ---
try:
    # Ignorar error si Image o ExifTags no se encuentran individualmente
    # @PydevCodeAnalysisIgnore
    from PIL import Image, ExifTags, UnidentifiedImageError
    # Crear un mapa de tags EXIF (ID -> Nombre) para facilitar la lectura
    EXIF_TAGS = {ExifTags.TAGS[k]: k for k in ExifTags.TAGS if k in ExifTags.TAGS}
    PIL_LOADED = True
except ImportError:
    logging.warning("Librería 'Pillow' no encontrada. 'Organizar por EXIF' no funcionará.")
    PIL_LOADED = False
    UnidentifiedImageError = Exception # Definir como excepción base si Pillow no está
try:
    import mutagen
    MUTAGEN_LOADED = True
except ImportError:
    logging.warning("Librería 'mutagen' no encontrada. 'Organizar por ID3' no funcionará.")
    MUTAGEN_LOADED = False


# --- Funciones de robustez (archivo en uso y escaneo de permisos) ---
def is_file_ready(filepath, max_wait_sec=10):
    """
    Comprueba si un archivo está listo para ser movido, intentando
    "bloquearlo" (renombrándolo a sí mismo).
    Si falla, reintenta durante 'max_wait_sec' segundos.
    """
    start_time = time.time()
    while time.time() - start_time < max_wait_sec:
        try:
            # Comprobar si existe antes de renombrar
            if not os.path.exists(filepath):
                 logging.warning(f"is_file_ready: Archivo '{filepath}' desapareció.")
                 return False # Ya no existe, no está listo
            os.rename(filepath, filepath)
            logging.debug(f"Archivo '{os.path.basename(filepath)}' está listo.")
            return True
        except (IOError, OSError, PermissionError) as e:
            # Solo loguear la primera vez para no llenar el log
            if time.time() - start_time < 1.5:
                 logging.info(f"Archivo '{os.path.basename(filepath)}' está en uso (Error: {e})... esperando...")
            time.sleep(1)

    logging.error(f"Archivo '{os.path.basename(filepath)}' sigue en uso después de {max_wait_sec}s. Se omitirá.")
    return False

def _handle_walk_error(os_error):
    """Callback para os.walk si no puede leer un directorio."""
    logging.warning(f"Error de escaneo (permisos?): No se pudo acceder a {os_error.filename}. Omitiendo.")


# --- Lógica de Planificación de Destino ---

def find_available_filename(ruta_carpeta_destino, nombre_archivo_original):
    """Encuentra un nombre de archivo disponible añadiendo (1), (2), etc."""
    try:
        if not os.path.exists(ruta_carpeta_destino):
            pass
    except OSError as e:
        logging.error(f"Error al comprobar directorio de destino '{ruta_carpeta_destino}': {e}")
        return os.path.join(ruta_carpeta_destino, nombre_archivo_original)

    ruta_archivo_destino = os.path.join(ruta_carpeta_destino, nombre_archivo_original)
    contador = 1
    try:
         nombre_base, ext_archivo = os.path.splitext(nombre_archivo_original)
         # Corregir extensión si no tiene punto al inicio pero no está vacía
         if ext_archivo and not ext_archivo.startswith('.'):
             ext_archivo = '.' + ext_archivo
    except ValueError:
         nombre_base = nombre_archivo_original
         ext_archivo = ""

    while os.path.exists(ruta_archivo_destino):
        nombre_archivo_final = f"{nombre_base} ({contador}){ext_archivo}"
        ruta_archivo_destino = os.path.join(ruta_carpeta_destino, nombre_archivo_final)
        contador += 1
        if contador > 999:
             logging.error(f"Se superó el límite de renombrado para '{nombre_archivo_original}' en '{ruta_carpeta_destino}'.")
             return ruta_archivo_destino
    return ruta_archivo_destino

def _get_fallback_path(fallback_dir, ruta_carpeta_raiz, nombre_archivo):
    """Genera una ruta de destino segura en una carpeta de fallback."""
    fallback_dir_name = os.path.basename(fallback_dir)
    ruta_carpeta_destino = os.path.join(ruta_carpeta_raiz, fallback_dir_name)
    return find_available_filename(ruta_carpeta_destino, nombre_archivo)


def get_destination_path_by_extension(ruta_carpeta_raiz, nombre_archivo, ext_limpia, grupos_especiales):
    """Calcula destino por extensión usando reglas de GRUPOS."""
    ruta_carpeta_destino = None
    if ext_limpia in grupos_especiales:
        rule = grupos_especiales[ext_limpia]
        if isinstance(rule, (list, tuple)) and len(rule) == 2:
            nombre_carpeta_padre, crear_subcarpeta = rule
            if not isinstance(nombre_carpeta_padre, str) or not nombre_carpeta_padre:
                 logging.warning(f"Regla inválida para ext '{ext_limpia}': nombre grupo inválido. Usando ext.")
                 ruta_carpeta_destino = os.path.join(ruta_carpeta_raiz, ext_limpia)
            else:
                invalid_chars = r'<>:"/\|?*' + ''.join(map(chr, range(0, 32)))
                sanitized_padre = "".join(c for c in nombre_carpeta_padre if c not in invalid_chars).strip()
                if not sanitized_padre:
                     logging.warning(f"Nombre de grupo sanitizado para ext '{ext_limpia}' vacío. Usando ext.")
                     ruta_carpeta_destino = os.path.join(ruta_carpeta_raiz, ext_limpia)
                else:
                    ruta_base_destino = os.path.join(ruta_carpeta_raiz, sanitized_padre)
                    if crear_subcarpeta:
                        ruta_carpeta_destino = os.path.join(ruta_base_destino, ext_limpia)
                    else:
                        ruta_carpeta_destino = ruta_base_destino
        else:
             logging.warning(f"Regla malformada para ext '{ext_limpia}': {rule}. Usando ext.")
             ruta_carpeta_destino = os.path.join(ruta_carpeta_raiz, ext_limpia)
    else:
        ruta_carpeta_destino = os.path.join(ruta_carpeta_raiz, ext_limpia)

    if ruta_carpeta_destino is None:
         logging.error(f"No se pudo determinar carpeta destino para '{nombre_archivo}'. Usando raíz.")
         ruta_carpeta_destino = ruta_carpeta_raiz

    return find_available_filename(ruta_carpeta_destino, nombre_archivo)


def get_destination_path_by_date(ruta_carpeta_raiz, ruta_archivo_origen, nombre_archivo):
    """Calcula destino por fecha de modificación."""
    try:
        if not os.path.exists(ruta_archivo_origen): return None
        timestamp = os.path.getmtime(ruta_archivo_origen)
        dt = datetime.datetime.fromtimestamp(timestamp)
        year_str = str(dt.year); month_str = dt.strftime("%m-%B").capitalize()
        ruta_carpeta_destino = os.path.join(ruta_carpeta_raiz, year_str, month_str)
        return find_available_filename(ruta_carpeta_destino, nombre_archivo)
    except FileNotFoundError: logging.error(f"Error fecha mod: Archivo no encontrado '{ruta_archivo_origen}'."); return None
    except OSError as e: logging.error(f"Error fecha mod '{nombre_archivo}': {e}"); return _get_fallback_path("Errores_de_Fecha", ruta_carpeta_raiz, nombre_archivo)
    except Exception as e: logging.error(f"Error inesperado fecha mod '{nombre_archivo}': {e}", exc_info=True); return _get_fallback_path("Errores_de_Fecha", ruta_carpeta_raiz, nombre_archivo)

def get_destination_path_by_exif(ruta_carpeta_raiz, ruta_archivo_origen, nombre_archivo):
    """Organiza por fecha de captura EXIF (para fotos)."""
    if not PIL_LOADED: return _get_fallback_path("Fotos_Error_Pillow", ruta_carpeta_raiz, nombre_archivo)
    img = None
    try:
        if not os.path.exists(ruta_archivo_origen): logging.error(f"Error EXIF: Archivo no encontrado '{ruta_archivo_origen}'."); return None
        img = Image.open(ruta_archivo_origen); img.load()
        exif_data = img.getexif()
        if not exif_data: return _get_fallback_path("Fotos_Sin_EXIF", ruta_carpeta_raiz, nombre_archivo)
        date_tag_ids = [36867, 36868, 306]; date_str = None
        for tag_id in date_tag_ids:
            date_str = exif_data.get(tag_id)
            if date_str and isinstance(date_str, str) and len(date_str) >= 10: break
        if not date_str: return _get_fallback_path("Fotos_Sin_Fecha_EXIF", ruta_carpeta_raiz, nombre_archivo)
        dt = None; date_str_short = date_str[:19].replace('-', ':')
        for fmt in ('%Y:%m:%d %H:%M:%S', '%Y:%m:%d'):
            try: dt = datetime.datetime.strptime(date_str_short, fmt); break
            except ValueError: continue
        if dt is None and len(date_str_short) >= 10:
             try: dt = datetime.datetime.strptime(date_str_short[:10], '%Y:%m:%d')
             except ValueError: pass
        if dt is None: return _get_fallback_path("Fotos_Fecha_EXIF_Invalida", ruta_carpeta_raiz, nombre_archivo)
        year_str = str(dt.year); month_str = dt.strftime("%m-%B").capitalize()
        ruta_carpeta_destino = os.path.join(ruta_carpeta_raiz, "Fotos", year_str, month_str)
        return find_available_filename(ruta_carpeta_destino, nombre_archivo)
    except UnidentifiedImageError: return _get_fallback_path("Fotos_Formato_No_Soportado", ruta_carpeta_raiz, nombre_archivo)
    except FileNotFoundError: logging.error(f"Error EXIF: Archivo no encontrado '{ruta_archivo_origen}'."); return None
    except Exception as e: logging.error(f"Error EXIF '{nombre_archivo}': {e}", exc_info=True); return _get_fallback_path("Fotos_EXIF_Error_Inesperado", ruta_carpeta_raiz, nombre_archivo)
    finally:
         if img:
             try: img.close()
             except Exception: pass

def get_destination_path_by_id3(ruta_carpeta_raiz, ruta_archivo_origen, nombre_archivo):
    """Organiza por Artista/Álbum (para música)."""
    if not MUTAGEN_LOADED: return _get_fallback_path("Audio_Error_Mutagen", ruta_carpeta_raiz, nombre_archivo)
    try:
        if not os.path.exists(ruta_archivo_origen): logging.error(f"Error ID3: Archivo no encontrado '{ruta_archivo_origen}'."); return None
        audio = mutagen.File(ruta_archivo_origen, easy=True)
        if audio is None: return _get_fallback_path("Audio_Sin_Metadatos", ruta_carpeta_raiz, nombre_archivo)
        artist_list = audio.get('artist', []); album_list = audio.get('album', [])
        artist = artist_list[0] if artist_list else "Artista_Desconocido"
        album = album_list[0] if album_list else "Album_Desconocido"
        def sanitize(name):
            invalid_chars = r'<>:"/\|?*' + ''.join(map(chr, range(0, 32)))
            sanitized_name = "".join(c for c in name if c not in invalid_chars).strip()
            if os.name == 'nt' and sanitized_name.endswith('.'): sanitized_name = sanitized_name.rstrip('.').strip()
            MAX_LEN = 100
            if len(sanitized_name) > MAX_LEN: sanitized_name = sanitized_name[:MAX_LEN].strip()
            return sanitized_name if sanitized_name else None
        artist_sanitized = sanitize(artist) or "Artista_Desconocido"
        album_sanitized = sanitize(album) or "Album_Desconocido"
        ruta_carpeta_destino = os.path.join(ruta_carpeta_raiz, "Música", artist_sanitized, album_sanitized)
        return find_available_filename(ruta_carpeta_destino, nombre_archivo)
    except mutagen.MutagenError as e: logging.warning(f"Error Mutagen ID3 '{nombre_archivo}': {e}."); return _get_fallback_path("Audio_ID3_Corrupto", ruta_carpeta_raiz, nombre_archivo)
    except FileNotFoundError: logging.error(f"Error ID3: Archivo no encontrado '{ruta_archivo_origen}'."); return None
    except Exception as e: logging.error(f"Error ID3 '{nombre_archivo}': {e}", exc_info=True); return _get_fallback_path("Audio_ID3_Error_Inesperado", ruta_carpeta_raiz, nombre_archivo)


# --- ¡FUNCIÓN plan_single_file MOVIDA AQUÍ, ANTES de plan_organization! ---
def plan_single_file(ruta_archivo_origen, ruta_carpeta_raiz, mode, grupos_especiales, destinos_planificados):
    """Planifica el destino de un solo archivo basado en el modo."""
    nombre_archivo_original = os.path.basename(ruta_archivo_origen)
    # Evitar procesar archivos ocultos o de sistema (ej: .DS_Store, thumbs.db)
    if nombre_archivo_original.startswith('.') or nombre_archivo_original.lower() == 'thumbs.db':
        logging.debug(f"Omitiendo archivo oculto/sistema: '{nombre_archivo_original}'")
        return None

    nombre_para_planificar = nombre_archivo_original

    while True:
        # --- LÓGICA DE MODO ---
        ruta_archivo_destino = None
        try:
            if mode == "Por Extensión (Grupos)":
                _, extension = os.path.splitext(nombre_para_planificar)
                if not extension:
                    logging.info(f"Omitiendo '{nombre_para_planificar}' (sin extensión)")
                    return None
                ext_limpia = extension[1:].lower()
                # Comprobar si la extensión limpia está vacía (ej. archivo llamado '.')
                if not ext_limpia:
                     logging.warning(f"Extensión inválida para '{nombre_para_planificar}'. Omitiendo.")
                     return None
                ruta_archivo_destino = get_destination_path_by_extension(
                    ruta_carpeta_raiz, nombre_para_planificar, ext_limpia, grupos_especiales
                )
            elif mode == "Por Fecha (Año/Mes)":
                ruta_archivo_destino = get_destination_path_by_date(
                    ruta_carpeta_raiz, ruta_archivo_origen, nombre_para_planificar
                )
            elif mode == "Por Fecha de Captura (Foto)":
                ruta_archivo_destino = get_destination_path_by_exif(
                    ruta_carpeta_raiz, ruta_archivo_origen, nombre_para_planificar
                )
            elif mode == "Por Artista/Álbum (Música)":
                 ruta_archivo_destino = get_destination_path_by_id3(
                    ruta_carpeta_raiz, ruta_archivo_origen, nombre_para_planificar
                )
            else:
                logging.error(f"Modo de organización desconocido recibido: '{mode}'.")
                return None
        except Exception as e:
             logging.error(f"Error inesperado durante planificación de '{nombre_para_planificar}' modo '{mode}': {e}", exc_info=True)
             ruta_archivo_destino = _get_fallback_path("Errores_Planificacion", ruta_carpeta_raiz, nombre_para_planificar)

        # --- FIN LÓGICA DE MODO ---

        # Si alguna función de planificación devolvió None (ej. FileNotFoundError)
        if ruta_archivo_destino is None:
             logging.warning(f"No se pudo determinar destino para '{nombre_para_planificar}'. Omitiendo.")
             return None

        # Comprobar conflictos con destinos ya planificados
        # Usar normcase para comparación insensible a mayúsculas/minúsculas en Windows
        norm_destino = os.path.normcase(os.path.abspath(ruta_archivo_destino))
        if norm_destino not in destinos_planificados:
            break # Destino libre

        # Conflicto detectado. Renombrar y volver a intentar.
        logging.warning(f"Conflicto de planificación detectado para: {ruta_archivo_destino}. Renombrando.")
        # Usar find_available_filename para obtener el siguiente nombre disponible (ej. file (1).txt)
        # Necesitamos la carpeta destino actual y el nombre base actual
        current_dest_folder = os.path.dirname(ruta_archivo_destino)
        # ¡OJO! No usar nombre_para_planificar directamente, podría ya tener (n)
        # Es más seguro usar find_available_filename que maneja esto
        ruta_archivo_destino = find_available_filename(current_dest_folder, nombre_para_planificar)
        # Actualizar nombre_para_planificar para la *siguiente* iteración si esta también falla
        nombre_para_planificar = os.path.basename(ruta_archivo_destino)


    # Añadir el destino normalizado al set para evitar colisiones futuras
    destinos_planificados.add(os.path.normcase(os.path.abspath(ruta_archivo_destino)))
    # Devolver la ruta original y el destino final calculado
    return (ruta_archivo_origen, ruta_archivo_destino)


# --- Función _add_to_preview_tree (sin cambios) ---
def _add_to_preview_tree(tree, path_parts):
    """
    Ayudante recursivo para construir el diccionario anidado ('árbol')
    para la previsualización del Treeview.
    """
    current_level = tree
    current_path_log = []
    for i, part in enumerate(path_parts[:-1]):
        if not part: continue
        current_path_log.append(part)
        node = current_level.setdefault(part, {})
        if not isinstance(node, dict):
            logging.error(f"Conflicto árbol prev: '{part}' en {'/'.join(current_path_log)} no es carpeta.")
            return
        current_level = node
    filename = path_parts[-1]
    if not filename:
         logging.warning(f"Nombre de archivo vacío detectado en previsualización: {'/'.join(path_parts)}")
         return
    if isinstance(current_level, dict):
        file_list = current_level.setdefault('__files__', [])
        if filename not in file_list:
            file_list.append(filename)
    else:
        logging.error(f"Conflicto grave árbol prev: Nivel final para '{filename}' no es dict en {'/'.join(current_path_log)}.")


# --- Lógica de Planificación Principal (os.walk actualizado) ---
def plan_organization(ruta_carpeta_raiz, mode, is_recursive, grupos_especiales):
    """
    Planifica la organización para una carpeta (recursiva o no).
    Devuelve (preview_tree, flat_move_list)
    """
    flat_move_list = []
    preview_tree = {} # El árbol para la GUI
    # Usar set para destinos normalizados para evitar colisiones case-insensitive
    destinos_planificados = set()
    file_iterator = [] # Lista de rutas de archivo a procesar

    # --- Recopilar archivos a procesar ---
    if not is_recursive:
        logging.info("Iniciando escaneo NO-recursivo.")
        try:
            for filename in os.listdir(ruta_carpeta_raiz):
                ruta_origen = os.path.join(ruta_carpeta_raiz, filename)
                try:
                    if os.path.isfile(ruta_origen):
                        file_iterator.append(ruta_origen)
                except OSError as e:
                     logging.warning(f"No se pudo acceder a '{ruta_origen}': {e}. Omitiendo.")
        except OSError as e:
            logging.error(f"No se pudo leer la carpeta raíz: {ruta_carpeta_raiz}. Error: {e}")
            raise e
        except Exception as e:
            logging.error(f"Error inesperado al listar la carpeta raíz: {e}", exc_info=True)
            raise e
    else:
        logging.info("Iniciando escaneo RECURSIVO.")
        # Nombres de carpetas a ignorar en la raíz
        forbidden_folders = set(val[0] for val in grupos_especiales.values() if isinstance(val, tuple) and len(val)>0 and isinstance(val[0], str))
        forbidden_folders.update([
            "Errores_de_Fecha", "Fotos", "Música", "Errores_Planificacion",
            "Fotos_Error_Pillow", "Fotos_Sin_EXIF", "Fotos_Sin_Fecha_EXIF",
            "Fotos_Fecha_EXIF_Invalida", "Fotos_Formato_No_Soportado",
            "Fotos_EXIF_Error_Inesperado", "Audio_Error_Mutagen", "Audio_Sin_Metadatos",
            "Audio_ID3_Corrupto", "Audio_ID3_Error_Inesperado"
        ])
        forbidden_folders = {f for f in forbidden_folders if f} # Eliminar None/vacíos
        logging.info(f"Se ignorarán las carpetas de destino en la raíz: {forbidden_folders}")

        try:
            for dirpath, dirnames, filenames in os.walk(
                ruta_carpeta_raiz,
                topdown=True,
                onerror=_handle_walk_error
            ):
                # Podar carpetas de destino solo en el nivel raíz
                if dirpath == ruta_carpeta_raiz:
                    original_len = len(dirnames)
                    # Comparación insensible a mayúsculas/minúsculas para carpetas prohibidas
                    dirnames[:] = [d for d in dirnames if os.path.normcase(d) not in map(os.path.normcase, forbidden_folders)]
                    if len(dirnames) < original_len:
                         logging.debug(f"Directorios podados en la raíz. Restantes: {dirnames}")

                for filename in filenames:
                    try:
                         ruta_origen = os.path.join(dirpath, filename)
                         # Comprobar si es un archivo regular antes de añadir
                         if os.path.isfile(ruta_origen):
                              file_iterator.append(ruta_origen)
                         # else: logging.debug(f"'{ruta_origen}' no es un archivo regular. Omitiendo.")
                    except OSError as e:
                         logging.warning(f"Error al procesar '{filename}' en '{dirpath}': {e}. Omitiendo.")

        except Exception as e:
            logging.error(f"Error inesperado durante el escaneo recursivo: {e}", exc_info=True)
            raise e # Relanzar

    logging.info(f"Escaneo completado. {len(file_iterator)} archivos encontrados para planificar.")

    # --- Procesar cada archivo encontrado ---
    processed_count = 0
    skipped_count = 0
    for ruta_origen in file_iterator:
        try:
            # --- ¡LLAMADA A plan_single_file! ---
            plan = plan_single_file(ruta_origen, ruta_carpeta_raiz, mode, grupos_especiales, destinos_planificados)

            if plan:
                src, dst = plan
                # Comprobar si origen y destino son iguales (redundante con plan_single_file, pero seguro)
                if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(dst)):
                    logging.debug(f"Origen y destino idénticos post-planificación para '{src}'. Omitiendo.")
                    skipped_count += 1
                    continue

                flat_move_list.append(plan)

                # Construir árbol de previsualización
                relative_path = os.path.relpath(dst, ruta_carpeta_raiz)
                path_parts = pathlib.Path(relative_path).parts
                if path_parts:
                    _add_to_preview_tree(preview_tree, path_parts) # <-- Llamada crucial
                else:
                     logging.warning(f"Ruta relativa vacía para destino '{dst}'. No añadido al árbol.")
            else:
                 skipped_count +=1

            processed_count += 1
            if processed_count % 100 == 0:
                 logging.info(f"Planificando... {processed_count}/{len(file_iterator)} archivos procesados.")

        except Exception as e:
            logging.error(f"Error grave al planificar el archivo '{ruta_origen}': {e}", exc_info=True)
            skipped_count += 1

    log_msg = f"Planificación completada. {len(flat_move_list)} archivos serán movidos/copiados."
    if skipped_count > 0:
        log_msg += f" {skipped_count} archivos fueron omitidos (ver logs)."
    logging.info(log_msg)

    return (preview_tree, flat_move_list)


# --- Lógica de Ejecución y Deshacer (¡REINTEGRADA LÓGICA MOVER/COPIAR y LOCK!) ---

def execute_organization(move_plan, undo_file_path, base_path, lock, operation_mode):
    """Ejecuta la lista plana de movimientos (Mover o Copiar) y escribe un log de deshacer."""
    undo_log = []
    moved_or_copied_count = 0
    error_count = 0

    for i, (src, dst) in enumerate(move_plan):
        try:
            # Re-verificar origen justo antes de operar
            if not os.path.exists(src):
                logging.warning(f"El archivo de origen '{src}' ya no existe al operar. Omitiendo.")
                continue

            dst_dir = os.path.dirname(dst)
            if not os.path.exists(dst_dir):
                # Crear directorios intermedios
                os.makedirs(dst_dir, exist_ok=True)
                logging.info(f"Carpeta creada: '{os.path.relpath(dst_dir, base_path)}'")

            # --- LÓGICA MOVER vs COPIAR ---
            if operation_mode == "Mover":
                # Comprobar destino antes de mover
                if os.path.exists(dst):
                     logging.warning(f"Destino '{dst}' ya existe. Omitiendo MOVER para '{src}'.")
                     error_count += 1
                     continue
                shutil.move(src, dst)
                logging.info(f"MOVIDO: '{os.path.basename(src)}' -> '{os.path.relpath(dst, base_path)}'")
                undo_log.append((src, dst))
                moved_or_copied_count += 1
            elif operation_mode == "Copiar":
                shutil.copy2(src, dst) # copy2 sobrescribe por defecto
                logging.info(f"COPIADO: '{os.path.basename(src)}' -> '{os.path.relpath(dst, base_path)}'")
                moved_or_copied_count += 1
            else:
                 logging.error(f"Modo op desconocido: '{operation_mode}'. Omitiendo '{src}'.")
                 error_count += 1

        except Exception as e:
            logging.error(f"FALLO al {operation_mode.lower()} '{os.path.basename(src)}': {e}", exc_info=True)
            error_count += 1

    # Adquirir el lock ANTES de escribir en el archivo de deshacer
    with lock:
        try:
            # Escribir log (vacío si es Copiar o si Mover falló)
            with open(undo_file_path, 'w', encoding='utf-8') as f:
                json.dump(undo_log if operation_mode == "Mover" else [], f, indent=4)

            # Mensaje final de log
            if operation_mode == "Mover":
                if moved_or_copied_count > 0 or error_count > 0 : # Loguear si se intentó algo
                    log_msg = f"Org (Mover) completada. {moved_or_copied_count} movidos."
                    if error_count > 0: log_msg += f" {error_count} errores."
                    if undo_log: log_msg += " Log Deshacer guardado."
                    else: log_msg += " Log Deshacer vacío."
                    logging.info(log_msg)
                else: # Plan vacío
                    logging.info("Org (Mover) completada. Plan vacío. Log Deshacer vacío.")
            else: # Modo Copiar
                 log_msg = f"Org (Copiar) completada. {moved_or_copied_count} copiados."
                 if error_count > 0: log_msg += f" {error_count} errores."
                 log_msg += " Log Deshacer limpiado."
                 logging.info(log_msg)
        except Exception as e:
             logging.error(f"Error crítico escribir archivo deshacer '{undo_file_path}': {e}", exc_info=True)

    return error_count == 0 # True si no hubo errores


def perform_undo(undo_file_path, base_path, lock):
    """Revierte los movimientos del log de deshacer y luego lo elimina."""
    with lock:
        if not os.path.exists(undo_file_path):
            logging.error("Se intentó deshacer, pero no se encontró el archivo de log.")
            return False # Indicar fallo

        move_log = []
        try:
            with open(undo_file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                if content:
                    move_log = json.loads(content)
                    if not isinstance(move_log, list):
                        # Levantar un error específico si no es una lista
                        raise json.JSONDecodeError("Log no es una lista JSON válida", content, 0)
        except json.JSONDecodeError as e:
            logging.error(f"Archivo de deshacer '{undo_file_path}' corrupto o formato inválido: {e}. No se puede deshacer.")
            # Considerar renombrar el archivo corrupto en lugar de eliminarlo?
            # Por ahora, simplemente no hacemos nada y devolvemos fallo.
            return False # Indicar fallo
        except FileNotFoundError: # Aunque ya comprobamos, por si acaso
            logging.error(f"Archivo de deshacer '{undo_file_path}' no encontrado al intentar leer.")
            return False
        except Exception as e:
            logging.error(f"Error inesperado al leer el archivo de deshacer: {e}", exc_info=True)
            return False # Indicar fallo

        if not move_log:
            logging.warning("El archivo 'Deshacer' estaba vacío o contenía una lista vacía.")
            try:
                os.remove(undo_file_path) # Eliminar el archivo vacío
                logging.info("Archivo de deshacer vacío eliminado.")
            except OSError as e:
                logging.error(f"No se pudo eliminar el archivo de deshacer vacío: {e}")
                # No es crítico, pero lo logueamos
            return True # Considerar éxito si estaba vacío

        logging.info(f"Iniciando 'Deshacer'. {len(move_log)} archivos para revertir.")
        errors_during_undo = False
        # Iterar sobre una copia por si modificamos la lista (aunque no deberíamos)
        for item in reversed(move_log):
             # Validar que cada item sea una lista/tupla de 2 elementos (src, dst)
             if not isinstance(item, (list, tuple)) or len(item) != 2:
                  logging.error(f"Entrada inválida en log de deshacer: {item}. Omitiendo.")
                  errors_during_undo = True
                  continue
             src, dst = item

             try:
                 # Comprobar si el *archivo* que queremos mover de vuelta (dst) existe
                 if not os.path.exists(dst):
                      logging.warning(f"No se puede revertir '{os.path.basename(dst)}' porque no existe en '{dst}'. Omitiendo.")
                      errors_during_undo = True
                      continue

                 src_dir = os.path.dirname(src)
                 # Crear directorios de origen si no existen
                 if not os.path.exists(src_dir):
                     os.makedirs(src_dir, exist_ok=True)
                     logging.info(f"Directorio de origen para revertir creado: {src_dir}")

                 # Comprobar si ya existe un archivo con el mismo nombre en el origen original
                 if os.path.exists(src):
                      logging.warning(f"No se pudo revertir '{os.path.basename(dst)}' a '{src}' porque ya existe un archivo/carpeta con ese nombre.")
                      errors_during_undo = True
                      continue # No sobrescribir

                 # Mover el archivo de vuelta a su origen
                 shutil.move(dst, src)
                 logging.info(f"REVERTIDO: '{os.path.basename(dst)}' -> '{os.path.relpath(src, base_path)}'")
             except Exception as e:
                 # Capturar cualquier error durante el movimiento individual
                 logging.error(f"FALLO al revertir '{os.path.basename(dst)}' a '{src}': {e}", exc_info=True)
                 errors_during_undo = True

        # Intentar eliminar el archivo de log después de intentar revertir todos
        try:
            os.remove(undo_file_path)
            log_msg = "Operación 'Deshacer' completada."
            if errors_during_undo: log_msg += " (con errores)."
            log_msg += " Se eliminó el archivo de log."
            logging.info(log_msg)
            # Devolver True si no hubo errores, False si hubo alguno
            return not errors_during_undo
        except OSError as e:
            logging.error(f"Error al eliminar el archivo de deshacer '{undo_file_path}': {e}")
            return False # Indicar fallo si no se pudo eliminar el log

def append_to_undo_log(move_tuple, undo_file_path, lock):
    with lock:
        undo_log = []
        try:
            if os.path.exists(undo_file_path):
                with open(undo_file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    if content:
                        temp_log = json.loads(content)
                        if isinstance(temp_log, list): undo_log = temp_log
                        else: logging.warning("Undo log no lista, reiniciando.")
        except json.JSONDecodeError: logging.warning("Undo log corrupto, reiniciando.")
        except FileNotFoundError: pass
        except Exception as e: logging.error(f"Error leer undo log: {e}", exc_info=True)

        undo_log.append(list(move_tuple)) # Asegurar lista

        try:
            with open(undo_file_path, 'w', encoding='utf-8') as f:
                json.dump(undo_log, f, indent=4)
        except Exception as e:
            logging.error(f"Error añadir a undo log '{undo_file_path}': {e}", exc_info=True)