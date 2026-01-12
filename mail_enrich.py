import requests
from collections import defaultdict
import os
import time
import json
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
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
LLM_MODEL = os.getenv("LLM_MODEL")
RH_TABLE = os.getenv("RH_TABLE")
RESPPROD_TABLE = os.getenv("RESPPROD_TABLE")
API_URL_BASEROW_TEMPLATE = os.getenv("API_URL_BASEROW_TEMPLATE")

PROMPTS = load_json("prompts.json")

def recuperer_employes(API_URL_BASEROW):
    headers = {
        "Authorization": f"Token {API_KEY_BASEROW}"
    }
    employes = []
    url = API_URL_BASEROW
    while url:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()
        employes.extend(data['results'])
        url = data.get('next')  # pagination
    return employes

def grouper_par_entreprise(employes):
    groupes = defaultdict(list)
    for employe in employes:
        entreprise = employe.get("Entreprise", "Non spécifiée")
        groupes[entreprise].append(employe)
    return groupes

# FONCTION : format de la liste pour le prompt
def formatter_employes(employes):
    return "\n".join(
        f"- ({e['Prénom']}, {e['Nom']}) (poste : {e['Intitulé Poste']}, id : {e['ID']})"
        for e in employes
    )

# FONCTION : sélection avec OpenRouter
def selectionner_deux_employes(groupes, critere_selection):
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }

    resultat = {}

    for entreprise, liste in groupes.items():
        

        prompt = f"""
Voici la liste des employés de l’entreprise {entreprise} :

{formatter_employes(liste)}

Objectif : {critere_selection}

"""
        data = {
            "model": LLM_MODEL,
            "messages": [
                {"role": "user", "content": prompt}
            ],
                "response_format": {
      "type": "json_schema",
      "json_schema": {
        "name": "employee",
        "strict": True,
        "schema": {
          "type": "object",
          "properties": {
              "Employés" : {
                  "type": "array",
                  "items": {
                      "type":"object",
                      "properties" : {
                                      "Prénom": {
              "type": "string",
              "description": "Prénom de l'employé",
            },
            "Nom": {
                "type": "string",
                "description": "Nom de l'employé",
            },
            "Entreprise": {
              "type": "string",
              "description": "Nom de l'entreprise",
            },
            "Intitulé Poste": {
              "type": "string",
              "description": "Intitulé du poste de l'employé",
            },
            "ID": {
              "type": "string",
              "description": "ID de l'employé",
            },
                      },
                                "required": ["Prénom", "Nom", "Entreprise", "Intitulé Poste", "ID"],
          "additionalProperties": False,
                  }
              }

          },
          "required": ["Employés"],
          "additionalProperties": False,
        },
      },
    },
        }
        #print(f"[→] Envoi pour {entreprise}...")
        response = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=data)
        if response.status_code == 200:

            choix = response.json()['choices'][0]['message']['content']
            #input("Appuyez sur Entrée pour continuer...")
            #print(f"[✓] Réponse de {entreprise} : {choix}")
            try:
                # Essaie d'exécuter la liste en tant que code Python (⚠️ si tu fais confiance à ton prompt)
                resultat[entreprise] = eval(choix)
            except:
                resultat[entreprise] = choix  # au cas où c'est mal formaté
        else:
            print(f"[✗] Erreur pour {entreprise} : {response.status_code} - {response.text}")

        time.sleep(0.5)  # éviter de spammer l'API
        #input("Appuyez sur Entrée pour continuer...")
    return resultat

def enrichir_employe_via_apollo(employe_id, webhook_url=None):
    base_url = "https://api.apollo.io/api/v1/people/match"
    params = {
        "id": employe_id,
        "reveal_personal_emails": "true",
        "reveal_phone_number": "false"
    }
    if webhook_url:
        params["webhook_url"] = webhook_url

    headers = {
        "accept": "application/json",
        "Cache-Control": "no-cache",
        "Content-Type": "application/json",
        "x-api-key": API_KEY_APOLLO
    }

    response = requests.post(base_url, headers=headers, params=params)
    if response.status_code == 200:
        data = response.json()
        person = data.get("person", {})
        return {
            "first_name": person.get("first_name"),
            "last_name": person.get("last_name"),
            "email": person.get("email"),
            "linkedin_url": person.get("linkedin_url"),
            "organization_name": person.get("organization", {}).get("name")
        }
    else:
        print(f"[✗] Erreur Apollo pour ID {employe_id}: {response.status_code} - {response.text}")
        return None

def enrichir_selection_employes(selection):
    resultat = {}

    for entreprise, bloc in selection.items():
        resultat[entreprise] = {"Employés": []}
        for employe in bloc.get("Employés", []):
            apollo_infos = enrichir_employe_via_apollo(employe["ID"])
            if apollo_infos:
                employe_enrichi = {
                    **employe,
                    **apollo_infos
                }
                resultat[entreprise]["Employés"].append(employe_enrichi)
            else:
                resultat[entreprise]["Employés"].append(employe)  # garder tel quel si erreur Apollo

    return resultat

def send_to_baserow(employee, fonction):
    headers = {
        'Authorization': f'Token {API_KEY_BASEROW}',
        'Content-Type': 'application/json'
    }

    record = {
        "Prénom": employee.get("first_name", ""),
        "Nom": employee.get("last_name", ""),
        "Fonction": fonction,
        "Mail": employee.get("email", ""),
        "Téléphone": "",  # Vide si pas de données pour le téléphone
        "Linkedin": employee.get("linkedin_url", ""),
        "Suivi mail": "Pas contacté",  # Vide par défaut si pas encore suivi
        "Entreprise": employee.get("organization_name", "")
    }

    response = requests.post("https://api.baserow.io/api/database/rows/table/499356/?user_field_names=true", headers=headers, json=record)

    if response.status_code == 200 or response.status_code == 201:
        print(f"✅ Ajouté à Baserow : {employee.get('Prénom')} {employee.get('Nom')}")
    else:
        print(f"❌ Erreur BaseRow pour {employee.get('Prénom')} {employee.get('Nom')} : {response.status_code}")
        print(response.text)

def ajouter_tous_les_employes(mon_dictionnaire, fonction):
    for entreprise, donnees in mon_dictionnaire.items():
        for employe in donnees["Employés"]:
            send_to_baserow(employe, fonction)


def main():
    choix_fonction = input("Choisis le type de poste \n - 1 pour RRH \n - 2 pour Responsable prod \n - 3 pour CEO\n\n\n")
    if choix_fonction =="1":
        TABLE_NAME = RH_TABLE
        critere = PROMPTS["rh"]
        fonction_baserow = "Responsable RH"
    elif choix_fonction == "2":
        TABLE_NAME = RESPPROD_TABLE
        critere = PROMPTS["prod"]
        fonction_baserow = "Responsable prod"
    elif choix_fonction == "3":
        TABLE_NAME = RESPPROD_TABLE
    API_URL_BASEROW = API_URL_BASEROW_TEMPLATE.format(table_id=TABLE_NAME)

    employes = recuperer_employes(API_URL_BASEROW) # récupère la liste de baserow
    groupes_par_entreprise = grouper_par_entreprise(employes)

    selection = selectionner_deux_employes(groupes_par_entreprise, critere)
#print(selection)
    print(selection["DACHSER"])
    input("Appuyez sur Entrée pour continuer...")
    selection_enrichie = enrichir_selection_employes(selection)
#print(selection_enrichie)

    ajouter_tous_les_employes(selection_enrichie, fonction_baserow)

if __name__ == "__main__":
    main()
