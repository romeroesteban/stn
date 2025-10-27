# core.py
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict, Optional
from datetime import datetime
import unicodedata, re, time

from selenium import webdriver
from selenium.webdriver.chrome.webdriver import WebDriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


# ======== Config por defecto (puedes cambiar aquí o pasar valores) ========
@dataclass(frozen=True)
class ScraperConfig:
    delegacion: str = "Jalisco"
    notario: str = "CHANES REYNOSO MARIA DELOURDES"
    url_login: str = "https://titulacion.infonavit.org.mx/gestionnotarialarq-web/login/ini"
    timeout: int = 20
    per_page_value: str = "100"


# ======== Utilidades texto/select ========
class TextUtils:
    @staticmethod
    def normalize(s: Optional[str]) -> str:
        if not s:
            return ""
        s = unicodedata.normalize("NFKD", s)
        s = "".join(c for c in s if not unicodedata.combining(c))
        s = s.lower()
        s = re.sub(r"\s+", " ", s).strip()
        return s

class SelectHelper:
    @staticmethod
    def select_option_relaxed(select_el, target_text: str) -> str:
        sel = Select(select_el)
        options = sel.options
        target_n = TextUtils.normalize(target_text)

        # exacto
        for o in options:
            if TextUtils.normalize(o.text) == target_n:
                sel.select_by_visible_text(o.text); return o.text
        # contiene (dos vías)
        for o in options:
            on = TextUtils.normalize(o.text)
            if target_n in on or on in target_n:
                sel.select_by_visible_text(o.text); return o.text
        # por value
        for o in options:
            if TextUtils.normalize(o.get_attribute("value")) == target_n:
                sel.select_by_value(o.get_attribute("value")); return o.text

        disp = [o.text.strip() for o in options]
        raise ValueError(f"No se encontró opción para: '{target_text}'. Opciones: {disp}")


# ======== Browser thin wrapper ========
class Browser:
    def __init__(self, timeout: int = 20):
        opts = webdriver.ChromeOptions()
        opts.add_argument("--start-maximized")
        self.driver: WebDriver = webdriver.Chrome(options=opts)
        self.wait = WebDriverWait(self.driver, timeout)

    def get(self, url: str):
        self.driver.get(url)

    def quit(self):
        self.driver.quit()


# ======== Page Object: Consulta Guías ========
class ConsultaGuiasPage:
    LOC_TBL = (By.ID, "listaConsultaGuias")
    LOC_TBL_ROWS = (By.CSS_SELECTOR, "#listaConsultaGuias tbody tr")
    LOC_DELEGACION = (By.ID, "selDelegacion")
    LOC_NOTARIO = (By.ID, "selNotario")
    LOC_BTN_CONSULTAR = (By.ID, "btnConsultar")
    LOC_PER_PAGE = (By.NAME, "listaConsultaGuias_length")
    LOC_NEXT = (By.ID, "listaConsultaGuias_next")

    def __init__(self, browser: Browser):
        self.b = browser
        self.d = browser.driver
        self.wait = browser.wait

    def open_from_menu(self):
        script = """
        const as = Array.from(document.querySelectorAll('a'));
        const el = as.find(a => a.textContent.trim().includes('Consulta Guías'));
        if (!el) throw new Error('No se encontró enlace Consulta Guías');
        el.click();
        """
        self.d.execute_script(script)
        self.wait.until(EC.presence_of_element_located(self.LOC_TBL))
        time.sleep(0.8)

    def aplicar_filtros(self, delegacion: str, notario: str, per_page_value: str = "100"):
        sel_deleg = self.wait.until(EC.presence_of_element_located(self.LOC_DELEGACION))
        Select(sel_deleg).select_by_visible_text(delegacion)

        sel_not = self.wait.until(EC.presence_of_element_located(self.LOC_NOTARIO))
        self.wait.until(lambda _: len(Select(sel_not).options) > 1)
        SelectHelper.select_option_relaxed(sel_not, notario)

        btn = self.wait.until(EC.element_to_be_clickable(self.LOC_BTN_CONSULTAR))
        btn.click()

        self.wait.until(EC.presence_of_element_located(self.LOC_TBL_ROWS))
        time.sleep(0.8)

        try:
            per_page = self.wait.until(EC.presence_of_element_located(self.LOC_PER_PAGE))
            Select(per_page).select_by_value(per_page_value)
            time.sleep(1.2)
            self.wait.until(EC.presence_of_element_located(self.LOC_TBL_ROWS))
        except Exception:
            pass

    def _primer_id_tabla(self) -> Optional[str]:
        try:
            fila = self.d.find_element(*self.LOC_TBL_ROWS)
            tds = fila.find_elements(By.TAG_NAME, "td")
            if len(tds) >= 2:
                return tds[1].text.strip()
        except Exception:
            return None
        return None

    def _esperar_cambio_pagina(self, id_anterior: Optional[str], timeout: float = 10.0) -> bool:
        ini = time.time()
        while time.time() - ini < timeout:
            nuevo = self._primer_id_tabla()
            if nuevo and nuevo != id_anterior:
                return True
            time.sleep(0.2)
        return True

    def _hay_siguiente(self) -> bool:
        try:
            btn = self.d.find_element(*self.LOC_NEXT)
            cls = btn.get_attribute("class") or ""
            return "disabled" not in cls
        except Exception:
            return False

    def _click_siguiente(self):
        btn = self.d.find_element(*self.LOC_NEXT)
        self.d.execute_script("arguments[0].click();", btn)

    def _extraer_pagina(self) -> List[Dict[str, str]]:
        filas = self.d.find_elements(*self.LOC_TBL_ROWS)
        datos: List[Dict[str, str]] = []
        for tr in filas:
            tds = tr.find_elements(By.TAG_NAME, "td")
            if len(tds) < 7: 
                continue
            enlace = tds[0].find_elements(By.TAG_NAME, "a")
            detalle_id = enlace[0].get_attribute("id").strip() if enlace else ""
            datos.append({
                "Detalle_ID": detalle_id,
                "Numero de guia": tds[1].text.strip(),
                "Nombre del notario": tds[2].text.strip(),
                "Estatus": tds[3].text.strip(),
                "Fecha de alta": tds[4].text.strip(),
                "Fecha de envio": tds[5].text.strip(),
                "Fecha modificación": tds[6].text.strip(),
            })
        return datos

    def extraer_todas(self) -> List[Dict[str, str]]:
        pagina, out = 1, []
        while True:
            self.wait.until(EC.presence_of_element_located(self.LOC_TBL_ROWS))
            time.sleep(0.25)
            out.extend(self._extraer_pagina())

            if not self._hay_siguiente():
                break
            id_ref = self._primer_id_tabla()
            self._click_siguiente()
            if not self._esperar_cambio_pagina(id_ref, 10):
                break
            pagina += 1
        return out
