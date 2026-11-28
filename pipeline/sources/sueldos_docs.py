"""Primary documents behind the hand-typed pay tables of data/sueldos/tablas.yaml.

Nothing here is parsed: the numbers are typed (or computed by a short script) into tablas.yaml and each row carries the
literal text it was read from in `comprobado`. These sources only download the documents, so that the Almanac
(sources.json) lists the exact file, its URL and its sha256, and so that `tests/test_sueldos.py` can re-check every
`comprobado` line against the cached document.

* hacienda_sepg: Ministerio de Hacienda, Secretaría de Estado de Presupuestos y Gastos (2026 amounts, RDL 14/2025).
* gencat_mossos: Generalitat de Catalunya, Mossos d'Esquadra pay tables (Socrata dataset 8avk-cyhk).
* boe_sueldos: BOE texts (RD 950/2005, Ley 29/2014, LO 9/2015, Ley 31/2022).
* ine_salarios: INE, Encuesta Anual de Estructura Salarial (table 28185), API JSON.
"""

from __future__ import annotations

from ..core.source import Source, SourceInfo

HEADERS = {"User-Agent": "spain-strategy-map/1.0 (open-source map project)"}

SEPG = "https://www.sepg.pap.hacienda.gob.es/sitios/sepg/es-ES/CostesPersonal/EstadisticasInformes/Documents/A%c3%91O%202026/"
HACIENDA_FILES = {
    "cuantias_2026.pdf": SEPG + "Cuant%c3%adas%20retributivas%20a%c3%b1o%202026.%20Real%20Decreto-ley%2014%202025%2c%20de%202%20de%20diciembre.pdf",
    "retribuciones_funcionario_2026.pdf": SEPG + "Retribuciones%20del%20personal%20funcionario%202026.%20Real%20Decreto-ley%2014%202025%2c%20de%202%20de%20diciembre..pdf",
}
MOSSOS_FILES = {
    "mossos_2026.json": "https://analisi.transparenciacatalunya.cat/resource/8avk-cyhk.json?any=2026&$limit=200",
    "mossos_metadata.json": "https://analisi.transparenciacatalunya.cat/api/views/8avk-cyhk.json",
}
BOE_FILES = {
    "rd_950_2005.html": "https://www.boe.es/eli/es/rd/2005/07/29/950/con",
    "ley_29_2014.html": "https://www.boe.es/eli/es/l/2014/11/28/29/con",
    "lo_9_2015.html": "https://www.boe.es/eli/es/lo/2015/07/28/9/con",
    "ley_31_2022.html": "https://www.boe.es/buscar/act.php?id=BOE-A-2022-22128",
}
INE_FILES = {"eaes_28185.json": "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/28185?nult=1"}


class _Documents(Source):
    FILES: dict[str, str] = {}
    VINTAGE = ""

    def fetch(self, force=False):
        for rel, url in self.FILES.items():
            self.download(url, rel, force=force, headers=HEADERS)

    def process(self):
        missing = [f for f in self.FILES if not (self.raw_dir / f).exists()]
        if missing:
            raise FileNotFoundError(f"{self.id}: {missing} not downloaded (run: fetch {self.id})")
        return {"vintage": self.VINTAGE, "_files": list(self.FILES)}


class HaciendaSepg(_Documents):
    FILES = HACIENDA_FILES
    VINTAGE = "Hacienda, retribuciones 2026 (Real Decreto-ley 14/2025)"
    info = SourceInfo(
        id="hacienda_sepg",
        title="Retribuciones 2026 del personal funcionario y cuantías retributivas (Real Decreto-ley 14/2025)",
        publisher="Ministerio de Hacienda, Secretaría de Estado de Presupuestos y Gastos, Dirección General de Costes de Personal",
        homepage="https://www.sepg.pap.hacienda.gob.es/sitios/sepg/es-ES/CostesPersonal/EstadisticasInformes/Paginas/EstadisticasInformes.aspx",
        license="Reutilización permitida, también comercial, citando el origen y la fecha de la última actualización y sin "
        "desnaturalizar el sentido de la información (aviso legal de Hacienda, condiciones generales de datos.gob.es/avisolegal). "
        "Origen de los datos: Ministerio de Hacienda. Los PDF no traen una cláusula propia.",
        description="Sueldo base y pagas extra por subgrupo, complemento de destino por nivel, retribuciones del Gobierno y "
        "sueldo base de jueces y fiscales, con efectos de 1 de enero de 2026.",
        used_for=["Panel de sueldos públicos"],
    )


class GencatMossos(_Documents):
    FILES = MOSSOS_FILES
    VINTAGE = "Generalitat de Catalunya, taules retributives dels Mossos d'Esquadra 2026 (dataset 8avk-cyhk)"
    info = SourceInfo(
        id="gencat_mossos",
        title="Taules retributives del cos de Mossos d'Esquadra de la Generalitat de Catalunya",
        publisher="Generalitat de Catalunya, Departament d'Economia i Finances",
        homepage="https://analisi.transparenciacatalunya.cat/d/8avk-cyhk",
        license="Llicència oberta d'ús d'informació - Catalunya (el metadato del conjunto dice «See Terms of Use» y no "
        "nombra la licencia). Atribución: Departament d'Economia i Finances, Generalitat de Catalunya.",
        description="Sueldo, complemento de destino y complemento específico de cada categoría de los Mossos d'Esquadra en 2026.",
        used_for=["Panel de sueldos públicos"],
    )


class BoeSueldos(_Documents):
    FILES = BOE_FILES
    VINTAGE = "BOE, textos consolidados (RD 950/2005, Ley 29/2014, LO 9/2015, Ley 31/2022)"
    info = SourceInfo(
        id="boe_sueldos",
        title="BOE: retribuciones de la Guardia Civil y la Policía Nacional, y tope de los cargos locales",
        publisher="Agencia Estatal Boletín Oficial del Estado",
        homepage="https://www.boe.es",
        license="Reutilización permitida, también comercial, citando «Basado en datos de la Agencia Estatal Boletín Oficial "
        "del Estado» (condiciones de reutilización del BOE). Los textos consolidados son meramente informativos y la Agencia "
        "no participa, patrocina ni apoya esta reutilización.",
        description="Real Decreto 950/2005 (niveles de destino y componente general del específico), Ley 29/2014 y Ley Orgánica "
        "9/2015 (subgrupos de clasificación) y disposición adicional 27 de la Ley 31/2022 (tope de los cargos locales).",
        used_for=["Panel de sueldos públicos", "Tope legal del sueldo del alcalde"],
    )


class IneSalarios(_Documents):
    FILES = INE_FILES
    VINTAGE = "INE, Encuesta Anual de Estructura Salarial 2024 (tabla 28185)"
    info = SourceInfo(
        id="ine_salarios",
        title="INE, Encuesta Anual de Estructura Salarial: salario medio por sección de actividad (tabla 28185)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/jaxiT3/Tabla.htm?t=28185",
        license="Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del "
        "sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización.",
        description="Salario medio bruto anual de 2024 por sección de actividad, con la administración pública, la educación "
        "y la sanidad (estas dos mezclan empleo público y privado).",
        used_for=["Panel de sueldos públicos"],
    )
