import pandas as pd
from collections import defaultdict, Counter
from datetime import datetime
from fuzzywuzzy import fuzz  # For fuzzy string matching
from fuzzywuzzy import process
import re
import psycopg2
from psycopg2.extras import RealDictCursor

def analyze_sectors(df):
    """
    Analyze sectors data to understand unique values and duplicates.
    """
    # Get all non-null sector values
    all_sectors = df[pd.notna(df['quartier'])]['quartier'].str.strip()

    # Count occurrences of each sector
    sector_counts = Counter(all_sectors)

    print("\n=== Sector Analysis ===")
    print(f"Total sector occurrences: {len(all_sectors)}")
    print(f"Unique sector names: {len(sector_counts)}")

    print("\n=== Top 10 Most Common Sectors ===")
    for sector, count in sector_counts.most_common(10):
        print(f"'{sector}': {count} occurrences")

    return sector_counts


def process_excel_data(file_path):
    """
    Process the Excel file containing pharmacy data and extract all cities and sectors.
    """
    try:
        # Read the Excel file
        df = pd.read_excel(file_path)

        print("\n=== Initial Data Statistics ===")
        print(f"Total rows in Excel: {len(df)}")
        print(f"Unique cities in VILLE column: {df['VILLE'].nunique()}")
        print(f"Unique sectors in quartier column: {df['quartier'].nunique()}")

        # Analyze sectors in detail
        sector_counts = analyze_sectors(df)

        # Get unique cities and sectors
        all_cities = set(df[pd.notna(df['VILLE'])]['VILLE'].str.strip())
        all_sectors = set(df[pd.notna(df['quartier'])]['quartier'].str.strip())

        # Get the first city association for each sector (if any)
        sector_city_map = {}
        for _, row in df.iterrows():
            if pd.notna(row['quartier']) and pd.notna(row['VILLE']):
                sector = row['quartier'].strip()
                city = row['VILLE'].strip()
                if sector not in sector_city_map:  # Only take the first city association
                    sector_city_map[sector] = city

        print("\n=== Final Statistics ===")
        print(f"Total unique cities: {len(all_cities)}")
        print(f"Total unique sectors: {len(all_sectors)}")

        return {
            'all_cities': sorted(list(all_cities)),
            'all_sectors': sorted(list(all_sectors)),
            'sector_city_map': sector_city_map
        }

    except Exception as e:
        print(f"Error processing the Excel file: {str(e)}")
        raise


def generate_sql_queries(data):
    """
    Generate SQL INSERT queries for cities and sectors.
    """
    if not data:
        return None, None

    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cities_sql = []
    sectors_sql = []

    # Generate city inserts
    city_id_map = {}
    for i, city in enumerate(data['all_cities'], start=1):
        city_id_map[city] = i
        city_sql = f"""INSERT INTO public.ville (id, libelle, datecreation, datemodification)
SELECT {i}, '{city}', '{current_time}', '{current_time}'
WHERE NOT EXISTS (SELECT 1 FROM public.villes WHERE libelle = '{city}');"""
        cities_sql.append(city_sql)

    # Generate sector inserts - one per unique sector
    for sector in data['all_sectors']:
        # Get the associated city (if any)
        city = data['sector_city_map'].get(sector)
        city_id = city_id_map[city] if city else 'NULL'

        sector_sql = f"""INSERT INTO public.secteur (libelle, ville_id, datecreation, datemodification)
SELECT '{sector}', {city_id}, '{current_time}', '{current_time}'
WHERE NOT EXISTS (SELECT 1 FROM public.secteurs WHERE libelle = '{sector}');"""
        sectors_sql.append(sector_sql)

    return cities_sql, sectors_sql


def save_sql_queries(cities_sql, sectors_sql, output_file="insert_queries.sql"):
    """
    Save the SQL queries to a file.
    """
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("-- Start Transaction\n")
        f.write("BEGIN;\n\n")

        f.write("-- Cities INSERT statements\n")
        f.write("\n".join(cities_sql))
        f.write("\n\n-- Sectors INSERT statements\n")
        f.write("\n".join(sectors_sql))

        f.write("\n\nCOMMIT;\n")

    print(f"\nSQL queries have been saved to '{output_file}'")


def pad_code(code):
    """
    Pad the code to 4 digits with leading zeros.
    """
    if pd.isna(code):
        return 'NULL'

    # Convert to string and remove any decimal points or scientific notation
    code_str = str(int(float(str(code).replace(',', '.'))))
    # Pad with zeros to 4 digits
    padded_code = code_str.zfill(4)
    return f"'{padded_code}'"

