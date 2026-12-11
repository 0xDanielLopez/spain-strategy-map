# Spain Strategy Map

España municipio a municipio: un mapa con los límites reales de los 8.132 municipios, una ficha por municipio con
sus indicadores, buscador, comparador, secciones censales de Sevilla, Madrid, Barcelona y València y capas en directo,
todo a partir de datos públicos, la mayoría del INE (Instituto Nacional de Estadística).

**En vivo: https://0xdaniellopez.github.io/spain-strategy-map/**

El sitio tiene quince páginas sobre los mismos datos (más la de la ciudad y el directo):

- **Portada** (`web/index.html`, `web/informe/` y `web/data/informe.json`): el informe de España. Cifras clave, un
  mapa de los 8.132 municipios dibujado en canvas con 25 indicadores, la tabla de las comunidades autónomas y fichas de
  elecciones, historia, personajes (solo recuentos), terrorismo (solo totales nacionales) y servicios (hospitales y
  centrales nucleares). `informe.json` son agregados que genera `uv run python -m pipeline build informe`.
- **Mapa completo** (`web/mapa.html` y `web/home/`): un mapa a pantalla completa con los límites reales de los 8.132
  municipios, las ciudades con su cifra, una barra para cambiar de dato (25 indicadores), un panel que se abre al tocar
  un municipio y capas sobre el mapa (trenes de Renfe en directo, aeropuertos, puertos y Patrimonio Mundial). Los
  enlaces antiguos a la raíz (`#m=...`, `#v=...`) se redirigen aquí.
- **Sueldos públicos** (`web/sueldos.html`, `web/sueldos/`): el sueldo del alcalde de cada municipio frente al tope legal
  (`#m=<ine>` elige municipio) y lo que cobran Gobierno, autonomías, policía autonómica, justicia y funcionarios. Sin
  nombres de personas. `mapa.html#v=sueldos` redirige aquí.
- **Historia** (`web/historia.html`, `web/historia/`): la península corte a corte con eras, deslizador, ficha de lo que
  cambió, linajes e hitos (`#h=<año>`). `mapa.html#h=<año>` redirige aquí; la población por censo (`pob=1`) sigue en el mapa.
- **Personajes** (`web/personajes.html`, `web/personajes/`): mapa de municipios por número de personajes con artículo en Wikipedia y ficha
  (`#m=<ine>`): los más famosos de España o de la comunidad, tabla por comunidad y cómo se cuenta. `mapa.html#v=personajes` redirige aquí.
- **Terrorismo** (`web/terrorismo.html`, `web/terrorismo/`): víctimas mortales por municipio del atentado, gráfico anual y tabla por
  comunidad; toda cifra menor de 5 se muestra como 1-4, sin nombres ni detalle por atentado (`#m=<ine>`). `mapa.html#v=terrorismo` redirige aquí.
- **TV y radio en directo** (`web/tv.html`, `web/tv/`): un reproductor con guía de canales (mando) para los canales de TV de España con señal abierta, por ámbito (nacionales, autonómicas, locales, temáticas) y comunidad, con búsqueda, y la lista de emisoras de radio. Lee `web/data/canales.json` (TDTChannels, Apache 2.0). Cada señal se reproduce desde el servidor de su cadena; la web no aloja ni retransmite nada.
- **Servicios** (`web/servicios.html`, `web/servicios/`): los 848 hospitales y las centrales nucleares con sus zonas de 10 y 30 km, ficha del
  municipio o de la central (`#m=<ine>`, `#n=<id>`) y tabla por comunidad. Las capas `#ly=hospitals,nuclear` siguen en el mapa.
- **Gasto de los ayuntamientos** (`web/gasto-espana.html`, `web/gasto-espana/`): mapa de los municipios coloreado por el peso de una política de gasto (Hacienda, CONPREL, 2024; `data/gasto_municipios.json`), con el reparto de cada 100 euros del municipio elegido (`#m=<ine>&p=<política>`).
- **Gasto del Ayuntamiento de Sevilla** (`web/gasto.html`, `web/gasto/`): en qué gasta el Ayuntamiento y sus organismos (Hacienda, CONPREL), cada 100 euros por política de gasto con sus
  grupos y capítulos, el cuadre con la liquidación oficial y dos grandes proyectos con su fuente. Solo `data/gasto.json`. Enlazada desde `ciudad.html`.
- **Comparar** (`web/comparar.html`, `web/comparar/`): dos municipios lado a lado, indicador a indicador, con barras y
  un mapa pequeño con los dos (`#m=<ine>&c=<ine>`, las mismas claves que la comparación del mapa). Sin ganadores.
- **Tarjeta** (`web/tarjeta.html`, `web/tarjeta/`): una imagen vertical de 1080x1350 con el contorno real de un municipio (barra de escala y superficie) y 6 cifras,
  su puesto y su percentil, para descargar en PNG o compartir (`#m=<ine>`).
- **Vista 3D** (`web/vista3d.html`, `web/vista3d/`): el relieve de España en hexágonos de 10 km (altitud media, ETOPO1) y
  Sevilla en hexágonos de 150 m que suben según su población estimada (`#t=sevilla`); no son edificios.
- **Satélite** (`web/satelite.html`, `web/satelite/`): la ortofoto del IGN (PNOA) con los límites de los 8.132 municipios, en tres vistas (Foto, Foto con calles, Callejero). El botón
  **Capas** abre seis capas de puntos (patrimonio mundial, aeropuertos, puertos, estaciones de tren, centrales eléctricas y nucleares; `data/satelite/<capa>.json`, que se pide al encender la capa);
  un clic en un punto abre su ficha y la del municipio lleva población, densidad y renta (`data/satelite/cifras.json`). Las capas encendidas no se guardan en la URL (`#m=<ine>`).
  El mismo botón ofrece tres **mapas temáticos** oficiales, de uno en uno (usos del suelo, zonas inundables de los ríos con escenarios de 10, 100 y 500 años, altitud), con su leyenda y un control de opacidad; el servicio se pide solo al elegir el mapa y tampoco se guarda en la URL.
