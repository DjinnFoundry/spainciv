// Spanish templates of the tooltip lines that places_from files give as rows (web/js/app/placeLines.js, which says
// what `{0}`, `{0:1}`, `{0:place}` and the rest write; see web/js/i18n.js). One block per file, `lines.<lines>.<form>`;
// the builder that writes the rows picks each form (pipeline/build/place_lines.py).
export default {
  // hacienda_irpf.json (spain_hacienda.irpf_line): [form, place, € per return, % of gross income, returns]
  "lines.irpf.figures": "{0:place}: {1} €/decl., {2:1} % de la renta bruta, {3} decl.",
  "lines.irpf.secret": "{0:place}: secreto estadístico",
  "lines.irpf.small": "{0}, municipios de hasta 1000 hab.",

  // hacienda_municipios.json (spain_hacienda.municipal_line): [town, place, budget, debt]
  "lines.municipal.town": "{0:place}, €/hab.: {1}{2}",
  "lines.municipal.spent": "gasto {0}, impuestos {1}, ",
  "lines.municipal.no_budget": "sin liquidación de {year:y}, ",
  "lines.municipal.no_figure": "deuda sin dato",
  "lines.municipal.no_debt": "sin deuda ({0} hab. en {debt_year:y})",
  "lines.municipal.debt": "deuda {0} ({1} hab. en {debt_year:y})",

  // hacienda_pmp.json (spain_pmp.line)
  "lines.pmp.days": "{0:place}: {1:1} días",
  "lines.pmp.days_in": "{0:place}: {1:1} días en {month:month}",
  "lines.pmp.not_sent": "{0:place}: no remitió su periodo medio de pago",
  "lines.pmp.idle": "{0:place}: sin pagos ni facturas pendientes",

  // hacienda_deuda_anos.json (spain_deuda_anos.line): [ratio, place, years, debt €, savings €]
  "lines.debt_years.ratio": "{0:place}: {1} (deuda de {2} € ÷ ahorro bruto de {3} € en {year:y})",
  "lines.debt_years.years": "{0:1} años",
  "lines.debt_years.whole_years": "{0} años",
  "lines.debt_years.under": "menos de {0} años",
  "lines.debt_years.under_one": "menos de 1 año",
  "lines.debt_years.under_tenth": "menos de 0,1 años",
  "lines.debt_years.no_savings": "{0:place}: deuda de {1} € y ahorro bruto {2} en {year:y}",
  "lines.debt_years.negative": "negativo",
  "lines.debt_years.zero": "de cero",
  "lines.debt_years.no_debt": "{0:place}: sin deuda a 31 de diciembre de {year:y}",
  "lines.debt_years.no_liquidation": "{0:place}: sin liquidación de {year:y}",
  "lines.debt_years.mixed": "Clase de la suma de estos municipios",

  // poblacion_1900_municipios.json (spain_poblacion_1900.unit_line): [unit, who, residents 1900, residents now, times]
  "lines.pop1900.unit": "{0:place}: {1} habitantes en 1900, {2} en {year:y}{3}",
  "lines.pop1900.with": "{0:place}, con {1} (municipios en 1900)",
  "lines.pop1900.one_then": "{0} (un solo municipio en 1900: {1})",
  "lines.pop1900.then": "{0} (en 1900, {1})",
  "lines.pop1900.times0": " ({0} veces)",
  "lines.pop1900.times1": " ({0:1} veces)",
  "lines.pop1900.times2": " ({0:2} veces)",

  // atencion_primaria_lineas.json (spain_atencion_primaria.line)
  "lines.ap.missing": "{0:place}: el catálogo de {year:y} no tiene este municipio",
  "lines.ap.none": "{0:place}: el catálogo no registra ningún centro en el municipio{1}",
  "lines.ap.named": "; el centro de salud «{0}» está en {1:place}",
  "lines.ap.cs": "{0:place}: centro de salud{1}",
  "lines.ap.cs_n": "{0:place}: {1} centros de salud{2}",
  "lines.ap.one_clinic": " y un consultorio",
  "lines.ap.clinics": " y {0} consultorios",
  "lines.ap.lone_zone": "{0:place}: consultorio · su zona básica, {1:and}, no tiene centro de salud en el catálogo{2}",
  "lines.ap.lone_zones": "{0:place}: consultorio · sus zonas básicas, {1:and}, no tienen centro de salud en el catálogo{2}",
  "lines.ap.pair": "; por su nombre va con la zona {0}, que tiene centro de salud en {1:and}",
  "lines.ap.to": "{0:place}: consultorio → {1:place}{2}{3}{4}",
  "lines.ap.centres": "{0:place} ({1} centros de salud)",
  "lines.ap.km": ", {0} km",
  "lines.ap.near": ", menos de 1 km",
  "lines.ap.same_point": "; sin distancia: el SIANE pone las dos capitales en el mismo punto",
  "lines.ap.also": "; también {0:and}",
  "lines.ap.also_more": "; también {0:list} y {1} más",
  "lines.ap.zone": " · zona básica {0:and}",
  "lines.ap.zones": " · zonas básicas {0:and}",

  // empresas_lugares.json (spain_empresas.line): [unit, who, businesses, change, sectors]
  "lines.firms.unit": "{0:place}: {1} empresas activas a 1 de enero de {last:y}, {2}. {3}",
  "lines.firms.joined": "{0:and} (sumados: eran un solo municipio)",
  "lines.firms.rest": "Resto de la provincia de {0} ({1} municipios sin cifra propia)",
  "lines.firms.more": "{0} más que en {first:y} ({1:+1} %)",
  "lines.firms.fewer": "{0} menos que en {first:y} ({1:+1} %)",
  "lines.firms.same": "las mismas que en {first:y} ({0:+1} %)",
  "lines.firms.sectors": "{0:cap}; {1}; {2}; {3}.",
  "lines.firms.industria": "industria",
  "lines.firms.construccion": "construcción",
  "lines.firms.comercio": "comercio, transporte y hostelería",
  "lines.firms.servicios": "resto de servicios",
  "lines.firms.change": "{0} {1:+}",
  "lines.firms.secret": "{0}: secreto estadístico",
  "lines.firms.secret_rest": "{0}: sin cifra, por el secreto estadístico",
  "lines.firms.unknown": "{0}: sin dato",
  "lines.firms.unknown_rest": "{0}: sin cifra, porque un municipio con cifra propia no tiene sectores",
  "lines.firms.all_secret": "Sectores en secreto estadístico.",
  "lines.firms.all_secret_rest": "Sin cifra por sectores, por el secreto estadístico.",
  "lines.firms.all_unknown": "El INE no da sectores por debajo de 1000 habitantes.",
  "lines.firms.all_unknown_rest": "Sin cifra por sectores, porque un municipio con cifra propia no los tiene.",
  "lines.firms.all_both": "Sectores en secreto estadístico o sin dato.",
  "lines.firms.all_both_rest": "Sin cifra por sectores, unos por el secreto estadístico y otros porque un municipio con cifra propia no los tiene.",
};