def round_coordinate(value):
    """
    Round coordinate value to match PostgreSQL numeric(12,8) constraints
    """
    if pd.isna(value):
        return 'NULL'
    try:
        # Round to 8 decimal places and ensure it's within bounds
        rounded = round(float(value), 8)
        if abs(rounded) >= 10000:  # Check if value exceeds PostgreSQL limits
            return 'NULL'
        return str(rounded)
    except:
        return 'NULL'

def generate_pharmacies_sql(df, city_id_map, sector_id_map):
    """
    Generate SQL INSERT statements for pharmacies table with proper mappings.
    """
    df['Code telcontact V1'] = df['Code telcontact V1'].astype(str)
    pharmacies_sql = []

    for idx, row in df.iterrows():
        # Get city and sector IDs
        ville = row['VILLE'].strip() if pd.notna(row['VILLE']) else None
        quartier = row['quartier'].strip() if pd.notna(row['quartier']) else None

        ville_id = city_id_map.get(ville, 'NULL') if ville else 'NULL'
        secteur_id = sector_id_map.get(quartier, 'NULL') if quartier else 'NULL'

        # Handle code_unique with proper padding
        code_unique = pad_code(row['Code telcontact V1'])

        # Handle coordinates with proper rounding
        longitude = round_coordinate(row['longitude'])
        latitude = round_coordinate(row['latitude'])

        # Handle other columns
        pharmacy_id = idx + 1
        raison_sociale = f"'{row['Raisoc'].replace("'", "''")}'" if pd.notna(row['Raisoc']) else 'NULL'
        adresse1 = f"'{row['Adresse initial'].replace("'", "''")}'" if pd.notna(row['Adresse initial']) else 'NULL'
        adresse2 = f"'{row['Adresse retraitée'].replace("'", "''")}'" if pd.notna(row['Adresse retraitée']) else 'NULL'
        adresse3 = f"'{row['code postal']}'" if pd.notna(row['code postal']) else 'NULL'
        tel = f"'{row['tel']}'" if pd.notna(row['tel']) else '''05 00 00 00 00'''

        sql = f"""INSERT INTO public.pharmacie (
            id, idhash, code_unique, nom_responsable, raison_sociale, raison_sociale_ar,
            statut_juridique, adresse1, adresse1_ar, adresse2, adresse2_ar, adresse3, adresse3_ar,
            siteweb, tel, gsm, fax, longitude, latitude, datesuppression, statut,
            date_publication, datecreation, datemodification, localite_id, ville_id,
            commentaires, secteur, secteur_id
        ) VALUES (
            {pharmacy_id}, {pharmacy_id}, {code_unique}, NULL, {raison_sociale}, 'Default',
            NULL, {adresse1}, 'Default', {adresse2}, NULL, {adresse3}, NULL,
            NULL, {tel}, NULL, NULL, {longitude}, {latitude}, NULL, 'P',
            NULL, NULL, NULL, NULL, {ville_id},
            NULL, NULL, {secteur_id}
        );"""

        pharmacies_sql.append(sql)

    return pharmacies_sql


def generate_all_sql_queries(data, df):
    """
    Generate all SQL queries for cities, sectors, and pharmacies.
    """
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Generate city inserts and ID map
    city_id_map = {}
    cities_sql = []
    for i, city in enumerate(data['all_cities'], start=1):
        city_id_map[city] = i
        city_sql = f"""INSERT INTO public.ville (id, libelle, datecreation, datemodification)
SELECT {i}, '{city}', '{current_time}', '{current_time}'
WHERE NOT EXISTS (SELECT 1 FROM public.ville WHERE libelle = '{city}');"""
        cities_sql.append(city_sql)

    # Generate sector inserts and ID map
    sector_id_map = {}
    sectors_sql = []
    for i, sector in enumerate(data['all_sectors'], start=1):
        sector_id_map[sector] = i
        city = data['sector_city_map'].get(sector)
        city_id = city_id_map[city] if city else 'NULL'

        sector_sql = f"""INSERT INTO public.secteur (id, libelle, ville_id, datecreation, datemodification)
SELECT {i}, '{sector}', {city_id}, '{current_time}', '{current_time}'
WHERE NOT EXISTS (SELECT 1 FROM public.secteur WHERE libelle = '{sector}');"""
        sectors_sql.append(sector_sql)

    # Generate pharmacy inserts
    pharmacies_sql = generate_pharmacies_sql(df, city_id_map, sector_id_map)

    return cities_sql, sectors_sql, pharmacies_sql


