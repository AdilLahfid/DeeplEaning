import pandas as pd
from collections import defaultdict, Counter
from datetime import datetime
from fuzzywuzzy import fuzz  # For fuzzy string matching
from fuzzywuzzy import process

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


def process_all_clients_data(client_file, ville_id_map, start_id=1):
    """
    Process all client data and generate INSERT statements for all rows.
    """
    try:
        # Read client data as strings
        clients_df = pd.read_csv(client_file, sep='|', encoding='utf-8', dtype={'cli_code': str})

        print(f"\n=== Client Data Statistics ===")
        print(f"Total client records to insert: {len(clients_df)}")

        inserts_sql = []
        error_rows = []

        # Process each client row
        for idx, client in clients_df.iterrows():
            try:
                current_id = start_id + idx
                client_code = str(client['cli_code']).zfill(4)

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
                    {f"'{client['cli_liv_soc'].replace("'", "''")}'" if pd.notna(client['cli_liv_soc']) else 'NULL'},
                    'Default',
                    NULL,
                    {f"'{client['cli_liv_adresse'].replace("'", "''")}'" if pd.notna(client['cli_liv_adresse']) else 'NULL'},
                    'Default',
                    {f"'{client['cli_liv_localite'].replace("'", "''")}'" if pd.notna(client['cli_liv_localite']) else 'NULL'},
                    NULL, NULL, NULL, NULL,
                    {f"'{client['cli_liv_tel']}'" if pd.notna(client['cli_liv_tel']) else '05 00 00 00 00'},
                    NULL, NULL, NULL, NULL, NULL, 'P',
                    NULL, NULL, NULL, NULL, {ville_id},
                    NULL, NULL, NULL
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


# Add this to your main section:
if __name__ == "__main__":
    file_path = "pharmacies.xlsx"
    client_file = "clients_17.csv"

    try:
        # Process main pharmacy data first to get city mappings
        print("\n=== Processing Main Pharmacy Data ===")
        df = pd.read_excel(file_path)
        data = process_excel_data(file_path)

        if data:
            # Create city ID map
            city_id_map = {city: i + 1 for i, city in enumerate(data['all_cities'])}

            # Process all clients data
            print("\n=== Processing All Clients Data ===")
            inserts_sql = process_all_clients_data(client_file, city_id_map)

            if inserts_sql:
                save_all_clients_sql(inserts_sql)
            else:
                print("No client data to process")

    except Exception as e:
        print(f"Script failed with error: {str(e)}")
        raise