from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
import time

import os
import time
from pathlib import Path
from shutil import move
import pandas as pd
from datetime import datetime

# =========================
# INICIO DRIVER (modo visible)
# =========================

DELEGACION = input("Delegación: ").strip()
NOTARIO = input("Notario: ").strip()
URL_LOGIN = "https://titulacion.infonavit.org.mx/gestionnotarialarq-web/login/ini"
NOMBRE_ARCHIVO = f"consulta_guias_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

# Configurar el driver de Chrome (modo visible, sin headless)
options = webdriver.ChromeOptions()
options.add_argument("--start-maximized")
driver = webdriver.Chrome(options=options)
wait = WebDriverWait(driver, 20)

driver.get(URL_LOGIN)
print("[!] Inicia sesión manualmente.")
input("[✓] Una vez hayas iniciado sesión y estés en la pantalla principal, presiona Enter para continuar...")

wait = WebDriverWait(driver, 15)
actions = ActionChains(driver)

# =========================
# HELPERS
# =========================

def renombrar_ultimo_excel(id_guia, downloads_folder="/Users/romero/Downloads"):
    tiempo_inicio = time.time()
    timeout = 10  # segundos
    archivo_descargado = None

    while time.time() - tiempo_inicio < timeout:
        archivos = list(Path(downloads_folder).glob("*.xlsx"))
        archivos.sort(key=os.path.getmtime, reverse=True)

        for archivo in archivos:
            if archivo.stat().st_mtime >= tiempo_inicio:
                archivo_descargado = archivo
                break

        if archivo_descargado:
            break
        time.sleep(1)

    if archivo_descargado:
        nuevo_nombre = Path(downloads_folder) / f"{id_guia}.xlsx"
        move(str(archivo_descargado), nuevo_nombre)
        print(f"✅ Renombrado a: {nuevo_nombre.name}")
    else:
        print("⚠️ No se encontró archivo descargado.")


def navegar_a_consulta_guias():
    print("➡️  Navegando al menú 'Consulta Guías'...")

    # Hacer clic directamente con JavaScript para evitar problemas de visibilidad o hover
    try:
        script = """
        const menuItems = Array.from(document.querySelectorAll('a')).filter(a => a.textContent.includes('Consulta Guías'));
        if (menuItems.length > 0) {
            menuItems[0].click();
        } else {
            throw new Error('No se encontró "Consulta Guías"');
        }
        """
        driver.execute_script(script)
        print("✅ Click directo en 'Consulta Guías' con JavaScript.")
    except Exception as e:
        print(f"❌ Error al intentar abrir 'Consulta Guías': {e}")
    
    time.sleep(2)  # Esperar a que cargue



def seleccionar_filtros():
    print("➡️  Seleccionando filtros: Delegación = Jalisco, Notario = " + NOTARIO)

    # Esperar y seleccionar Delegación: Jalisco
    delegacion_dropdown = wait.until(EC.presence_of_element_located((By.ID, "selDelegacion")))
    Select(delegacion_dropdown).select_by_visible_text("Jalisco")
    time.sleep(1)

    # Esperar a que el menú de notarios se cargue después de elegir la delegación
    notario_dropdown = wait.until(EC.presence_of_element_located((By.ID, "selNotario")))
    Select(notario_dropdown).select_by_visible_text(NOTARIO)
    time.sleep(1)

    # Dar clic en el botón "Consultar"
    # Dar clic en el botón "Consultar"
    consultar_btn = wait.until(EC.element_to_be_clickable((By.ID, "btnConsultar")))
    consultar_btn.click()

    print("✅ Filtros aplicados y consulta enviada.")
    time.sleep(3)  # Espera a que cargue la tabla

    # Cambiar número de registros a 100
    try:
        select_element = wait.until(EC.presence_of_element_located((By.NAME, "listaConsultaGuias_length")))
        Select(select_element).select_by_value("100")
        print("✅ Configurado para mostrar 100 registros por página.")
        time.sleep(2)  # Esperar a que se recargue la tabla
    except Exception as e:
        print(f"⚠️ No se pudo cambiar a 100 registros por página: {e}")


def recolectar_ids(driver, tiempo_espera=10):
    wait = WebDriverWait(driver, tiempo_espera)
    todos_los_ids = []

    while True:
        # Esperar a que cargue la tabla
        wait.until(EC.presence_of_element_located((By.ID, "listaConsultaGuias")))

        # Obtener todos los IDs de la página actual
        enlaces = driver.find_elements(By.XPATH, "//table[@id='listaConsultaGuias']//a[contains(@onclick, 'detalleGuia')]")
        ids_pagina = [enlace.get_attribute("id") for enlace in enlaces]
        todos_los_ids.extend(ids_pagina)

        print(f"Recuperados {len(ids_pagina)} IDs en esta página (Total: {len(todos_los_ids)})")

        # Intentar hacer clic en "Siguiente"
        try:
            btn_siguiente = driver.find_element(By.ID, "listaConsultaGuias_next")
            if "disabled" in btn_siguiente.get_attribute("class"):
                break  # ya no hay siguiente
            else:
                btn_siguiente.click()
                time.sleep(2)  # esperar que cambie la tabla
        except Exception as e:
            print("Error al hacer clic en 'Siguiente':", e)
            break

    # Guardar los IDs en un archivo
    with open("ids.txt", "w", encoding="utf-8") as archivo:
        for id_guia in todos_los_ids:
            archivo.write(id_guia + "\n")

    print(f"✅ Se guardaron {len(todos_los_ids)} IDs en 'ids.txt'")
    return todos_los_ids