def save_all_sql_queries(cities_sql, sectors_sql, pharmacies_sql, output_file="insert_queries.sql"):
    """
    Save all SQL queries to file.
    """
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("-- Start Transaction\n")
        f.write("BEGIN;\n\n")

        f.write("-- Cities INSERT statements\n")
        f.write("\n".join(cities_sql))

        f.write("\n\n-- Sectors INSERT statements\n")
        f.write("\n".join(sectors_sql))

        f.write("\n\n-- Pharmacies INSERT statements\n")
        f.write("\n".join(pharmacies_sql))

        f.write("\n\nCOMMIT;\n")

    print(f"\nSQL queries have been saved to '{output_file}'")


def process_client_data(client_file, existing_pharmacies_df, ville_id_map):
    try:
        # Read client data as strings to preserve exact format
        clients_df = pd.read_csv(client_file, sep='|', encoding='utf-8', dtype={'cli_code': str})

        print(f"\n=== Client Data Statistics ===")
        print(f"Total client records: {len(clients_df)}")

        updates_sql = []
        inserts_sql = []
        skipped_rows = []
        error_rows = []
        duplicate_codes = []

        next_id = len(existing_pharmacies_df) + 1

        # Track processed codes to identify duplicates
        processed_codes = set()

        # Ensure code columns are strings and properly padded
        existing_pharmacies_df['Code telcontact V1'] = existing_pharmacies_df['Code telcontact V1'].astype(str).apply(
            lambda x: str(int(float(x))).zfill(4))
        clients_df['cli_code'] = clients_df['cli_code'].astype(str).apply(lambda x: str(x).zfill(4))

        for idx, client in clients_df.iterrows():
            try:
                # Check for null or empty values in required fields
                if pd.isna(client['cli_code']) or str(client['cli_code']).strip() == '':
                    skipped_rows.append({
                        'index': idx,
                        'reason': 'Missing or empty client code',
                        'data': client.to_dict()
                    })
                    continue

                # Check for duplicate codes in client file
                if client['cli_code'] in processed_codes:
                    duplicate_codes.append({
                        'index': idx,
                        'code': client['cli_code'],
                        'data': client.to_dict()
                    })
                    continue

                processed_codes.add(client['cli_code'])

                # Check if pharmacy exists
                existing_pharmacy = existing_pharmacies_df[
                    existing_pharmacies_df['Code telcontact V1'] == client['cli_code']
                    ]

                if not existing_pharmacy.empty:
                    # Generate UPDATE statement if there's pharmacist data
                    if pd.notna(client['nom_pharmacien']):
                        update_sql = f"""UPDATE public.pharmacie 
SET nom_responsable = '{client['nom_pharmacien'].replace("'", "''")}'
WHERE code_unique = '{client['cli_code']}';"""
                        updates_sql.append(update_sql)
                else:
                    # Process new insert
                    ville_id = 'NULL'
                    if pd.notna(client['cli_liv_ville']):
                        best_match = process.extractOne(
                            client['cli_liv_ville'],
                            ville_id_map.keys(),
                            scorer=fuzz.token_sort_ratio,
                            score_cutoff=80
                        )
                        if best_match:
                            ville_id = ville_id_map[best_match[0]]

                        # In the INSERT generation part:
                        insert_sql = f"""INSERT INTO public.pharmacie (
                            id, idhash, code_unique, nom_responsable, raison_sociale, raison_sociale_ar,
                            statut_juridique, adresse1, adresse1_ar, adresse2, adresse2_ar, adresse3, adresse3_ar,
                            siteweb, tel, gsm, fax, longitude, latitude, datesuppression, statut,
                            date_publication, datecreation, datemodification, localite_id, ville_id,
                            commentaires, secteur, secteur_id
                        ) VALUES (
                            {next_id}, {next_id}, '{client['cli_code']}',
                            {f"'{client['nom_pharmacien'].replace("'", "''")}'" if pd.notna(client['nom_pharmacien']) else 'NULL'},
                            {f"'{client['cli_liv_soc'].replace("'", "''")}'" if pd.notna(client['cli_liv_soc']) else 'NULL'},
                            'Default',
                            NULL,
                            {f"'{client['cli_liv_adresse'].replace("'", "''")}'" if pd.notna(client['cli_liv_adresse']) else 'NULL'},
                            'Default',
                            {f"'{client['cli_liv_localite'].replace("'", "''")}'" if pd.notna(client['cli_liv_localite']) else 'NULL'},
                            NULL, NULL, NULL, NULL,
                            {f"'{client['cli_liv_tel']}'" if pd.notna(client['cli_liv_tel']) else 'NULL'},
                            NULL, NULL, NULL, NULL, NULL, 'P',
                            NULL, NULL, NULL, NULL, {ville_id},
                            NULL, NULL, NULL
                        );"""

                    inserts_sql.append(insert_sql)
                    next_id += 1

            except Exception as row_error:
                error_rows.append({
                    'index': idx,
                    'error': str(row_error),
                    'data': client.to_dict()
                })

        # Print comprehensive statistics
        print("\n=== Detailed Client Processing Statistics ===")
        print(f"Total records: {len(clients_df)}")
        print(f"Successfully processed: {len(updates_sql) + len(inserts_sql)}")
        print(f"  - Updates generated: {len(updates_sql)}")
        print(f"  - Inserts generated: {len(inserts_sql)}")
        print(f"Skipped rows: {len(skipped_rows)}")
        print(f"Duplicate codes: {len(duplicate_codes)}")
        print(f"Error rows: {len(error_rows)}")
        print(
            f"Total accounted for: {len(updates_sql) + len(inserts_sql) + len(skipped_rows) + len(duplicate_codes) + len(error_rows)}")

        if len(clients_df) != (
                len(updates_sql) + len(inserts_sql) + len(skipped_rows) + len(duplicate_codes) + len(error_rows)):
            print("\nWARNING: Not all records are accounted for!")
            print(
                f"Missing records: {len(clients_df) - (len(updates_sql) + len(inserts_sql) + len(skipped_rows) + len(duplicate_codes) + len(error_rows))}")

        # Print sample of problematic rows
        if duplicate_codes:
            print("\n=== Sample Duplicate Codes ===")
            for row in duplicate_codes[:5]:
                print(f"Row {row['index']}: Code {row['code']}")

        if skipped_rows:
            print("\n=== Sample Skipped Rows ===")
            for row in skipped_rows[:5]:
                print(f"Row {row['index']}: {row['reason']}")

        if error_rows:
            print("\n=== Sample Error Rows ===")
            for row in error_rows[:5]:
                print(f"Row {row['index']}: {row['error']}")

        return updates_sql, inserts_sql

    except Exception as e:
        print(f"Error in process_client_data: {str(e)}")
        return [], []


