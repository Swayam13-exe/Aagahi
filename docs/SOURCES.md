# Sources for crops and temperature tiers

Looked up on 17 December 2026. Only pages and documents that were actually opened are listed.

## Which crops each location grows

**Mustard (Rajasthan).** Directorate of Economics and Statistics, Rajasthan, [Area Estimates of Principal Crops 2020-21](https://rajas.rajasthan.gov.in/PDF/12172021120235PMAreaEstimatesofPrincipalCrops202021.pdf), Appendix 16, final forecast for rapeseed and mustard:

| District | Area (hectares) |
| --- | --- |
| Jodhpur | 172,000 |
| Bikaner | 125,300 |
| Churu | 97,700 |
| Jaisalmer | 49,500 |
| Barmer | 15,800 |

**Cumin (Rajasthan).** Agri Business Promotion Facility, Rajasthan Agricultural Competitiveness Project, [Detailed Project Report on Cumin Powder Processing Unit](https://www.tourism.rajasthan.gov.in/content/dam/agriculture/Rajasthan%20Agricultural%20Competitiveness%20Project/Disclosure_of_Reports/Borrower_Completion_Report_BCR/Agribusiness/RACP_ABPF_Tech%20DPR_Cumin%20Powder.pdf), page 11: "The major growing areas in Rajasthan are Barmer, Jalore, Nagaur, Pali, Ajmer, Bhilwara, Tonk, Jodhpur, Jaisalmer, Sirohi, Sikar and Bikaner."

**Churu is not in that list**, so its advisory covers mustard only.

**Banaskantha (Deesa).** MSME Development Institute, Ahmedabad, [District Industrial Potentiality Survey of Banaskantha 2016-17](https://dcmsme.gov.in/dips/2016-17/8.%20Banaskantha%202016-17.pdf), page 14, figures for 2013-14 from the Department of Agriculture, Palanpur: mustard 170,273 ha, cumin 71,394 ha. Cumin appears to be concentrated away from Deesa town: [Salve et al. (2017)](http://researchjournal.co.in/upload/assignments/8_138-142.pdf) chose Tharad and Dhanera as the talukas dominating cumin.

## Cold and frost temperatures

| Source | What it says | Limits |
| --- | --- | --- |
| [ETV Bharat, 12 January 2026](https://www.etvbharat.com/hi/state/frost-is-expected-to-affect-1500-hectares-of-potato-crops-in-bharatpur-know-tips-to-protect-them-rajasthan-news-rjs26011202443), quoting the Deputy Director of Horticulture, Bharatpur | Below 4 to 5 °C, with the wind dropping, frost becomes much more likely. Names mustard among the crops most affected. | A news report. Measurement height not stated. |
| [Krishak Jagat, 2020](https://www.krishakjagat.org/crop-cultivation/save-crops-from-cold-and-frost/) | "जब वायुमंडल का तापमान 4 डिग्री सेल्सियस से कम तथा शून्य डिग्री सेल्सियस तक पहुंच जाता है तो पाला पड़ता है" (frost forms when air temperature falls below 4 °C and reaches 0 °C) | A farm newspaper, no named author. |
| [DPIRD Western Australia, Bulletin 4401 (2000)](https://library.dpird.wa.gov.au/bulletins/135/) | Inspect pulse and canola crops if air temperature at 1.2 m "falls below 2 degrees celsius" and there was a frost. | A trigger for inspection, not a damage threshold. Canola is not Indian mustard. Only the catalogue summary could be opened. |
| [FAO, Frost Protection, vol. 1, table 4.5](https://www.fao.org/4/y7223e/y7223e0a.htm) (after Ventskevich 1958) | Critical damage temperatures for **white** mustard: -4 to -6 °C at germination, -2 to -3 °C at flowering, -3 to -4 °C at fruiting. | A different species from Indian mustard. |
| [FAO, Frost Protection, vol. 1, chapter 1](https://www.fao.org/4/y7223e/y7223e07.htm) | Frost is an air temperature of 0 °C or lower, 1.25 to 2.0 m above the soil, inside a weather shelter. | A definition. |
| [Alberta Agriculture, Agdex 075-1](https://www1.agric.gov.ab.ca/$department/deptdocs.nsf/all/agdex9) | On calm nights, minimum temperatures near ground level are often 1 to 6 °C colder than in the shelter. | Canadian conditions. |

**No crop-specific damage threshold was found for cumin, or for Indian mustard**, from ICAR or a state agricultural university. The ICAR-DRMR (mustard) website refused access. The ICAR-NRCSS (seed spices) pages that loaded had no temperature figure.

## The tiers, and why

Set in `src/aagahi/config.py` (`TIERS`, `TIER_NAMES`). **They are assumptions**, the same for both crops. The names are ours.

| Tier | Forecast minimum air temperature | Basis |
| --- | --- | --- |
| Watch | 6 °C or lower | Assumption with no direct source: a margin above the reported frost level, because field surfaces can be colder than the thermometer. |
| Frost possible | 4 °C or lower | Matches the two Indian reports above. |
| Frost likely | 2 °C or lower | DPIRD's inspection trigger. |

Thermometers read air temperature inside a screen, above the ground. **Ground frost can occur while the thermometer still reads several degrees above zero.** Advisories should say so.
