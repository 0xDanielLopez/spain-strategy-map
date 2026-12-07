# Privacidad

## Qué publica este repositorio

- Solo agregados: códigos (INE, provincia, comunidad), nombres de organismos públicos y números.
- Cifras de delitos conocidos por municipio, provincia y comunidad (Ministerio del Interior).
- Recuentos de disposiciones del BOJA por año, sección y organismo emisor.
- Víctimas mortales del terrorismo (listado de indemnizados del Ministerio del Interior) solo como recuentos por municipio del acto y por año: nunca nombres ni detalle por atentado; los municipios con menos de 5 se agrupan como "1-4".
- Contratación menor de la Junta de Andalucía agregada por provincia y órgano de contratación: número de contratos, euros sin IVA, ofertas únicas y tramos de importe.

## Qué no publica nunca

- Nombres, NIF, DNI o NIE de personas físicas ni de autónomos.
- Adjudicatarios, licitadores, títulos, descripciones o textos de anuncios.
- Datos de contacto, direcciones de personas ni filas individuales de contratos.
- Nombres, edades ni detalle por atentado (fecha, lugar y número) de víctimas del terrorismo.
- Los ficheros descargados en bruto: viven en `data/raw/` y `data/interim/`, que Git ignora.

Los emisores del BOJA que no parecen un organismo público se agrupan como "Otros emisores", sin nombre. El pipeline
comprueba la estructura de cada fichero de salida antes de escribirlo y rechaza claves de persona (también nombre, name, edad, age y víctima en terrorismo.json) y patrones de
DNI, NIE o NIF. Los tests usan solo datos inventados.

## Qué piden las páginas a otros servidores

- La página Satélite (`satelite.html`) pide las imágenes de la ortofoto directamente a los servidores del Instituto Geográfico
  Nacional (`www.ign.es`). Como con cualquier imagen, el IGN recibe la dirección IP del navegador y la zona del mapa que se mira.
  Esta web no le manda nada más.
- La página Flota del Estado (`flota.html`) pide los vuelos al relé de la web (`spain-strategy-map-live.daniel-l-pez.workers.dev`, ruta `/flota`), como `directo.html`, y cada 5 minutos mientras está visible. El relé solo lee su almacén; no recibe nada tuyo salvo lo que lleva cualquier petición (tu dirección IP). La página solo muestra aeronaves y organismos: ni personas, ni pasajeros, ni nombres.

## Cómo pedir una retirada

1. Abre una incidencia (Issue) en GitHub de este repositorio.
2. Indica la página, el fichero o la fila donde lo has visto.
3. No pegues el dato personal en la incidencia: basta con señalar dónde está.

Lo revisaré y, si procede, lo retiraré del repositorio y de su historial.