def save_client_sql_queries(updates_sql, inserts_sql, output_file="pharmacie_client.sql"):
    """
    Save client-related SQL queries to file.
    """
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("-- Start Transaction\n")
        f.write("BEGIN;\n\n")

        if updates_sql:
            f.write("-- Update statements for existing pharmacies\n")
            f.write("\n".join(updates_sql))
            f.write("\n\n")

        if inserts_sql:
            f.write("-- Insert statements for new pharmacies\n")
            f.write("\n".join(inserts_sql))
            f.write("\n\n")

        f.write("COMMIT;\n")

    print(f"\nClient SQL queries have been saved to '{output_file}'")
    print(f"Updates to process: {len(updates_sql)}")
    print(f"New inserts to process: {len(inserts_sql)}")


def process_all_clients_data(client_file, excel_df, ville_id_map, sector_id_map, start_id=1):
    """
    Process all client data and generate INSERT statements for all rows,
    including data from matching Excel records.
    """
    try:
        # Read client data as strings
        clients_df = pd.read_csv(client_file, sep='|', encoding='utf-8', dtype={'cli_code': str})

        # Prepare Excel data for matching
        excel_df['Code telcontact V1'] = excel_df['Code telcontact V1'].astype(str).apply(
            lambda x: str(int(float(str(x)))).zfill(4))

        print(f"\n=== Client Data Statistics ===")
        print(f"Total client records to insert: {len(clients_df)}")

        inserts_sql = []
        error_rows = []
        matches_found = 0

        # Process each client row
        for idx, client in clients_df.iterrows():
            try:
                current_id = start_id + idx
                client_code = str(client['cli_code']).zfill(4)

                # Look up matching record in Excel file
                matching_excel = excel_df[excel_df['Code telcontact V1'] == client_code]
                if not matching_excel.empty:
                    matches_found += 1
                    # Get coordinates and sector from Excel
                    longitude = round_coordinate(matching_excel.iloc[0]['longitude'])
                    latitude = round_coordinate(matching_excel.iloc[0]['latitude'])
                    quartier = matching_excel.iloc[0]['quartier'].strip() if pd.notna(
                        matching_excel.iloc[0]['quartier']) else None
                    secteur_id = sector_id_map.get(quartier, 'NULL') if quartier else 'NULL'
                else:
                    longitude = 'NULL'
                    latitude = 'NULL'
                    secteur_id = 'NULL'

                # Process ville_id
                ville_id = 'NULL'
                if pd.notna(client['cli_liv_ville']):
                    best_match = process.extractOne(
                        client['cli_liv_ville'],
                        ville_id_map.keys(),
                        scorer=fuzz.token_sort_ratio,
                        score_cutoff=80
                    )
                    if best_match:
                        ville_id = ville_id_map[best_match[0]]

                # Generate INSERT statement
                insert_sql = f"""INSERT INTO public.pharmacie (
                    id, idhash, code_unique, nom_responsable, raison_sociale, raison_sociale_ar,
                    statut_juridique, adresse1, adresse1_ar, adresse2, adresse2_ar, adresse3, adresse3_ar,
                    siteweb, tel, gsm, fax, longitude, latitude, datesuppression, statut,
                    date_publication, datecreation, datemodification, localite_id, ville_id,
                    commentaires, secteur, secteur_id
                ) VALUES (
                    {current_id}, {current_id}, '{client_code}',
                    {f"'{client['nom_pharmacien'].replace("'", "''")}'" if pd.notna(client['nom_pharmacien']) else 'NULL'},
                    {f"'Pharmacie {client['cli_liv_soc'].replace("'", "''")}'" if pd.notna(client['cli_liv_soc']) else 'NULL'},
                    'Default',
                    NULL,
                    {f"'{client['cli_liv_adresse'].replace("'", "''")}'" if pd.notna(client['cli_liv_adresse']) else 'NULL'},
                    'Default',
                    {f"'{client['cli_liv_localite'].replace("'", "''")}'" if pd.notna(client['cli_liv_localite']) else 'NULL'},
                    NULL, NULL, NULL, NULL,
                    {f"'{client['cli_liv_tel']}'" if pd.notna(client['cli_liv_tel']) else '05 00 00 00 00'},
                    NULL, NULL, {longitude}, {latitude}, NULL, 'P',
                    NULL, NULL, NULL, NULL, {ville_id},
                    NULL, NULL, {secteur_id}
                );"""

                inserts_sql.append(insert_sql)

            except Exception as row_error:
                error_rows.append({
                    'index': idx,
                    'error': str(row_error),
                    'data': client.to_dict()
                })

        # Print statistics
        print("\n=== Processing Statistics ===")
        print(f"Successfully generated inserts: {len(inserts_sql)}")
        print(f"Records with matching Excel data: {matches_found}")
        print(f"Error rows: {len(error_rows)}")

        if error_rows:
            print("\n=== Sample Error Rows ===")
            for row in error_rows[:5]:
                print(f"Row {row['index']}: {row['error']}")

        return inserts_sql

    except Exception as e:
        print(f"Error processing client data: {str(e)}")
        return []


