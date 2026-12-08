# Entity names: the standard for every Cozify integration

1. **English by default.** Entity names are English for every installation, old and new, whatever language Home Assistant uses. Changing the Home Assistant language never changes an entity name.
2. **An option to follow the language.** Every Cozify integration has the option `entity_names` under *Configure → General* with two values: `english` (default) and `language` (the names follow Home Assistant's language where a translation exists, English otherwise).
3. **Entity ids never change.** They are built from the English name in both modes, so automations, dashboards and documents work in every language.
4. **Existing installations keep what they had.** An entry made before the option existed is set to `english` by a migration; a choice the user made is kept.
5. **Names a person typed stay as typed**, in every mode.
