import requests
import time
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# =========================================================
# CONFIG
# =========================================================

BASE_URL = "https://prada-saas-prod.cloud.akeneo.com"

PRODUCT_MODELS_URL = f"{BASE_URL}/api/rest/v1/product-models"

# CREDENZIALI API AKENEO
CLIENT_ID = ""
SECRET = ""
USERNAME = ""
PASSWORD = ""

# =========================================================
# SESSION + RETRY
# =========================================================

def create_session():
    session = requests.Session()

    retry_strategy = Retry(
        total=5,
        backoff_factor=2,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET", "POST"]
    )

    adapter = HTTPAdapter(max_retries=retry_strategy)

    session.mount("https://", adapter)

    return session


session = create_session()

# =========================================================
# TOKEN MANAGEMENT
# =========================================================

def get_token():
    """
    Genera un nuovo access token da Akeneo
    """

    url = f"{BASE_URL}/api/oauth/v1/token"

    payload = {
        "grant_type": "password",
        "username": USERNAME,
        "password": PASSWORD
    }

    response = session.post(
        url,
        auth=(CLIENT_ID, SECRET),
        json=payload,
        timeout=60
    )

    response.raise_for_status()

    token = response.json()["access_token"]

    print("Nuovo token generato")

    return token


def create_headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json"
    }


# =========================================================
# RESPONSE PROCESSING
# =========================================================

def process_response(response):

    response.raise_for_status()

    json_data = response.json()

    items = json_data.get("_embedded", {}).get("items", [])

    next_url = json_data.get("_links", {}).get("next", {}).get("href")

    canaleEU = []
    canaleFR = []

    for item in items:

        code = item.get("code")

        values = item.get("values", {})

        if "publicationStatus" in values:

            publication_values = values["publicationStatus"]

            for element in publication_values:

                scope = element.get("scope")
                data = element.get("data")

                if scope == "chEOSEU" and data == "publishedOnline":
                    canaleEU.append(code)

                if scope == "chEOSFR" and data == "publishedOnline":
                    canaleFR.append(code)

    return canaleEU, canaleFR, next_url, len(items)


# =========================================================
# MAIN
# =========================================================

token = get_token()

headers = create_headers(token)

params = {
    "pagination_type": "search_after",
    "limit": 100
}

next_url = PRODUCT_MODELS_URL

page = 1

# COUNTERS
total_analyzed = 0
total_foundEU = 0
total_foundFR = 0

# =========================================================
# FILES
# =========================================================

with open("outputEU.txt", "w", encoding="utf-8") as file_eu, \
     open("outputFR.txt", "w", encoding="utf-8") as file_fr:

    while next_url:

        try:

            # =================================================
            # CHIAMATA API
            # =================================================

            if page == 1:

                response = session.get(
                    next_url,
                    headers=headers,
                    params=params,
                    timeout=60
                )

            else:

                response = session.get(
                    next_url,
                    headers=headers,
                    timeout=60
                )

            # =================================================
            # TOKEN SCADUTO
            # =================================================

            if response.status_code == 401:

                print("""
=================================================
TOKEN SCADUTO
Rigenero token e riprovo stessa pagina...
=================================================
""")

                token = get_token()

                headers = create_headers(token)

                continue

            # =================================================
            # RATE LIMIT
            # =================================================

            if response.status_code == 429:

                retry_after = response.headers.get("Retry-After")

                wait_seconds = int(retry_after) if retry_after else 60

                print(f"""
=================================================
RATE LIMIT RAGGIUNTO
Aspetto {wait_seconds} secondi...
=================================================
""")

                time.sleep(wait_seconds)

                continue

            # =================================================
            # PROCESS RESPONSE
            # =================================================

            foundEU, foundFR, next_url, analyzed_in_page = process_response(response)

            # =================================================
            # SCRITTURA FILE IMMEDIATA
            # =================================================

            for codice in foundEU:
                file_eu.write(f"{codice}\n")

            for codice in foundFR:
                file_fr.write(f"{codice}\n")

            # forza il flush su disco
            file_eu.flush()
            file_fr.flush()

            # =================================================
            # UPDATE COUNTERS
            # =================================================

            total_analyzed += analyzed_in_page

            total_foundEU += len(foundEU)
            total_foundFR += len(foundFR)

            # =================================================
            # LOG
            # =================================================

            print(f"""
========================================
Pagina: {page}

Product model analizzati nella pagina: {analyzed_in_page}
Totale analizzati: {total_analyzed}

Trovati EU nella pagina: {len(foundEU)}
Trovati FR nella pagina: {len(foundFR)}

Totale trovati EU: {total_foundEU}
Totale trovati FR: {total_foundFR}

Next presente: {next_url is not None}
========================================
""")

            page += 1

            # piccolo delay per evitare rate limit
            time.sleep(0.2)

        # =====================================================
        # CONNECTION RESET / NETWORK ERRORS
        # =====================================================

        except requests.exceptions.ConnectionError as e:

            print(f"""
=================================================
ERRORE DI CONNESSIONE

{e}

Aspetto 15 secondi e riprovo stessa pagina...
=================================================
""")

            time.sleep(15)

            continue

        # =====================================================
        # TIMEOUT
        # =====================================================

        except requests.exceptions.Timeout:

            print(f"""
=================================================
TIMEOUT

Aspetto 15 secondi e riprovo stessa pagina...
=================================================
""")

            time.sleep(15)

            continue

        # =====================================================
        # HTTP ERROR
        # =====================================================

        except requests.exceptions.HTTPError as e:

            print(f"""
=================================================
HTTP ERROR

Pagina: {page}

Errore:
{e}

Body:
{response.text}
=================================================
""")

            break

        # =====================================================
        # GENERIC ERROR
        # =====================================================

        except Exception as e:

            print(f"""
=================================================
ERRORE GENERICO

Pagina: {page}

Errore:
{e}
=================================================
""")

            break


# =========================================================
# FINALE
# =========================================================

print("\n========== RISULTATO FINALE ==========")

print(f"Totale product model analizzati: {total_analyzed}")

print(f"Totale trovati EU: {total_foundEU}")

print(f"Totale trovati FR: {total_foundFR}")