def save_all_clients_sql(inserts_sql, output_file="pharmacie_client_2.sql"):
    """
    Save all client INSERT statements to file.
    """
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("-- Start Transaction\n")
        f.write("BEGIN;\n\n")

        f.write("-- Insert statements for all clients\n")
        f.write("\n".join(inserts_sql))

        f.write("\n\nCOMMIT;\n")

    print(f"\nClient SQL queries have been saved to '{output_file}'")
    print(f"Total inserts to process: {len(inserts_sql)}")


######################### Duplicates #########################

def clean_address(address):
    """
    Clean address string by removing special characters, converting to lowercase,
    removing duplicate spaces, and standardizing quartier notation.
    """
    if pd.isna(address):
        return ''

    # Convert to string and lowercase
    address = str(address).lower()

    # Replace Q. with Quartier
    address = address.replace('q.', 'quartier:')

    # Remove special characters except letters, numbers, and spaces
    import re
    address = re.sub(r'[^a-z0-9\s]', ' ', address)

    # Remove duplicate spaces
    address = ' '.join(address.split())

    return address


def process_duplicates(duplicates_file, inserts_sql, output_file="duplicated_rows.txt"):
    """
    Process duplicates file and find matching rows in pharmacy inserts.
    """
    try:
        # Read duplicates file
        df_duplicates = pd.read_excel(duplicates_file, sheet_name='Feuille1')
        print(f"\n=== Processing Duplicates ===")
        print(f"Total duplicate pairs to check: {len(df_duplicates)}")

        # Extract pharmacy data from inserts_sql
        pharmacy_data = []
        for insert in inserts_sql:
            try:
                # Extract all relevant data using regex
                code_unique = re.search(r"code_unique, '([^']+)'", insert)
                adresse1 = re.search(r"adresse1, '([^']+)'", insert)
                raison_sociale = re.search(r"raison_sociale, '([^']+)'", insert)
                tel = re.search(r"tel, '([^']+)'", insert)
                ville_id = re.search(r"ville_id, ([^,]+),", insert)

                if code_unique:
                    pharmacy_data.append({
                        'code_unique': code_unique.group(1),
                        'adresse1': adresse1.group(1) if adresse1 else 'NULL',
                        'raison_sociale': raison_sociale.group(1) if raison_sociale else 'NULL',
                        'tel': tel.group(1) if tel else 'NULL',
                        'ville_id': ville_id.group(1) if ville_id else 'NULL',
                        'full_insert': insert
                    })
            except Exception as e:
                continue

        print(f"\nExtracted {len(pharmacy_data)} pharmacy records")

        # Process each duplicate pair
        matches_found = 0
        comparisons_logged = 0

        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("=== Detailed Comparison Log ===\n\n")

            for idx, row in df_duplicates.iterrows():
                code1 = str(row['Code_client 1']).zfill(4)
                code2 = str(row['Code_client 2']).zfill(4)

                # Find corresponding pharmacy records
                pharmacy1 = next((p for p in pharmacy_data if p['code_unique'] == code1), None)
                pharmacy2 = next((p for p in pharmacy_data if p['code_unique'] == code2), None)

                # Log first 10 comparisons
                if comparisons_logged < 10:
                    f.write(f"\n=== Comparison {comparisons_logged + 1} ===\n")
                    f.write(f"Code_client 1: {code1}\n")
                    f.write(f"Code_client 2: {code2}\n\n")

                    if pharmacy1:
                        f.write("First Pharmacy Details:\n")
                        f.write(f"Code: {pharmacy1['code_unique']}\n")
                        f.write(f"Raison Sociale: {pharmacy1['raison_sociale']}\n")
                        f.write(f"Original Address: {pharmacy1['adresse1']}\n")
                        f.write(f"Cleaned Address: {clean_address(pharmacy1['adresse1'])}\n")
                        f.write(f"Tel: {pharmacy1['tel']}\n")
                        f.write(f"Ville ID: {pharmacy1['ville_id']}\n")
                    else:
                        f.write(f"No pharmacy found for code {code1}\n")

                    f.write("\n")

                    if pharmacy2:
                        f.write("Second Pharmacy Details:\n")
                        f.write(f"Code: {pharmacy2['code_unique']}\n")
                        f.write(f"Raison Sociale: {pharmacy2['raison_sociale']}\n")
                        f.write(f"Original Address: {pharmacy2['adresse1']}\n")
                        f.write(f"Cleaned Address: {clean_address(pharmacy2['adresse1'])}\n")
                        f.write(f"Tel: {pharmacy2['tel']}\n")
                        f.write(f"Ville ID: {pharmacy2['ville_id']}\n")
                    else:
                        f.write(f"No pharmacy found for code {code2}\n")

                    f.write("\n" + "=" * 50 + "\n")
                    comparisons_logged += 1

                # Check for matches
                if pharmacy1 and pharmacy2:
                    addr1 = clean_address(pharmacy1['adresse1'])
                    addr2 = clean_address(pharmacy2['adresse1'])

                    if addr1 == addr2 and addr1:
                        matches_found += 1

        print(f"\n=== Duplicate Processing Results ===")
        print(f"Total pairs processed: {len(df_duplicates)}")
        print(f"Matching addresses found: {matches_found}")
        print(f"Results written to: {output_file}")
        print("\nPlease check the output file for detailed comparison logs of the first 10 pairs.")

    except Exception as e:
        print(f"Error processing duplicates: {str(e)}")
        raise

