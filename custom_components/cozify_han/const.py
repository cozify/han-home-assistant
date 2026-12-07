DOMAIN = "cozify_han"

# Live stream (GET /sse) with polling as fallback. On by default since 1.9.0:
# firmware without /sse is detected and polled as before.
DEFAULT_PREFER_SSE = True

# Entity names: English, or the language of Home Assistant (en, fi, sv). Entries made before 1.1.1
# keep English, the names they had in 1.0.14; new entries follow Home Assistant's language.
ENTITY_NAMES = "entity_names"
NAMES_ENGLISH = "english"
NAMES_LANGUAGE = "language"
