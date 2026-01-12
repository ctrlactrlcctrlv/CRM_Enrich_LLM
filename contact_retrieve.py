import requests
import json
import os
import time
from pathlib import Path

# === Utilitaires ===
def load_json(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)
    
def load_env(env_path):
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            continue
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

BASE_DIR = Path(__file__).resolve().parent
load_env(BASE_DIR / ".env")

API_KEY_APOLLO = os.getenv("API_KEY_APOLLO")
API_KEY_BASEROW = os.getenv("API_KEY_BASEROW")
API_URL_APOLLO = os.getenv("API_URL_APOLLO")
TARGET_STATE = os.getenv("TARGET_STATE")
RH_TABLE = os.getenv("RH_TABLE")
RESPPROD_TABLE = os.getenv("RESPPROD_TABLE")
API_URL_BASEROW_TEMPLATE = os.getenv("API_URL_BASEROW_TEMPLATE")

def build_payload(titles, org_id):
    return {
        "person_titles": titles,
        "person_locations": ["France"],
        "organization_ids": [org_id],
        "include_similar_titles" : "true",
        "per_page" : "100"
    }

def fetch_people(payload):
    headers = {
        "accept": "application/json",
        "Cache-Control": "no-cache",
        "Content-Type": "application/json",
        "x-api-key": API_KEY_APOLLO
    }
    response = requests.post(API_URL_APOLLO, headers=headers, json=payload)
    if response.status_code == 200:
        return response.json().get("people", [])
    else:
        print(f"❌ Erreur API Apollo : {response.status_code}")
        print(response.text)
        return []

def filter_by_state(people, state=TARGET_STATE):
    return [p for p in people if p.get("state") == state]

def send_to_baserow(person, api_baserow):
    headers = {
        'Authorization': f'Token {API_KEY_BASEROW}',
        "Content-Type": "application/json"
    }
    record = {
        "Prénom": person.get("first_name"),
        "Nom": person.get("last_name"),
        "Entreprise": person.get("organization", {}).get("name", ""),
        "Intitulé Poste": person.get("title"),
        "ID": person.get("id")
    }
    response = requests.post(api_baserow, headers=headers, json=record)
    if response.status_code == 200:
        print("✅ Ajouté à BaseRow :", person.get("name"))
    else:
        print(f"❌ Erreur BaseRow pour {person.get('name')} : {response.status_code}")
        print(response.text)

def process_organization(name, org_id, titles, api_baserow):
    if not org_id:
        print(f"⛔️ {name} : aucun ID fourni.\n")
        return []

    print(f"🔍 Recherche pour : {name}")
    payload = build_payload(titles, org_id)
    people = fetch_people(payload)
    filtered = filter_by_state(people)

    print(f"✅ {name} : {len(filtered)} personnes trouvées en {TARGET_STATE}\n")
    for p in filtered:
        print(f" - {p.get('full_name')} ({p.get('title')}) — {p.get('linkedin_url')}")
        send_to_baserow(p, api_baserow)
    print()

    return filtered

def main():
    poste = input("Choisis le type de poste \n - 1 pour RRH \n - 2 pour Responsable prod \n - 3 pour CEO\n\n\n")
    titles_data = load_json("keywords_RH.json")
    if poste =="1":
       all_titles = titles_data["rrh"] + titles_data["drh"]
       TABLE_NAME = RH_TABLE
    elif poste == "2":
        all_titles = titles_data["resp_prod"]
        TABLE_NAME = RESPPROD_TABLE
    elif poste == "3":
        all_titles = titles_data["rrh"] + titles_data["drh"]
    
    print(all_titles)
    input("ok attends")
    orgs = load_json("liste_entreprise.json")
    API_URL_BASEROW = API_URL_BASEROW_TEMPLATE.format(table_id=TABLE_NAME)
    

    for company, org_id in orgs.items():
        process_organization(company, org_id, all_titles,API_URL_BASEROW)
        
        time.sleep(1.5)
        

if __name__ == "__main__":
    main()
