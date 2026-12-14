# Entity names: the standard for every Cozify integration

1. **The choice is stored in every entry.** Every Cozify integration has the option `entity_names` under *Configure → General* with two values: `english` and `language` (the names follow Home Assistant's language where a translation exists, English otherwise). A new entry stores `language`; the value is always written, so a later default never renames anyone's entities.
2. **A missing value means `language`**, as in Cozify HAN 1.1.1; such an entry gets the value written at its next start.
3. **Entity ids never change.** They are built from the English name in both modes, so automations, dashboards and documents work in every language.
4. **Existing installations keep what they had.** An entry made before the option existed is set to `english` by a migration; a choice the user made is kept.
5. **Names a person typed stay as typed**, in every mode.