def procesar_ids(driver, ids):
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    import time

    wait = WebDriverWait(driver, 10)

    for guia_id in ids:
        print(f"\n➡️ Procesando guía: {guia_id}")
        encontrado = False

        try:
            # Volver a aplicar filtros desde el principio
            navegar_a_consulta_guias()
            seleccionar_filtros()

            while True:
                # 🔧 MODIFICADO: esperar una sola vez a que las filas se carguen
                WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, "//table[@id='listaConsultaGuias']/tbody/tr"))
                )
                time.sleep(0.5)  # 🔧 MODIFICADO: pequeña pausa extra para asegurar que todo cargó

                # 🔧 MODIFICADO: búsqueda inmediata sin esperar explícitamente
                enlaces = driver.find_elements(By.XPATH, f"//a[@id='{guia_id}']")
                if enlaces:
                    driver.execute_script("arguments[0].click();", enlaces[0])
                    encontrado = True
                    break  # salir del while, ya se encontró

                # Si no se encontró el enlace, intenta ir a la siguiente página
                try:
                    siguiente_btn = driver.find_element(By.ID, "listaConsultaGuias_next")
                    if "disabled" in siguiente_btn.get_attribute("class"):
                        break  # Ya no hay más páginas
                    driver.execute_script("arguments[0].click();", siguiente_btn)
                    time.sleep(1.5)  # 🔧 MODIFICADO: solo esta pausa entre páginas
                except Exception as e:
                    print(f"⚠️ No se pudo hacer clic en 'Siguiente': {e}")
                    break

            if encontrado:
                time.sleep(4) 

                # Esperar y hacer clic en el botón de Excel
                wait.until(EC.presence_of_element_located((By.XPATH, "//button[contains(@class, 'buttons-excel')]")))
                excel_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[contains(@class, 'buttons-excel')]")))
                driver.execute_script("arguments[0].click();", excel_btn)

                print(f"✅ Excel descargado para: {guia_id}")
                renombrar_ultimo_excel(guia_id)
                time.sleep(1)  # Pausa ligera para estabilidad
            else:
                print(f"❌ No se encontró la guía {guia_id} en ninguna página.")

        except Exception as e:
            print(f"❌ Error al procesar {guia_id}: {e}")



# ... [todas tus importaciones y configuraciones previas permanecen igual]

def cargar_ids_desde_archivo(archivo="ids.txt"):
    if not os.path.exists(archivo):
        print("❌ El archivo 'ids.txt' no existe. Se recopilarán los IDs desde cero.")
        return []
    
    with open(archivo, "r", encoding="utf-8") as f:
        ids = [line.strip() for line in f.readlines() if line.strip()]
    return ids

def preguntar_y_obtener_ids():
    print("📝 ¿Deseas usar los IDs guardados en 'ids.txt'?")
    print("1. Sí, usar los IDs existentes")
    print("2. No, volver a recopilar desde la web")
    opcion = input("Elige 1 o 2: ").strip()

    if opcion == "1":
        ids = cargar_ids_desde_archivo()
        if not ids:
            print("⚠️ No se encontraron IDs en el archivo. Recopilando desde la web...")
            return obtener_nuevos_ids()
        
        print(f"✅ {len(ids)} IDs cargados desde 'ids.txt'.")

        # Preguntar desde qué ID continuar
        id_inicio = input("🔁 Si deseas continuar desde un ID específico, escríbelo (o presiona Enter para empezar desde el inicio): ").strip()

        if id_inicio:
            try:
                index_inicio = ids.index(id_inicio)
                ids = ids[index_inicio:]
                print(f"➡️ Continuando desde el ID {id_inicio} (posición {index_inicio + 1} de {len(ids)})")
            except ValueError:
                print(f"⚠️ El ID {id_inicio} no se encontró en la lista. Se procesarán todos.")
        return ids
    else:
        return obtener_nuevos_ids()

def obtener_nuevos_ids():
    navegar_a_consulta_guias()
    seleccionar_filtros()
    return recolectar_ids(driver)

# === Flujo principal ===
print("🚀 Iniciando proceso automatizado...")
ids = preguntar_y_obtener_ids()
procesar_ids(driver, ids)
print("🏁 Proceso completado.")