######################## End Duplicates #########################



######################## Duplicates 2 #########################

def get_pharmacy_data_from_db(code_unique, cursor):
    """
    Fetch pharmacy data from database for a specific code_unique,
    including geographical coordinates and sector information.
    """
    query = """
    SELECT 
        p.id, 
        p.code_unique, 
        p.raison_sociale, 
        p.adresse1, 
        p.tel, 
        p.ville_id,
        p.longitude,
        p.latitude,
        p.secteur_id,
        v.libelle as ville_name,
        s.libelle as secteur_name
    FROM public.pharmacie p
    LEFT JOIN public.ville v ON p.ville_id = v.id
    LEFT JOIN public.secteur s ON p.secteur_id = s.id
    WHERE p.code_unique = %s
    """

    # print(f"\nExecuting query for code: {code_unique}")
    # print(f"Query: {cursor.mogrify(query, (code_unique,))}")

    cursor.execute(query, (code_unique,))
    result = cursor.fetchone()

    # if result:
    #     print(f"Found pharmacy: {dict(result)}")
    # else:
    #     print(f"No pharmacy found for code: {code_unique}")

    return result

def process_duplicates_from_db(duplicates_file, db_params, output_file="duplicated_rows.txt"):
    """
    Process duplicates by querying the database directly with detailed address logging.
    """
    try:
        # Read duplicates file
        df_duplicates = pd.read_excel(duplicates_file, sheet_name='Feuille1')
        print(f"\n=== Processing Duplicates ===")
        print(f"Total duplicate pairs to check: {len(df_duplicates)}")

        # Connect to database
        print("\nConnecting to database...")
        conn = psycopg2.connect(**db_params)
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        print("Database connection established")

        # Process each duplicate pair
        matches_found = 0
        total_pairs_checked = 0

        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("=== Detailed Comparison Log ===\n\n")

            for idx, row in df_duplicates.iterrows():
                total_pairs_checked += 1
                code1 = str(int(row['Code_client 1'])).zfill(4)
                code2 = str(int(row['Code_client 2'])).zfill(4)

                # print(f"\n--- Processing Pair {total_pairs_checked}/{len(df_duplicates)} ---")
                # print(f"Comparing codes: {code1} vs {code2}")

                # Fetch pharmacy records from database
                pharmacy1 = get_pharmacy_data_from_db(code1, cursor)
                pharmacy2 = get_pharmacy_data_from_db(code2, cursor)

                # Log comparison details
                f.write(f"\n=== Comparison {total_pairs_checked} ===\n")
                f.write(f"Codes being compared: {code1} vs {code2}\n\n")

                if pharmacy1 and pharmacy2:
                    addr1 = clean_address(pharmacy1['adresse1'])
                    addr2 = clean_address(pharmacy2['adresse1'])

                    f.write("First Pharmacy:\n")
                    f.write(f"ID: {pharmacy1['id']}\n")
                    f.write(f"Raison Sociale: {pharmacy1['raison_sociale']}\n")
                    f.write(f"Original Address: {pharmacy1['adresse1']}\n")
                    f.write(f"Cleaned Address: {addr1}\n")
                    f.write(f"City: {pharmacy1['ville_name']}\n")
                    f.write(f"Sector: {pharmacy1['secteur_name'] if pharmacy1['secteur_name'] else 'Not specified'}\n")
                    f.write(f"Coordinates: ({pharmacy1['longitude']}, {pharmacy1['latitude']})\n\n")

                    f.write("Second Pharmacy:\n")
                    f.write(f"ID: {pharmacy2['id']}\n")
                    f.write(f"Raison Sociale: {pharmacy2['raison_sociale']}\n")
                    f.write(f"Original Address: {pharmacy2['adresse1']}\n")
                    f.write(f"Cleaned Address: {addr2}\n")
                    f.write(f"City: {pharmacy2['ville_name']}\n")
                    f.write(f"Sector: {pharmacy2['secteur_name'] if pharmacy2['secteur_name'] else 'Not specified'}\n")
                    f.write(f"Coordinates: ({pharmacy2['longitude']}, {pharmacy2['latitude']})\n\n")

                    if addr1 == addr2 and addr1:
                        matches_found += 1
                        f.write("*** MATCH FOUND ***\n")
                        # print(f"Match found between {code1} and {code2}")
                else:
                    if not pharmacy1:
                        f.write(f"No pharmacy found for code {code1}\n")
                    if not pharmacy2:
                        f.write(f"No pharmacy found for code {code2}\n")

                f.write("\n" + "=" * 50 + "\n")

                # Print progress every 100 pairs
                if total_pairs_checked % 100 == 0:
                    print(f"\nProgress: {total_pairs_checked}/{len(df_duplicates)} pairs processed")
                    print(f"Matches found so far: {matches_found}")

        cursor.close()
        conn.close()

        print(f"\n=== Final Results ===")
        print(f"Total pairs processed: {total_pairs_checked}")
        print(f"Matching addresses found: {matches_found}")
        print(f"Detailed results written to: {output_file}")

    except Exception as e:
        print(f"Error processing duplicates: {str(e)}")
        raise


