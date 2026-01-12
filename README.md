# Novetra

This repo contains two main areas:

- Campagne: campaign workflows for sourcing and enriching contacts.

## Campagne

Scripts:

- `Campagne/contact_retrieve.py`: search Apollo for people by title and push results to Baserow.
- `Campagne/mail_enrich.py`: select and enrich employees (OpenRouter + Apollo) and send to Baserow.

Data files:

- `Campagne/keywords_RH.json`: title keywords for role selection.
- `Campagne/liste_entreprise.json`: company to Apollo org ID mapping.
- `Campagne/prompts.json`: prompt templates for OpenRouter selection.

## Setup

Requirements:

- Python 3.9+ recommended.

Create a `.env` file in the root folder and fill in the values.

Start from the example file:

```bash
cp Campagne/.env.example Campagne/.env
```

Then edit `Campagne/.env`:

```ini
API_KEY_APOLLO=your_apollo_key
API_KEY_BASEROW=your_baserow_key
BASE_ID=your_baserowdb_id
RH_TABLE=hr_table_id
RESPPROD_TABLE=manager_table_id
API_URL_APOLLO=https://api.apollo.io/api/v1/mixed_people/search
API_URL_BASEROW_TEMPLATE=https://api.baserow.io/api/database/rows/table/{table_id}/?user_field_names=true
TARGET_STATE=city_or_region
OPENROUTER_API_KEY=your_openrouter_key
LLM_MODEL=model_you_want
```

## Run

Run scripts from the repo root

Examples:

```bash
python Campagne/contact_retrieve.py
python Campagne/mail_enrich.py
```

## Notes

- Do not commit `Campagne/.env` (it is ignored by `.gitignore`).
- Some scripts call external APIs and will fail without valid keys.