- **Ficha de municipio** ([municipio.html](https://0xdaniellopez.github.io/spain-strategy-map/municipio.html#m=41091)):
  todos los indicadores de un municipio con su referencia, la evolución de la renta desde 2015 y municipios parecidos.
- **Mapa de estrategia** ([estrategia.html](https://0xdaniellopez.github.io/spain-strategy-map/estrategia.html)): una
  versión secundaria, en forma de juego, del mismo mapa (ver la sección "Mapa de estrategia" más abajo). Los enlaces
  antiguos a la raíz (`?scope=sevilla`, `#lens=...`) se abren en el mapa completo.

El informe, el mapa y la ficha leen `web/data/simple.json`, que genera `uv run python -m pipeline build simple`.

Este proyecto es un fork de [usaciv](https://karpathy.ai/usaciv/), de Andrej Karpathy (licencia MIT), que dibuja
Estados Unidos de la misma forma. Mantengo su pipeline, su rejilla hexagonal y el arte del mapa, y cambio los datos de
EE. UU. por datos abiertos de España y de Europa.

## Mapa de estrategia (secundario)

España dibujada como un mapa de estrategia 4X: terreno en hexágonos, relieve, cobertura del suelo, lentes con datos del INE por municipio y las 68 áreas urbanas funcionales como ciudades. Vive en `estrategia.html`.

### Estado

Fases F0 (mapa base), F1 (lentes del INE), F2 (ciudades), F3 (capas del mapa) y F4 (Consejeros y vista de ciudad).

- Hexágonos de 10 km de radio (unos 260 km2 cada uno, unos 1.950 de tierra en España).
- Tierra y agua, relieve (llano, colinas, montañas, picos) y cobertura del suelo en cada hexágono.
- Las 19 comunidades y ciudades autónomas como primer nivel y los 8.132 municipios como segundo.
- Canarias en un recuadro, como en los mapas impresos de España.
- Ceuta, Melilla y las islas pequeñas tienen al menos un hexágono cada una. Es una excepción cartográfica: un
  hexágono es mucho más grande que Ceuta o Melilla.

- 12 lentes: densidad, crecimiento 2021-2026, edad media, mayores de 65 años, nacionalidad extranjera, tamaño del
  hogar, renta neta por persona, población bajo el 60 % de la mediana, estudios superiores, arbolado, cultivos y
  construido.
- Buscador de ciudades, comunidades y de los 8.132 municipios.
- 68 ciudades: las áreas urbanas funcionales del INE, con población, crecimiento, renta media por persona, ocupados
  por sector y cinco rendimientos (comida, producción, ciencia, cultura y oro). Las 19 comunidades tienen los mismos
  datos.

- Vista de ciudad: el área urbana en el mapa, sus habitantes (edad, estudios, nacionalidad), especializaciones
  (sectores con más peso que en España entre los ocupados que viven allí), economía, empleo y áreas comparables.
- Cinco Consejeros: economía, población, formación y perfil profesional, territorio y un explorador de ciudades,
  comunidades y municipios.

- Capas del mapa: red principal esquemática de carreteras y ferrocarril, puertos y aeropuertos (con pasajeros
  por aeropuerto, sin toneladas en los puertos), centrales nucleares, hidroeléctricas y de gas del inventario de 2021, estaciones de tren de Renfe (Cercanías y Larga y Media Distancia), radares fijos y de tramo de la DGT (sin Cataluña ni País Vasco), puntos de recarga eléctrica del MITERD, zonas de baño y depuradoras del MITECO, y patrimonio mundial y parques
  nacionales. Tres Consejeros más: energía, infraestructuras y patrimonio y parques.

- Nuevas lentes: vivienda (viviendas no principales y turísticas del Censo 2021 y de la estadística experimental del INE, plazas turísticas, viviendas por km2), población (llegadas desde el extranjero, variación de extranjeros 2021-2026, nacidos en el extranjero) y seguridad (infracciones penales y robos con fuerza en domicilios por 1.000 habitantes). La seguridad solo cubre los 427 municipios que publica Interior, así que muchos hexágonos salen sin dato, nunca con 0. Son hechos registrados por la policía, no miden la seguridad real ni cuentan a la población flotante.
- Tres lentes de contratación pública en Prosperidad (año 2025, ayuntamientos y sus organismos autónomos, sin contratos menores): importe adjudicado por habitante (importe adjudicado, no gasto; un acuerdo marco y los contratos basados en él se suman los dos), lotes con una sola oferta (solo procedimientos con competencia, sin acuerdos marco ni sistemas dinámicos) y negociado sin publicidad. Solo agregados: no se guarda ni se publica quién ganó. Sin dato en Cataluña, País Vasco, Navarra y parte de Galicia y donde el municipio contrata fuera de las plataformas; los porcentajes piden al menos 10 lotes por hexágono.
- Paro registrado (SEPE): lente en Prosperidad e indicador de la portada, personas apuntadas como demandantes de empleo sobre la población de 15 a 64 años del último mes publicado. Es paro registrado, no la tasa de la EPA. El SEPE oculta las cifras de 1 a 4 personas: esos municipios salen sin dato, nunca con 0.
- Consejero de Transparencia (Escribano Mayor): seguridad por territorio y municipio, disposiciones del BOJA y contratación menor de la Junta de Andalucía. Solo agregados: no publico nombres de personas ni de adjudicatarios, ni textos de anuncios. Ver [PRIVACY.md](PRIVACY.md).
- Deslizador de años en cinco lentes: renta, edad media, mayores de 65 y tamaño del hogar de 2015 a 2024, y densidad de 2021 a 2026. Todos los años usan la misma escala de color, para poder compararlos. La renta va en euros de cada año, sin ajustar por inflación. El año queda en el enlace (`#lens=income&y=2019`).
- Consejero Comparar: los 8 municipios más parecidos a uno (distancia entre indicadores del INE estandarizados; es un parecido estadístico, no una valoración) y dos municipios cara a cara, indicador a indicador, con la mediana de España.
- Mapas de ciudad con hexágonos de 150 a 300 m y secciones censales (ver "Mapas de ciudad").

Los Consejeros de defensa y prosperidad siguen ocultos: no tengo datos abiertos para ellos. Los pasajeros de los aeropuertos vienen de Eurostat (a partir de datos de Aena); no uso toneladas de los puertos, porque vienen de Puertos del Estado.

### Qué no cuentan las capas

- La red de carreteras y ferrocarril es arte de mapa de Natural Earth, no estadística.
- Los pasajeros de cada aeropuerto cuentan llegadas más salidas (Eurostat, a partir de datos de Aena). Los puertos siguen sin toneladas.
- Las centrales vienen del inventario de WRI de 2021, que ya no se actualiza. Dejo fuera el carbón y el petróleo,
  porque la mayoría de esas centrales ha cerrado desde entonces, y la eólica y la solar, porque el inventario de 2021
  está muy incompleto. Las sumas son de las centrales representadas, no la potencia instalada de España.
- Un bien del patrimonio mundial formado por muchos lugares (como el Camino de Santiago) sale con un punto
  representativo. Dos bienes compartidos con otros países no tienen punto en España.

### Rendimientos de las ciudades

- Comida, producción, ciencia y cultura cuentan ocupados por sector (CNAE) según dónde viven, del Censo anual de
  población 2024: comida = agricultura; producción = industria, energía, agua y construcción; ciencia = información y
  comunicaciones y actividades profesionales y científicas; cultura = actividades artísticas y recreativas.
- El oro es el PIB. Para las comunidades y España es el PIB publicado por el INE. Para las ciudades es un PIB
  provincial imputado: reparto el PIB de cada provincia entre sus municipios según sus ocupados y sumo los municipios
  del área. No es un PIB municipal medido, así que no comparo ciudades por PIB por habitante.

### Cómo se reparten los datos municipales

Cada municipio se reparte entre los hexágonos que toca según su superficie: cuento los puntos de una retícula de 1 km
de cada hexágono que caen en cada municipio. Así la población total de los hexágonos es igual a la de los municipios.
Esto supone que la población está repartida por igual dentro del término municipal, así que un municipio grande con
la ciudad en un extremo reparte su población también por el campo.

Las tasas y las medias de un hexágono salen de sumar numeradores y denominadores de sus municipios: la edad media se
pondera por habitantes, el tamaño del hogar por hogares y los estudios por la población de 15 años o más. Un hexágono
sale sin dato si los municipios con dato tienen menos del 90 % de su población. Por eso la pobreza y los estudios
superiores salen sin dato en muchas zonas rurales: el INE no publica esos datos en muchos municipios pequeños.

## Cómo ejecutarlo

Necesitas Python 3.11 o superior y [uv](https://docs.astral.sh/uv/). El pipeline usa solo la biblioteca estándar.

```bash
uv run python -m pipeline all       # descarga, procesa, construye y comprueba (la primera vez baja unos 3 GB)
uv run python -m pipeline serve     # abre http://127.0.0.1:8765
```

`uv run python -m pipeline all --offline` reconstruye con las descargas en caché, sin red.
`uv run python -m unittest discover -s tests` ejecuta los tests.

## Mapas de ciudad

Además del mapa de España hay una versión por ciudad: el mismo mapa de hexágonos, pero con hexágonos de 150 a 300 m y con los distritos de la ciudad en lugar de las comunidades. Se abre desde el panel de cada ciudad o en `estrategia.html?scope=sevilla`, `estrategia.html?scope=madrid` o `estrategia.html?scope=madrid-auf` (el área urbana de Madrid, con hexágonos de 1,2 km y municipios). La portada tiene Sevilla, Madrid, Barcelona y València por secciones censales (`./#m=<código>&sec=1`).

Sevilla es la ciudad donde pruebo primero lo que es propio de una ciudad: sus 11 distritos con nombre, el Guadalquivir y la dársena como agua, y las viviendas turísticas por sección censal (estadística experimental del INE a partir de anuncios; no es un registro de licencias). Lo que funciona allí pasa después al resto de ciudades.

La página de la ciudad (`ciudad.html#c=41091`) suma estas capas: el río, la dársena y los canales como agua (DERA, Hidrografía, Junta de Andalucía, CC BY 4.0), los barrios (ide.SEVILLA, Barrios de Sevilla, CC BY 4.0; solo contorno y nombre, nunca una unidad de datos) las líneas de autobús y tranvía de TUSSAM en Sevilla (sección "Líneas de autobús": lista por familia, recorrido de la línea elegida y primer y último autobús, salidas de lunes a jueves, viernes, sábado y domingo o festivo; el recorrido une las paradas con rectas, no es el trazado de la calle; datos del NAP, con `NAP_API_KEY` en el entorno para descargarlos) y la subida del alquiler desde 2015 por distrito (INE, Índice de Precios de Vivienda en Alquiler, tabla 59061: un índice con base 2015 = 100 en cada distrito, no euros, y no se comparan niveles entre distritos).

Fuera del municipio el mapa dibuja el terreno real en tono apagado, o el mar en las ciudades de costa. En una ciudad de interior un río que sale del mapa nunca se dibuja como mar.

**Los valores son estimaciones.** El INE publica los datos por sección censal, no por hexágono. Reparto los habitantes de cada sección entre sus hexágonos según el suelo construido (clase 50 de ESA WorldCover, vista general de unos 74 m) y calculo cada lente a partir de ese reparto. Un hexágono queda sin dato cuando las secciones que concentran menos del 90 % de sus habitantes no tienen el valor, y donde no hay suelo construido no hay habitantes ni dato. Solo uso agregados por sección, distrito y municipio, nada sobre personas.

Fuentes: INE (seccionado censal 2026, Atlas de distribución de renta de los hogares y Censo anual de población) y ESA WorldCover 10 m 2021 (CC BY 4.0). Las ciudades se definen en `pipeline/scopes.py`: añadir una es añadir una entrada.

```bash
uv run python -m pipeline city --only sevilla   # o madrid, madrid-auf...; `city all` construye las 69 (menos de 3 GB de memoria)
uv run python -m pipeline city all --plan      # solo el plan: radio y hexágonos previstos por ciudad
uv run python -m pipeline check            # incluye las comprobaciones de web/data/city/
```

Los ficheros salen en `web/data/city/<id>/` y no tocan los del mapa de España. Necesitan en `data/raw/` el seccionado y las tablas del INE (ver `docs/DATA_CONTRACTS.md`, "City scopes").

## Fuentes de datos y licencias

| Datos | Editor | Licencia | Uso |
|---|---|---|---|
| [LAU 2024, 1:1 millón](https://ec.europa.eu/eurostat/web/gisco/geodata/statistical-units/local-administrative-units) | Eurostat GISCO | © EuroGeographics para los límites administrativos. Uso no comercial, con este aviso visible en el mapa | Tierra y agua, municipios, comunidades autónomas, contorno de la tarjeta (`web/data/silueta/`), límites de la página Satélite (`web/data/municipios_geo.json`) |
| [PNOA, ortofoto de máxima actualidad (WMTS)](https://www.ign.es/wmts/pnoa-ma) | Instituto Geográfico Nacional | CC BY 4.0 (scne.es), con la atribución visible en el mapa | Fondo de la página Satélite: cada navegador pide las imágenes directamente al IGN |
| [IGN Base, callejero (WMTS)](https://www.ign.es/wmts/ign-base) | Instituto Geográfico Nacional | CC BY 4.0 (scne.es), con la atribución visible en el mapa cuando la vista está activa | Vistas «Foto con calles» (capa IGNBaseOrto) y «Callejero» (capa IGNBase-gris) de la página Satélite: cada navegador pide las imágenes directamente al IGN |
| [Usos del suelo (WMS, ocupación del suelo)](https://servicios.idee.es/wms-inspire/ocupacion-suelo) | Instituto Geográfico Nacional, Sistema Cartográfico Nacional | CC BY 4.0 (scne.es), con la atribución visible en el mapa mientras está activo | Mapa temático «Usos del suelo» de la página Satélite (capa LU.ExistingLandUse: CORINE 2018, SIOSE 2014 y SIOSE de Alta Resolución 2017 según el zoom): cada navegador pide las imágenes directamente a IDEE |
| [Zonas inundables, peligrosidad fluvial (WMS)](https://servicios.idee.es/wms-inspire/riesgos-naturales/inundaciones) | Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO) | Uso libre citando al Ministerio como autor y propietario de la información, con la atribución visible en el mapa mientras está activo | Mapa temático «Zonas inundables (ríos)» de la página Satélite (capas NZ.Flood.FluvialT10, T100 y T500): cada navegador pide las imágenes directamente a IDEE |
| [Altitud, Modelo Digital del Terreno (WMTS)](https://servicios.idee.es/wmts/mdt) | Instituto Geográfico Nacional | CC BY 4.0 (scne.es), con la atribución visible en el mapa mientras está activo | Mapa temático «Altitud» de la página Satélite (capa EL.ElevationGridCoverage): cada navegador pide las imágenes directamente a IDEE |
| [ESA WorldCover 10 m 2021 v200](https://esa-worldcover.org/) | Agencia Espacial Europea | CC BY 4.0. © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium. Zanaga et al. 2022, doi:10.5281/zenodo.7254221 | Cobertura del suelo de cada hexágono |
| [DERA Hidrografía (superficies de agua)](https://www.juntadeandalucia.es/institutodeestadisticaycartografia/dega/datos-espaciales-de-referencia-de-andalucia-dera) | Instituto de Estadística y Cartografía de Andalucía, Junta de Andalucía | CC BY 4.0. Fuente: Instituto de Estadística y Cartografía de Andalucía, Junta de Andalucía (DERA, Hidrografía) | Agua estrecha (dársenas, cauces) en los mapas de ciudad de Andalucía |
| [Vías ciclistas y Aparcabicicletas de Sevilla (ide.SEVILLA)](https://www.arcgis.com/home/item.html?id=07194227d220444a95b18f1bdd4cbb43) | Ayuntamiento de Sevilla, Gerencia de Urbanismo (ide.SEVILLA) | Carril bici: CC BY 4.0. Aparcabicicletas: CC BY (la ficha dice 4.0 y enlaza la 3.0). Fuente: Ayuntamiento de Sevilla, ide.SEVILLA | Lentes de carril bici y aparcabicicletas del mapa de ciudad de Sevilla y informe de la ciudad (`web/data/ciudad/41091.json`, página `ciudad.html#c=41091`): kilómetros de carril y aparcabicis por distrito, en las mismas coordenadas que las secciones |
| [TUSSAM, horarios de autobús y tranvía de Sevilla (GTFS)](https://nap.transportes.gob.es/Files/Detail/1369) | TUSSAM, vía el Punto de Acceso Nacional de Transporte Multimodal (Ministerio de Transportes y Movilidad Sostenible) | [Licencia de datos abiertos del Ministerio de Transportes y Movilidad Sostenible (LDA)](https://nap.transportes.gob.es/licencia-datos): cita al Ministerio, "datos explotados" y "Powered by MITRAMS" con enlace en la página | Líneas, paradas y salidas por tipo de día para la sección "Líneas de autobús" de la página de Sevilla. Necesita la clave del NAP en `NAP_API_KEY` |
| [Viviendas turísticas, estadística experimental](https://www.ine.es/experimental/experimental.htm) (tabla por sección censal, mayo de 2026) | INE | CC BY 4.0. Fuente: INE, www.ine.es | Informe de la ciudad (`web/data/ciudad/41091.json`): viviendas turísticas, plazas y peso sobre las viviendas de cada sección y distrito de Sevilla. El total de viviendas se deduce del porcentaje del INE, así que el peso se calcula solo sobre las secciones con viviendas turísticas |
| [ETOPO1](https://www.ncei.noaa.gov/products/etopo-global-relief-model) vía NOAA ERDDAP | NOAA NCEI | Dominio público | Relieve, profundidad del mar |
| [Natural Earth 1:50m](https://www.naturalearthdata.com/) | Natural Earth | Dominio público | Países vecinos, lagos, ríos, contorno del mapa de la Flota (`web/data/flota_mapa.json`) |
| [INE](https://www.ine.es): Censo anual de población (tabla 73027), Atlas de distribución de renta de los hogares (30824, 30829, 30832), nivel de estudios (66620) | Instituto Nacional de Estadística | Reutilización permitida citando la fuente | Lentes por municipio; en la portada, hogares de una sola persona y menores de 18 años (30832) y, en el panel de pobreza, renta alta y pobreza severa (30829) |
| INE: áreas urbanas funcionales 2026, ocupados por sector (69992, 70002, 69968), Contabilidad Regional (80109) | Instituto Nacional de Estadística | Reutilización permitida citando la fuente | Ciudades, rendimientos y PIB |
| [Natural Earth 1:10m](https://www.naturalearthdata.com/) carreteras, ferrocarril y puertos | Natural Earth | Dominio público | Red principal esquemática, puertos |
| [OurAirports](https://ourairports.com/data/) | OurAirports | Dominio público | Aeropuertos |
| [Eurostat avia_paoa](https://ec.europa.eu/eurostat/databrowser/view/avia_paoa/default/table) | Eurostat (datos de Aena) | Reutilización citando la fuente | Pasajeros por aeropuerto |
| [Global Power Plant Database v1.3](https://datasets.wri.org/dataset/globalpowerplantdatabase) (2021) | World Resources Institute | CC BY 4.0 | Centrales nucleares, hidroeléctricas y de gas |
| [Centrales nucleares de España](https://www.miteco.gob.es/es/energia/nuclear/centrales/espana.html) (fichero `data/nucleares/centrales.yaml`, revisado el 28-11-2026) | MITECO, BOE (7º Plan General de Residuos Radiactivos y Orden TED/864/2026), Enresa, World Nuclear Association; coordenadas de Wikidata | Hechos con fuente en el fichero; Wikidata CC0 | Capa de centrales nucleares: reactores, potencia neta, cierre real o previsto y zonas de emergencia del PLABEN |
| [GTFS estático de Renfe](https://data.renfe.com/) (Cercanías y Larga y Media Distancia) | Renfe Operadora | CC BY 4.0 | Capa de estaciones de tren |
| [Radares fijos DGT](https://nap.dgt.es/en/dataset/radares-fijos-dgt) (DATEX II, Punto de Acceso Nacional de Tráfico) | Dirección General de Tráfico | CC BY ([aviso legal](https://www.dgt.es/contenido/aviso-legal/)) | Capa de radares: carretera, punto kilométrico, tipo y sentido |
| [Puntos de recarga eléctrica](https://nap.dgt.es/en/dataset/puntos-de-recarga-electrica-para-vehiculos) (DATEX II 3, Punto de Acceso Nacional de Tráfico) | Ministerio para la Transición Ecológica y el Reto Demográfico (MITERD), publicado por la DGT | CC BY 4.0 (registro del MITERD en el [catálogo CODSI](https://www.idee.es/csw-codsi-idee/srv/api/records/spaminPuntosRecarga/formatters/xml): "MITERD CC BY 4.0") | Capa de puntos de recarga: operador, municipio, potencia máxima, puntos y conectores |
| [Censo de zonas de aguas de baño 2025](https://nayadeciudadano.sanidad.gob.es/) (datos de Náyade, Ministerio de Sanidad) | MITECO | Aviso legal del MITECO (Ley 37/2007): reutilización citando la fuente, no es CC BY ([aviso legal](https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html)) | Capa "Zonas de baño": 2.296 zonas vivas por tipo (costa, río, lago, transición) |
| [Depuradoras de aguas residuales urbanas](https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/situacion-q2023.html) (cuestionario 2023 de la Directiva 91/271/CEE) | MITECO | Aviso legal del MITECO (Ley 37/2007): reutilización citando la fuente, no es CC BY ([aviso legal](https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html)) | Capa "Depuradoras": 2.139 plantas con carga, capacidad, tratamiento y rendimiento declarado |
| [TDTChannels](https://github.com/LaQuay/TDTChannels) (listas `tv.json` y `radio.json` de canales de televisión y radio de España) | TDTChannels (LaQuay y colaboradores) | Apache-2.0 ([licencia](https://github.com/LaQuay/TDTChannels/blob/master/LICENSE)); las señales son de cada cadena y se reproducen desde su servidor, esta web no aloja ni retransmite nada | Lista de canales con señal directa (`web/data/canales.json`): 219 de TV y 899 de radio (dejo fuera 48 de TV cuya señal no se reproduce desde la web, según `tools/probe_canales.py`), por ámbito (nacional, autonómico, local, temático) y comunidad. Solo nombres y direcciones de las señales, sin logos |
| [Wikidata](https://www.wikidata.org/) | Wikimedia | CC0 | Patrimonio mundial y parques nacionales |
| [Wikidata](https://www.wikidata.org/) | Wikimedia | CC0 | Personajes nacidos en cada municipio (artículos en Wikipedia) |
| [Balance de Criminalidad](https://estadisticasdecriminalidad.ses.mir.es/) (cierres 2024 y 2025) | Ministerio del Interior, Portal Estadístico de Criminalidad | Reutilización comercial y no comercial, sin alterar el sentido de los datos. Origen de los datos: Portal Estadístico de Criminalidad. Interior no participa ni apoya este proyecto | Infracciones penales por tipo, en 427 municipios, provincias y comunidades |
| [SEPE](https://sede.sepe.gob.es/portalSede/datos-abiertos/): paro registrado por municipios, y INE: población por grupos de edad (68535) | Servicio Público de Empleo Estatal; Instituto Nacional de Estadística | Reutilización comercial y no comercial, sin desnaturalizar los datos, con la cita "Origen de los datos: Servicio Público de Empleo Estatal" y la fecha. El SEPE no participa ni apoya este proyecto | Lente y indicador de paro registrado (sobre la población de 15 a 64 años; sin dato donde el SEPE oculta las cifras de menos de 5 personas) |
| INE: viviendas del Censo 2021 (59525) y viviendas turísticas, estadística experimental (39363) | Instituto Nacional de Estadística | Reutilización permitida citando la fuente | Lentes de vivienda |
| INE: extranjeros y nacidos en el extranjero por municipio (65032, 65031), inmigración desde el extranjero (69696) | Instituto Nacional de Estadística | Reutilización permitida citando la fuente | Lentes de población y mapa de municipios |
| [Plataforma de Contratación del Sector Público](https://contrataciondelestado.es/wps/portal/DatosAbiertos): adjudicaciones de 2025 de los perfiles del contratante (las plataformas autonómicas agregadas se leen, pero en 2025 no aportan lotes porque publican sin fecha de adjudicación), sin contratos menores | Ministerio de Hacienda, Plataforma de Contratación del Sector Público | Datos abiertos del sector público, reutilización con cita de la fuente (Ley 37/2007) | Lentes de contratación de ayuntamientos: importe adjudicado por habitante, lotes con una sola oferta y negociado sin publicidad. Solo agregados por municipio: no guardo ni publico quién ganó cada contrato |
| [DIR3, listado de unidades de las entidades locales](https://administracionelectronica.gob.es/ctt/dir3/descargas) | Agencia Estatal de Administración Digital, Ministerio para la Transformación Digital y de la Función Pública | Reutilización con cita de la fuente, sin desnaturalizar los datos (Ley 37/2007). Origen de los datos: Agencia Estatal de Administración Digital del Ministerio para la Transformación Digital y de la Función Pública. El Ministerio no participa, patrocina ni apoya este proyecto | NIF y código DIR3 de cada ayuntamiento y de sus organismos autónomos (sin las unidades con NIF de sociedad, fundación o asociación), para asignar cada contrato a su municipio (nunca por el nombre) |
| [BOJA, API de datos abiertos](https://www.juntadeandalucia.es/boja) | Junta de Andalucía | CC BY 4.0 | Recuento de disposiciones por año, sección y organismo (sin títulos ni textos) |
| Contratación menor de la Junta de Andalucía, 2024 y 2025 | Junta de Andalucía, Plataforma de Contratación | CC BY 4.0 | Contratos, euros y ofertas únicas por provincia y órgano (sin adjudicatarios) |
| [INE, Índice de Precios de Vivienda en Alquiler (IPVA), tablas 59060 y 59058](https://www.ine.es/jaxiT3/Tabla.htm?t=59060) | Instituto Nacional de Estadística (INE) | Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización | Subida del alquiler desde 2015 (índice base 2015 = 100, datos tributarios) en los municipios de más de 10.000 habitantes, provincias y España |
| [INE, Estadística de Migraciones y Cambios de Residencia, saldo migratorio por municipios (tabla 69767)](https://www.ine.es/jaxiT3/Tabla.htm?t=69767) | Instituto Nacional de Estadística (INE) | Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización. | Portada: saldo migratorio con el resto de España |
| [INE, Censo anual de población, relación con la actividad (tablas 67078 y 67080)](https://www.ine.es/jaxiT3/Tabla.htm?t=67078) | Instituto Nacional de Estadística (INE) | Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización. | Portada: tasa de paro del Censo (no es el paro registrado del SEPE) y tasa de empleo en el panel |
| [INE, Atlas de distribución de renta de los hogares, desigualdad (tabla 37677)](https://www.ine.es/jaxiT3/Tabla.htm?t=37677) | Instituto Nacional de Estadística (INE) | Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización. | Portada: índice de Gini por municipio (provincias y España: mediana de los municipios) y relación P80/P20 en el panel |
| [INE, Atlas de distribución de renta de los hogares, origen de los ingresos (tabla 30825)](https://www.ine.es/jaxiT3/Tabla.htm?t=30825) | Instituto Nacional de Estadística (INE) | Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización. | Portada: ingresos que vienen de pensiones y reparto entre las cinco fuentes en el panel |
| [INE, Directorio Central de Empresas (DIRCE), empresas por municipio (tabla 4721)](https://www.ine.es/jaxiT3/Tabla.htm?t=4721) | Instituto Nacional de Estadística (INE) | Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización. | Portada: empresas por 1.000 habitantes (empresas activas a 1 de enero de 2025 entre habitantes de 2025; cada empresa cuenta en el municipio de su sede) y peso de comercio, transporte y hostelería, industria y construcción en el panel |
| [Cobertura de banda ancha fija y móvil 2021-2025](https://digital.gob.es/telecomunicaciones-infraestructuras-digitales/areas-interes/banda-ancha/informacion-cobertura/informes-cobertura/informe-cobertura-2025) (catálogo: [datos.gob.es](https://datos.gob.es/es/catalogo/e05251701-base-de-datos-historica-desde-2013-a2020-de-cobertura-banda-ancha-fija-y-movil)) | Ministerio para la Transformación Digital y de la Función Pública | Reutilización permitida, también comercial, citando el origen. Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública. El Ministerio no participa, patrocina ni apoya esta reutilización. | Ficha del municipio: cobertura de fibra y de red fija de 100 Mbps o más (% de hogares del Censo de 2021) y de 5G (% de la población) a junio de 2025; es cobertura, no contratación |
| [Afiliados a la Seguridad Social por municipio, último día del mes](https://www.seg-social.es/wps/portal/wss/internet/EstadisticasPresupuestosEstudios/Estadisticas/EST8/EST10/EST305/c43ad8ea-fe79-4329-ac8e-e5758f3c4d7a/6609c55f-65e4-4e64-b1ab-8917fce27a84) | Seguridad Social | Reutilización permitida, también comercial, citando la fuente, indicando la fecha de la última actualización y sin alterar el contenido (aviso legal de seg-social.es). Origen de los datos: Seguridad Social | Ficha del municipio: afiliados en alta (octubre de 2026), del Régimen General y autónomos, bajo el paro registrado. Es un recuento: la fuente no dice si el municipio es el del centro de trabajo o el de residencia, así que no se divide entre los habitantes. Las cifras de 1 a 4 personas salen ocultas |
| [AEAT, Estadística de los declarantes del IRPF por municipios, ejercicio 2024](https://sede.agenciatributaria.gob.es/Sede/datosabiertos/catalogo/hacienda/Estadistica_de_los_declarantes_del_IRPF_por_municipios.shtml) (anexos XLSX «Datos estadísticos base» y lista de municipios de más de 1.000 habitantes de sus páginas) | Agencia Estatal de Administración Tributaria (AEAT) | Reutilización permitida, también comercial, citando la fuente, indicando la fecha de la última actualización y sin desnaturalizar el contenido ([aviso legal de la AEAT](https://sede.agenciatributaria.gob.es/Sede/condiciones-uso-sede-electronica/aviso-legal/utilizacion-informacion-contenida-web-aeat.html)). Origen de los datos: Agencia Tributaria (ficheros del 17-09-2026, páginas del 09-10-2026) | Ficha del municipio: declaraciones del IRPF y renta bruta y disponible media por declaración (bajo la renta). Es por declaración, no por persona ni por hogar: una declaración conjunta cuenta una vez. Solo municipios de más de 1.000 habitantes del territorio fiscal común (sin País Vasco ni Navarra); los demás salen «sin dato en esta estadística». La media es el importe entre las declaraciones, como la AEAT, y coincide con la que imprime en sus páginas |
| [ISPA 2025](https://digital.gob.es/funcion-publica/dgfp/espacio-ispa/estadisticas/informac_estad_2024), retribuciones de 2024 | Ministerio para la Transformación Digital y de la Función Pública | Reutilización permitida, también comercial, citando el origen y la fecha de la última actualización. Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública (ficheros actualizados el 13-11-2026 los alcaldes, el 19-05-2026 los ayuntamientos sin remitir y el 25-09-2025 los cargos y el funcionariado autonómicos). El Ministerio no participa, patrocina ni apoya este proyecto | Sueldo del alcalde por municipio y cargos autonómicos. Los ficheros no traen nombres y no añado ninguno |
| [Resultados Electorales](https://datos.gob.es/es/catalogo/e00003801-resultados-electorales): municipales de 2023 y 2019 por municipio | Ministerio del Interior | CC BY 4.0. Origen de los datos: Ministerio del Interior (ficheros del 26-06-2026). No incluye el voto CERA (residentes en el extranjero) | Participación en las municipales de 2023 (indicador de la portada) y resultados por municipio (`elecciones.json`): electores, votantes, votos y concejales por candidatura. Sin nombres de personas: los candidatos independientes se agrupan. El servidor de Interior envía la cadena de certificados incompleta: la verificación TLS sigue activa y el certificado intermedio que falta (FNMT, de su URL AIA) está en `pipeline/certs/` |
| [Resultados Electorales](https://datos.gob.es/es/catalogo/e00003801-resultados-electorales): municipales de 1979 por municipio (los mismos ficheros) | Ministerio del Interior | CC BY 4.0. Origen de los datos: Ministerio del Interior (ficheros del 26-06-2026). No incluye voto CERA. Los municipios fusionados desde 1979 se emparejan con el cruce de mapSpainHist (Vall Prat 2026, CC BY 4.0) | Resultados de las municipales del 3 de abril de 1979 por municipio (`elecciones_1979.json`, fichero aparte de `elecciones.json`): electores, votantes, votos y concejales por candidatura, lista más votada y empates. Sin nombres de personas. Faltan los municipios que el fichero no trae (la mitad de Ávila, entre otros) |
| [Resultados Electorales](https://datos.gob.es/es/catalogo/e00003801-resultados-electorales): referendos de 1976, 1978, 1986 y 2005 y las 16 generales al Congreso (1977-2023) por provincia, ficheros `Referendum.xlsx` y `Elecciones-Congreso.xlsx` | Ministerio del Interior | CC BY 4.0. Origen de los datos: Ministerio del Interior (ficheros del 26-06-2026; fecha de actualización de la distribución del Congreso en datos.gob.es: 01-01-2024; la de Referéndum no consta; ficha del conjunto: 21-08-2026). Interior no publica suma de control: los ficheros están fijados por el sha256 de la copia del 29-11-2026. Solo partidos y coaliciones, nunca nombres de personas | Voto histórico por provincia (`historia_votos.json`) |
| [Retribuciones 2026 del personal funcionario y cuantías retributivas](https://www.sepg.pap.hacienda.gob.es/sitios/sepg/es-ES/CostesPersonal/EstadisticasInformes/Paginas/EstadisticasInformes.aspx) (Real Decreto-ley 14/2025) | Ministerio de Hacienda, Secretaría de Estado de Presupuestos y Gastos | Reutilización permitida, también comercial, citando el origen y la fecha, sin desnaturalizar los datos. Origen de los datos: Ministerio de Hacienda. Los PDF no traen cláusula propia | Sueldo base, complemento de destino, Gobierno y jueces |
| [Deuda viva de las entidades locales](https://www.hacienda.gob.es/es-ES/CDI/Paginas/SistemasFinanciacionDeuda/InformacionEELLs/DeudaViva.aspx): ayuntamientos a 31 de diciembre, 2021-2025 | Ministerio de Hacienda (Central de Información) | Reutilización permitida, también comercial, citando el origen y la fecha de la última actualización (fichero de 30-06-2026), sin desnaturalizar los datos. Origen de los datos: Ministerio de Hacienda | Deuda viva y por habitante de cada ayuntamiento, y por comunidad (vista Transparencia) |
| [mapSpainHist, población por censo](https://zenodo.org/records/23663208): 1900-2011 por municipio (Vall Prat, P. (2026), Historical municipal boundaries of Spain, 1900-2001, Zenodo, doi 10.5281/zenodo.23663208, v1.0.0) | Pau Vall-Prat (Universitat de Barcelona), a partir de los censos del INE y de las líneas límite del IGN (SIANE) | CC BY 4.0. Cambios de este proyecto: las cifras de los municipios históricos fusionados se suman al municipio actual (emparejados con polígonos aproximados del mismo autor), los municipios creados después salen sin cifra y solo se usan los 12 censos de 1900 a 2011 | Habitantes de cada municipio actual en cada censo (fichero de datos, aún sin vista) |
| [CONPREL](https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL): liquidación del presupuesto de los ayuntamientos, 2024 | Ministerio de Hacienda (Secretaría General de Financiación Autonómica y Local) | Reutilización permitida, también comercial, citando el origen y la fecha de la última actualización (fichero del 16-12-2025), sin desnaturalizar los datos. Origen de los datos: Ministerio de Hacienda | Gasto liquidado por habitante y porcentaje del presupuesto ejecutado de cada ayuntamiento, y por comunidad (vista Transparencia) |
| [CONPREL](https://serviciostelematicosext.hacienda.gob.es/SGFAL/CONPREL): liquidación del presupuesto por programas de los ayuntamientos, 2015-2025 (2025 es un avance) | Ministerio de Hacienda (Secretaría General de Financiación Autonómica y Local) | Reutilización permitida, también comercial, citando el origen y la fecha de la última actualización (fecha de cada fichero en `gasto.json` y `gasto_municipios.json`), sin desnaturalizar los datos. Origen de los datos: Ministerio de Hacienda | Gasto por política de gasto de cada ayuntamiento (2024, `gasto_municipios.json`) y árbol de programas de Sevilla 2015-2025 |
| [Taules retributives dels Mossos d'Esquadra](https://analisi.transparenciacatalunya.cat/d/8avk-cyhk) | Generalitat de Catalunya, Departament d'Economia i Finances | Llicència oberta d'ús d'informació - Catalunya. Atribución: Departament d'Economia i Finances. El metadato del conjunto solo dice «See Terms of Use» | Sueldos de los Mossos d'Esquadra por categoría |
| [BOE](https://www.boe.es): RD 950/2005, Ley 29/2014, LO 9/2015 y Ley 31/2022 | Agencia Estatal Boletín Oficial del Estado | Reutilización permitida, también comercial. Basado en datos de la Agencia Estatal Boletín Oficial del Estado. Textos consolidados meramente informativos; la Agencia no participa, patrocina ni apoya este proyecto | Suelo de la Guardia Civil y la Policía Nacional, y tope legal de los cargos locales |
| INE: Encuesta Anual de Estructura Salarial (28185) | Instituto Nacional de Estadística | Reutilización permitida citando la fuente | Salario medio por sector |
| [OpenHistoricalMap](https://www.openhistoricalmap.org/) (instantánea del 29-11-2026, relaciones fijadas en `data/historia/cortes.yaml`) | Colaboradores de OpenHistoricalMap | Dominio público (CC0) salvo partes CC BY 4.0. Fronteras históricas: OpenHistoricalMap (openhistoricalmap.org), dominio público CC0 salvo partes con licencia CC BY 4.0. Obra derivada de Líneas límite municipales (LILIM) CC-BY 4.0 ign.es (© Instituto Geográfico Nacional de España, CNIG). Simplificadas y recortadas a la costa de Natural Earth (dominio público) por este proyecto. Límites aproximados | La Península en la historia: fronteras de 35 cortes entre el 218 a. C. y hoy, con divisiones interiores en 1833, 1873, 1983 y hoy, y unos 25 hitos; el contorno de las zonas de la Guerra Civil |
| [Atlas Abierto, «La Guerra Civil española»](https://atlasabierto.org/guerra-civil-espanola.html): 4 mapas SVG en Wikimedia Commons (julio de 1936, 1936, 1937 y 1938), revisiones fijadas por sha1 en `tools/gc_zonas.py` | Atlasabierto ([atlasabierto.org](https://atlasabierto.org)) | CC BY 4.0. Cambios de este proyecto: georreferenciados con su retícula, zonas recortadas sobre el contorno de OpenHistoricalMap y la costa de Natural Earth (sin copiar costas, fronteras ni provincias del mapa), simplificadas; Canarias en la zona sublevada por regla; el norte rayado de 1937 en la zona sublevada. Zonas aproximadas | Zonas republicana y sublevada en 4 cortes de la Guerra Civil (`data/historia/gc/`), sin asignar zona a ningún municipio |
| [mapSpainHist](https://doi.org/10.5281/zenodo.23663208) v1.0.0 (Zenodo), capa `prov_hist_1930` | Pau Vall-Prat (2026), a partir de SIANE (IGN) | CC BY 4.0 | Límite provincial de Granada de 1930 para la bolsa de 1936 de las zonas de la Guerra Civil |
| [Atlas Electoral de la Segunda República](https://doi.org/10.34810/DATA3274) v2.1 (CORA, Universitat Pompeu Fabra): fichero municipal `dataset_muni_vote_shares_wide.csv`, fijado por md5 | Toni Rodon, Pau Vall-Prat y Diego Martín Álvarez | **CC BY-NC-SA 4.0** (solo uso no comercial, compartir igual). Rodon, Toni; Vall-Prat, Pau; Martín Álvarez, Diego, 2026, "Electoral Atlas of the Spanish Second Republic (1931-1936)", https://doi.org/10.34810/DATA3274, CORA. Repositori de Dades de Recerca. Cambios de este proyecto: municipios de entonces asignados a los de hoy con el cruce de mapSpainHist, cifras sumadas y porcentajes recalculados, solo primera vuelta. Fichero con licencia propia, ver «Licencia» | Elecciones generales de 1933 y 1936 por municipio actual (`web/data/historia_elecciones_republica.json`, solo datos) |

El mapa muestra la línea de atribución en una esquina, como piden las condiciones de GISCO. El pipeline guarda la URL,
el sha256, el tamaño y la fecha de cada fichero descargado en `web/data/sources.json`, y `web/data/world.json` lleva
la fuente y la licencia de cada campo.

La tabla de provincias a comunidades autónomas la escribí a mano a partir de los códigos del INE.

La mayoría de los datos del mapa son del INE. Casi todas sus tablas se descargan de los ficheros CSV de su web
(www.ine.es/jaxiT3) y una de su API JSON (servicios.ine.es/wstempus). Esa API es la misma que usa el
[servidor MCP oficial del INE](https://github.com/es-ine/mcp), publicado en noviembre de 2026, con el que un asistente
de IA puede buscar y consultar el catálogo de tablas del INE. El mapa no necesita el MCP para funcionar.

Datos del INE: elaboración propia con datos extraídos del sitio web del INE: www.ine.es. El INE no participa,
patrocina ni apoya este proyecto.

### Qué significa la cobertura del suelo

WorldCover tiene 11 clases. Leo la vista general más pequeña de cada tesela de 3 x 3 grados (píxeles de unos 600 m) y
la muestreo cada 1 km dentro de cada hexágono. Algunas clases no significan lo mismo que en el mapa de EE. UU.:

- Los olivares, los viñedos y otros cultivos leñosos pueden salir como arbolado o matorral.
- Los invernaderos (por ejemplo, en Almería) salen como construido.
- Los pastos están dentro del pastizal: no hay una cuota aparte de pastos.

## En directo

El mapa puede dibujar encima los trenes de Renfe y los vuelos comerciales que hay ahora mismo sobre España. Los trenes salen con su retraso cuando Renfe lo publica (si no lo publica, no pongo nada, nunca un 0). Renfe no da el rumbo: la flecha de cada tren apunta de donde estaba a donde está ahora; hasta que se ha movido, apunta a su próxima parada, que sale del mismo dato de Renfe (acierta en torno al 95 % de las veces en Cercanías). Los vuelos son solo de aerolíneas, con su indicativo de vuelo, tipo de avión, altitud, velocidad y rumbo. No muestro matrículas, identificadores del transpondedor ni aviones militares en la capa de vuelos del mapa. Los aviones de transporte del Estado (Ala 45) van aparte, en la página Flota del Estado (`flota.html`), con su matrícula oficial (T.) y sin el identificador del transpondedor: la página no lo enseña.

Ahora mismo están activos los trenes y el tiempo. adsb.lol cuenta las peticiones sin clave por dirección IP (500 al día) y los Workers comparten las suyas, así que el relé recibe 429. He pedido una clave gratuita (1.000 peticiones al día); con ella el relé consulta 4 círculos cada 6 minutos (960 al día) y la guarda como secreto del Worker (`wrangler secret put ADSB_LOL_KEY`), nunca en el repositorio. Hasta entonces la capa de vuelos está apagada en `web/js/ext/live/config.js`.

| Datos | Editor | Licencia |
|---|---|---|
| Posiciones y retrasos de trenes de Cercanías y Larga Distancia (GTFS-RT en JSON) | Renfe | CC BY 4.0 |
| Posiciones ADS-B de aviones | [adsb.lol](https://adsb.lol/) | ODbL 1.0 |
| Flota del Estado (relé `/flota`, página flota.html): vuelos de los aviones del Ala 45 de los últimos 7 días | [adsb.lol](https://adsb.lol/) | ODbL 1.0 |
| Predicción municipal de hoy y mañana y avisos meteorológicos | [AEMET](https://www.aemet.es/) | Reutilización con cita, ver [nota legal](https://www.aemet.es/es/nota_legal) |
| Terremotos de los últimos 10 días (relé `/quakes`, capa "Terremotos (10 días)" del mapa) | [Instituto Geográfico Nacional](https://www.ign.es/web/ign/portal/ultimos-terremotos) | Licencia del IGN compatible con CC BY 4.0, ver [aviso legal](https://www.ign.es/ign/layoutIn/avisolegal.do) |
| Alertas de desastres de los últimos 30 días cerca de España (relé `/gdacs`, capa "Alertas GDACS (30 días)" del mapa) | [GDACS](https://www.gdacs.org/) (Comisión Europea JRC + ONU OCHA) | Sin licencia propia en GDACS: aviso de uso "as is", solo indicativo ([términos](https://www.gdacs.org/About/termofuse.aspx)); su pie remite al [aviso legal de la Comisión](https://commission.europa.eu/legal-notice_en#copyright-notice), CC BY 4.0 con cita |
| Focos de calor activos de las últimas 24 h en España (relé `/firms`, capa "Incendios (focos de calor)" del mapa; necesita el secreto `FIRMS_MAP_KEY`) | [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/) (VIIRS NOAA-21, 375 m, casi en tiempo real; sistema ESDIS de la NASA) | Uso libre citando NASA FIRMS / ESDIS. Son focos de calor detectados por satélite: no todos son incendios |
| Calidad del aire horaria por estación (NO2, O3, PM10, PM2,5 y SO2; relé `/aire`, capa "Calidad del aire (MITECO)" del mapa) | [MITECO](https://www.miteco.gob.es/) (GeoServer WFS de las redes autonómicas y locales) | [Aviso legal del MITECO](https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html) (Ley 37/2007, RD 1495/2011): reutilización citando la fuente y la fecha, sin sugerir aval. No es CC BY. Datos provisionales, sin validar. Cita: "MITECO, datos provisionales de las redes autonómicas y locales" |
| Incidencias de tráfico activas en carreteras (relé `/traffic`, capa "Incidencias de tráfico (DGT)" del mapa) | [DGT](https://nap.dgt.es/dataset/incidencias-dgt-datex2-v3-7), Punto de Acceso Nacional de Tráfico (DATEX II v3.7) | El NAP la publica con "Licencia: Creative Commons Attribution" y "Tipo de Licencia: Licence and Free of charge"; su campo "Términos de Uso" remite al [aviso legal de la DGT](https://www.dgt.es/contenido/aviso-legal/), que no trae cláusula de reutilización. Cita: "Fuente: DGT" |

El mapa muestra la atribución de cada capa activa: "Trenes: Renfe (CC BY 4.0)" y, cuando vuelvan los vuelos, "Vuelos: adsb.lol (ODbL)".

**Tiempo oficial (AEMET).** Para las 68 ciudades el relé lee la predicción municipal de AEMET del municipio principal de cada una (hoy y mañana: cielo, temperatura máxima y mínima, probabilidad de lluvia y viento) y la lista de avisos meteorológicos vigentes (nivel amarillo, naranja o rojo y zona). Los valores se muestran tal como los publica AEMET, sin alterar su contenido técnico, y junto a cada predicción va la hora a la que AEMET la elaboró. Si AEMET no publica un dato, el mapa no pone nada, nunca un 0. Como pide su nota legal, la información va citada así: "Fuente: AEMET" y "© AEMET". No uso el nombre de AEMET para sugerir que patrocina o apoya este proyecto. La respuesta se guarda 30 minutos y cada refresco hace 68 peticiones (una por ciudad) más una de avisos, con 6 en paralelo. Si menos de la mitad de las ciudades responde, el relé sirve la última copia buena con `"stale": true`; una ciudad que falla sola sale con `"days": []`.

**Terremotos (IGN).** El relé tiene la ruta `/quakes` con los terremotos de los últimos 10 días de magnitud 1,5 o más que publica el Instituto Geográfico Nacional en su página de últimos terremotos (hora UTC y profundidad; el RSS del IGN no trae la profundidad). Solo guarda los de la península, Baleares, Canarias, Ceuta, Melilla y su mar cercano, sin los de Portugal, Francia, Marruecos ni Argelia. Fuente: "Instituto Geográfico Nacional". La respuesta se guarda 5 minutos en la caché del Worker (sin KV) y, si el IGN falla, el relé sirve la última copia con `"stale": true`. La capa "Terremotos (10 días)" del mapa (`mapa.html#ly=quakes`) la pide solo al encenderla (y otra vez si han pasado 5 minutos): un círculo por terremoto, más grande cuanto mayor la magnitud y más intenso si es de las últimas 24 horas. Contrato en `docs/DATA_CONTRACTS.md`.

**Frecuencia.** Renfe actualiza sus ficheros cada 30 s. El relé guarda cada respuesta 25 s, y el navegador la reutiliza 15 s. Si el origen falla o tarda más de 8 s, el relé sirve la última copia buena (hasta 6 h) con `"stale": true` y la cabecera `X-Live-Stale: 1`.

**Por qué hay un relé.** Ni Renfe ni adsb.lol envían cabeceras CORS, así que el navegador no puede pedirles los datos directamente. Un Cloudflare Worker sin dependencias (`live/worker/`) los descarga, los reduce al formato que usa el mapa y los devuelve con CORS solo para los orígenes de `ALLOWED_ORIGINS`:

- `GET /trains`: `{"updated", "source", "stale", "trains": [{"id", "net", "lat", "lon", "trip", "label", "delay", "status", "hd"?}]}`
- `GET /flights`: `{"updated", "source", "stale", "flights": [{"id", "type", "lat", "lon", "alt_ft", "gs_kt", "track"}]}`
- `GET /weather`: `{"updated", "source", "stale", "cities": {"<id de ciudad>": {"ine", "name", "elaborado", "days": [{"date", "sky", "sky_text", "tmax", "tmin", "rain_prob", "wind_dir", "wind_kmh"}]}}, "warnings": [{"title", "level", "area", "link"}], "warnings_total"}`

La conversión está en `live/worker/src/transform.js` y `live/worker/src/weather.js` (funciones puras; la lista de ciudades `live/worker/src/cities.js` la genera `tools/gen_live_cities.py` desde `web/data/cities.json`) y se prueba con datos reales recortados:

```
cd live/worker && node --test test/*.test.mjs
```

**Montar tu propio relé.** Necesitas una cuenta gratuita de Cloudflare y `wrangler`.

1. `cd live/worker`
2. Cambia `name` en `wrangler.toml` si quieres otro nombre y añade tu sitio a `ALLOWED_ORIGINS` (separados por comas, sin barra final).
3. `npx wrangler login` y `npx wrangler deploy`. La cuenta se toma de tu entorno, no está en el repositorio.

**La web en Cloudflare (preparada, aún no es la dirección pública).** `site/wrangler.jsonc` publica la misma carpeta `web/` como archivos estáticos de un Worker. Desde el 10-12-2026 se despliega solo con cada push a `main` (Cloudflare Workers Builds conectado al repositorio, carpeta `site`); a mano sigue valiendo `cd site && npx wrangler deploy`. Mientras GitHub Pages sea la dirección pública, la copia de `workers.dev` lleva `X-Robots-Tag: noindex` (`web/_headers`). Cada página responde en su dirección con `.html`, igual que en GitHub Pages (`html_handling: "none"`), y la portada en `/` (`web/_redirects`).
4. Copia la URL que imprime (`https://<nombre>.<tu-subdominio>.workers.dev`) en `web/js/ext/live/config.js`.

**Presupuesto del plan gratuito de Workers.** Son 100.000 solicitudes al día, 10 ms de CPU por solicitud y 50 subpeticiones por solicitud. Una consulta a `/trains` hace 4 subpeticiones y una a `/flights` hace 4. Un refresco de `/weather` hace 69, más de las 50 que permite el plan gratuito: mi despliegue usa el plan de pago de Workers (1.000 subpeticiones); en el gratuito hay que reducir las ciudades o repartir el refresco en dos. Con los trenes activados, el mapa consulta cada 30 s: unas 2.900 solicitudes al día por visitante con la pestaña abierta todo el día (deja de consultar cuando la pestaña está oculta). Los vuelos sumarían otras tantas. En el plan gratuito eso da para unas treinta personas a la vez durante todo el día. La caché reduce las llamadas a los orígenes, no las solicitudes al Worker. Si el límite se agota, el mapa sigue funcionando sin la capa en directo.

## Recursos de terceros (tipografía e iconos)

- **Geist** (Vercel), tipografía de `mapa.html`, autoalojada en `web/fonts/geist/` (solo `Geist-Variable.woff2`, del paquete oficial `geist`). Licencia SIL OFL 1.1: `web/fonts/geist/OFL.txt`.
- **Lucide**, iconos de `mapa.html`, autoalojados en `web/icons/lucide-sprite.svg` (solo los que se usan, 43 del paquete oficial `lucide-static`). Licencia ISC: `web/icons/LICENSE`.
- **MapLibre GL JS** 6.21.0, el mapa de la página Satélite, autoalojado en `web/vendor/maplibre-6.21.0/` (los módulos `maplibre-gl.mjs` y `maplibre-gl-worker.mjs` y su CSS, del paquete oficial `maplibre-gl`). Licencia BSD 3-Clause: `web/vendor/maplibre-6.21.0/LICENSE.txt`.
- **hls.js** 1.7.4, el reproductor de la página TV y radio, autoalojado en `web/vendor/hls/hls.min.js`. Licencia Apache-2.0: `web/vendor/hls/LICENSE`.

## Licencia

- **Código**: MIT, ver [LICENSE](LICENSE). El código original es © 2026 Andrej Karpathy; mis cambios son © 2026 Daniel
  López.
- **Ficheros de datos en `web/data/`**: derivan de las fuentes de arriba y mantienen sus condiciones. Los datos de
  hexágono a municipio y de hexágono a comunidad autónoma vienen de los límites de GISCO: solo uso no comercial, con
  el aviso de EuroGeographics. No están bajo la licencia MIT. Las descargas en bruto no están en este repositorio.
  `web/data/simple.json` contiene además la geometría simplificada de los municipios, derivada de GISCO LAU: tiene
  las mismas condiciones (solo uso no comercial, © EuroGeographics) y tampoco está bajo la licencia MIT. Igual
  `web/data/silueta/` (el contorno de cada municipio para la tarjeta, GISCO LAU 2024 1:1 millón): cada fichero lleva su aviso.
- **Segunda excepción no comercial: `web/data/historia_elecciones_republica.json`**. Deriva del Atlas Electoral de la Segunda
  República (Rodon, Vall-Prat y Martín Álvarez, 2026, doi [10.34810/DATA3274](https://doi.org/10.34810/DATA3274)) y está bajo
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode): solo uso no comercial, citando a los autores,
  indicando los cambios (municipios asignados a los de hoy, cifras sumadas, porcentajes recalculados, solo primera vuelta) y
  compartiendo igual. No está bajo la licencia MIT. Cita, cambios y aviso están también en su `meta`, y nada derivado del Atlas
  está en ningún otro fichero de `web/data/` (`pipeline check` lo comprueba).

## Cómo funciona

```
pipeline/
  core/       descargas en caché con un manifiesto de procedencia (fetch.py), la clase base Source,
              proyección con el recuadro de Canarias (geo.py), rejilla hexagonal (hexgrid.py), E/S JSON atómica (store.py)
  sources/    un módulo por fuente de datos: fetch() baja los ficheros, process() -> data/interim/<id>.json
  build/      constructores que llevan las fuentes al mapa de hexágonos -> web/data/*.json
  check.py    valida web/data contra docs/DATA_CONTRACTS.md y escribe un informe de calidad de datos
tests/        tests con unittest (solo biblioteca estándar)
web/          la aplicación del mapa (módulos ES, sin paso de compilación); web/data guarda el JSON generado
docs/         DATA_CONTRACTS.md: la forma de cada fichero de web/data (en inglés, como el código)
```

El flujo es siempre fuente -> intermedio -> constructor -> web/data. El mapa usa una proyección Albers de áreas
iguales para España (paralelos estándar 36 y 44 grados, centro 40 N 3 O). Canarias usa su propia proyección Albers y
se traslada al recuadro.

### Comandos

```bash
uv run python -m pipeline list                        # fuentes y constructores (en orden de construcción)
uv run python -m pipeline fetch [fuente ...]          # baja los ficheros (en caché; --force vuelve a bajarlos)
uv run python -m pipeline process [fuente ...]        # bruto -> data/interim/<fuente>.json
uv run python -m pipeline build [constructor ...]     # intermedio -> web/data; se salta lo que está al día
uv run python -m pipeline check                       # valida web/data (sale con 1 si hay FAIL)
uv run python -m pipeline all [--offline]             # fetch + process + build + check
uv run python -m pipeline serve [--port 8765]         # sirve web/
```