######################## End Duplicates 2 #########################


######################## Delete Queries #########################


def generate_delete_queries(duplicates_file, db_params, output_file="remove_from_pharmacie.sql"):
    """
    Generate SQL DELETE queries based on comparison of duplicate pharmacies.
    Rules:
    1. If one pharmacy has coordinates/sector and other doesn't - delete the one without
    2. If both lack coordinates/sector - mark both for deletion with TO_VERIFY comment
    """
    try:
        # Read duplicates file
        df_duplicates = pd.read_excel(duplicates_file, sheet_name='Feuille1')
        print(f"\n=== Generating Delete Queries ===")
        print(f"Total duplicate pairs to process: {len(df_duplicates)}")

        # Connect to database
        conn = psycopg2.connect(**db_params)
        cursor = conn.cursor(cursor_factory=RealDictCursor)

        delete_queries = []
        verify_queries = []
        processed_pairs = 0
        total_deletes = 0

        for idx, row in df_duplicates.iterrows():
            processed_pairs += 1
            code1 = str(int(row['Code_client 1'])).zfill(4)
            code2 = str(int(row['Code_client 2'])).zfill(4)

            # Fetch pharmacy records
            pharmacy1 = get_pharmacy_data_from_db(code1, cursor)
            pharmacy2 = get_pharmacy_data_from_db(code2, cursor)

            if pharmacy1 and pharmacy2:
                has_data1 = (pharmacy1['longitude'] is not None or pharmacy1['secteur_id'] is not None)
                has_data2 = (pharmacy2['longitude'] is not None or pharmacy2['secteur_id'] is not None)

                if has_data1 and not has_data2:
                    # Delete pharmacy2 as it lacks data
                    query = f"DELETE FROM public.pharmacie WHERE code_unique = '{code2}';"
                    delete_queries.append(query)
                    total_deletes += 1
                elif has_data2 and not has_data1:
                    # Delete pharmacy1 as it lacks data
                    query = f"DELETE FROM public.pharmacie WHERE code_unique = '{code1}';"
                    delete_queries.append(query)
                    total_deletes += 1
                elif not has_data1 and not has_data2:
                    # Both lack data - mark both for verification
                    verify_queries.extend([
                        f"-- TO_VERIFY: Both pharmacies lack coordinates and sector data",
                        f"DELETE FROM public.pharmacie WHERE code_unique = '{code1}';",
                        f"DELETE FROM public.pharmacie WHERE code_unique = '{code2}';"
                    ])
                    total_deletes += 2

            # Print progress every 100 pairs
            if processed_pairs % 100 == 0:
                print(f"Progress: {processed_pairs}/{len(df_duplicates)} pairs processed")

        cursor.close()
        conn.close()

        # Write queries to file
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("-- Start Transaction\n")
            f.write("BEGIN;\n\n")

            if delete_queries:
                f.write("-- Deleting duplicates where one pharmacy lacks data\n")
                f.write("\n".join(delete_queries))
                f.write("\n\n")

            if verify_queries:
                f.write("-- Duplicates where both pharmacies lack data (needs verification)\n")
                f.write("\n".join(verify_queries))
                f.write("\n")

            f.write("\nCOMMIT;\n")

        print(f"\n=== Delete Query Generation Complete ===")
        print(f"Total pairs processed: {processed_pairs}")
        print(f"Total delete queries generated: {total_deletes}")
        print(f"Queries written to: {output_file}")

    except Exception as e:
        print(f"Error generating delete queries: {str(e)}")
        raise

