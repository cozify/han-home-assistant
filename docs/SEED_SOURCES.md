# Where the starter library comes from

The built-in library (`custom_components/cozify_han/nilm/library/seed.json`) gives a fresh installation a first guess before you have named anything. The values are generic and come from the published sources below. They are not measurements of your home, and your own names always take precedence.

Only facts (typical power, number of phases, durations) are taken from these sources. No text, tables or data files are copied.

| Key | Source | Used for | Licence |
|---|---|---|---|
| `sahkoteho2019` | Harsia, Järventausta, Hilden et al., *Sähköteho-opas 2019*, Tampere University, ISBN 978-952-03-1078-3 | Sauna heaters (mostly three-phase, about 6–10.5 kW, switched by their thermostat), hot water heaters (typically 300 l with 3 kW; 2–4.5 kW; 2 kW units single-phase, larger three-phase), EV charging (2–20 kW; about 2 kW single-phase from a socket), car block and cabin heaters (a few hundred W; 1–2 kW), dishwasher nameplate power | © the authors and Tampere University; facts cited |
| `helen` | Helen Oy, *Elapparaternas elförbrukning i siffror* | Energy per use (sauna about 8 kWh per 1.5 h, kettle, dishwasher, washing machine, dryer, fridge per day) used to sanity-check power and duration | Facts cited |
| `kelly2015` | J. Kelly and W. Knottenbelt, *Neural NILM: Deep Neural Networks Applied to Energy Disaggregation*, ACM BuildSys 2015 (UK-DALE), parameters as tabulated in arXiv:2010.16050 | On-power thresholds and minimum on/off times for fridge, dishwasher and washing machine | Facts cited |
| `nilm_metadata` | [nilmtk/nilm_metadata](https://github.com/nilmtk/nilm_metadata) central appliance metadata | Dishwasher programme length (900–10 800 s) | Apache License 2.0 |

## Open datasets for the trained model

The optional trained model (`tools/train.py`) learns from your own labelled cycles. These open datasets can be added later for evaluation or pre-training. Check each licence before use and cite the dataset:

- **SmartNIALMeter** (Switzerland, three-phase), CC BY
- **DARCK** (Germany), CC BY 4.0
- **REFIT** (UK), CC BY 4.0
- **UK-DALE** (UK), CC BY 4.0
- **Plegma** (Greece)

The raw data files are large and are downloaded on the computer where the model is trained, not on Home Assistant.

## Shared library

A shared, anonymised library between users (opt-in; only power steps, duration, category, brand and model) is designed in [APPLIANCE_LEARNING.md](APPLIANCE_LEARNING.md) but not built yet.