######################## END Delete Queries #########################



# Database connection parameters
DB_PARAMS = {
    'dbname': 'TempOfficielPharma',
    'user': 'postgres',
    'password': 'postgres',
    'host': 'localhost',
    'port': 5432
}

# Add this to your main section:
if __name__ == "__main__":
    file_path = "pharmacies.xlsx"
    client_file = "clients_17.csv"
    duplicates_file = "client_telecontact_doublons.xlsx"

    try:
        # Process main pharmacy data first to get mappings
        print("\n=== Processing Main Pharmacy Data ===")
        df = pd.read_excel(file_path)
        data = process_excel_data(file_path)

        if data:
            # Create ID maps
            city_id_map = {city: i + 1 for i, city in enumerate(data['all_cities'])}
            sector_id_map = {sector: i + 1 for i, sector in enumerate(data['all_sectors'])}

            # Process all clients data
            print("\n=== Processing All Clients Data ===")
            inserts_sql = process_all_clients_data(client_file, df, city_id_map, sector_id_map)

            if inserts_sql:
                save_all_clients_sql(inserts_sql)

                # Process duplicates using database connection
                print("\n=== Processing Duplicate Checks from Database ===")
                try:
                    process_duplicates_from_db(duplicates_file, DB_PARAMS)
                except Exception as db_error:
                    print(f"Error checking duplicates in database: {str(db_error)}")


                # Generate delete queries
                print("\n=== Generating Delete Queries ===")
                try:
                    generate_delete_queries(duplicates_file, DB_PARAMS)
                except Exception as del_error:
                    print(f"Error generating delete queries: {str(del_error)}")

            else:
                print("No client data to process")

    except Exception as e:
        print(f"Script failed with error: {str(e)}")
        raise